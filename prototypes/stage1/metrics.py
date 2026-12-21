"""Synthetic serialized events, not a scheduler or a reimplementation of malloc."""
from collections import Counter
from dataclasses import dataclass, field
from catalogue import CAT

STATE = ("dormant", "ready", "running", "waiting", "suspended")
CAUSE = {
    "start": ({"dormant"}, "ready"),
    "select": ({"ready"}, "running"),
    "rotate": ({"running"}, "ready"),
    "sleep": ({"running"}, "waiting"),
    "block": ({"running"}, "waiting"),
    "wake": ({"waiting"}, "ready"),
    "unblock": ({"waiting"}, "ready"),
    "suspend": (set(STATE) - {"suspended"}, "suspended"),
    "resume": ({"suspended"}, "ready"),
    "resume_wait": ({"suspended"}, "waiting"),
    "end": (set(STATE), "dormant"),
}


def checked(metric, value, delta):
    limit = CAT[metric]["limit"]
    total = value + delta
    if value < 0 or delta < 0:
        raise ValueError("negative")
    return min(total, limit), total > limit


def late_ticks(now, deadline):
    delay = (now - deadline) & 0xffffffff
    if not 0 < delay < 1 << 31:
        raise ValueError("not a proven timer wake")
    return delay


@dataclass
class Task:
    number: int
    state: str
    since: int
    stats: Counter = field(default_factory=Counter)
    ready: int | None = None
    wake: bool = False
    waiting: str | None = None
    invalid: set = field(default_factory=set)

    def add(self, name, value=1):
        self.stats[name], overflow = checked(name, self.stats[name], value)
        if overflow:
            self.invalid.add(name)

    def sample(self, kind, elapsed):
        self.add(f"task.{kind}_n")
        key = f"task.{kind}_max"
        self.stats[key] = max(self.stats[key], elapsed)

    def leave(self, t, selected=False):
        self.add("task." + self.state, t - self.since)
        if self.state == "ready":
            if selected and self.ready is not None:
                self.sample("ready", t - self.ready)
                if self.wake:
                    self.sample("wake", t - self.ready)
            else:
                self.add("task.censored")
        self.since, self.ready, self.wake = t, None, False


class Scheduler:
    """Outer call pair and TCB state commits are distinct serialized events."""
    def __init__(self):
        self.ids = {}
        self.history = []
        self.counts = Counter()
        self.last = self.call = self.first = self.idle = None
        self.partial = self.closed = False
        self.invalid = set()
        self.now = 0

    def add(self, name, value=1):
        self.counts[name], overflow = checked(name, self.counts[name], value)
        if overflow:
            self.invalid.add(name)

    def event(self, t, op, key=None, arg=None, reason=None):
        if self.closed or not self.now <= t < 1 << 64:
            raise ValueError("time or closed")
        self.now = t
        task = self.ids.get(key)
        if op in ("seed", "create"):
            if key is None or key in self.ids or arg not in STATE or (op == "seed" and t):
                raise ValueError("registration")
            if len(self.history) == 8:
                self.partial = True
                return
            if reason not in (None, "sleep", "block") or (arg == "waiting" and not reason):
                raise ValueError("missing or invalid wait reason")
            if reason and arg not in ("waiting", "suspended"):
                raise ValueError("unexpected wait reason")
            task = Task(len(self.history) + 1, arg, t, waiting=reason)
            if op == "create" and arg == "ready":
                task.ready = t
            self.ids[key] = task
            self.history.append(task)
        elif op == "enter":
            if self.call or self.idle is not None or (task and task.state != "running"):
                raise ValueError("bad dispatch")
            self.add("vm.dispatches")
            if task:
                task.add("task.calls")
                if self.last is not None and self.last != task.number:
                    self.add("vm.changes")
                self.last = task.number
            else:
                self.add("vm.unmatched")
                self.last, self.partial = None, True
            self.call = key, task, t
        elif op == "return":
            if not self.call or key != self.call[0] or arg not in (0, 1, 2):
                raise ValueError("bad return")
            _, owner, start = self.call
            if owner:
                owner.add("task.cycles", t - start)
                if self.first is not None:
                    owner.sample("response", t - self.first)
                if arg:
                    owner.add("task.completed" if arg == 1 else "task.exceptions")
            self.call = self.first = None
        elif op == "idle":
            if self.idle is not None or self.call:
                raise ValueError("idle overlap")
            self.idle = t
        elif op == "busy":
            if self.idle is None:
                raise ValueError("idle missing")
            self.add("sched.idle", t - self.idle)
            self.idle = None
        elif op == "close":
            if self.idle is not None:
                self.event(t, "busy")
            if self.call:
                self.partial = True
                _, owner, start = self.call
                if owner:
                    owner.add("task.cycles", t - start)
            for active in self.ids.values():
                active.leave(t)
            self.counts["app.cycles"] = t
            self.closed = True
        elif not task:
            self.partial = True
        elif op in ("yields", "preempt", "slice"):
            task.add("task." + op)
            if self.call and self.call[1] is task and self.first is None:
                self.first = t
        elif op == "clear_wait":
            if task.state != "suspended":
                raise ValueError("not suspended")
            task.waiting = None
        elif op == "delete":
            if task.state != "dormant":
                raise ValueError("live deletion")
            task.leave(t)
            del self.ids[key]
        elif op in CAUSE:
            allowed, dest = CAUSE[op]
            if task.state not in allowed:
                raise ValueError("invalid transition")
            if op == "wake" and task.waiting != "sleep":
                raise ValueError("not a sleep wake")
            if op == "unblock" and task.waiting != "block":
                raise ValueError("not a mutex or join")
            if op == "wake" and arg is not None:
                delay = late_ticks(*arg)
                task.stats["task.late_ticks"] = max(task.stats["task.late_ticks"], delay)
            if op == "resume_wait" and task.waiting is None:
                raise ValueError("no wait")
            if op == "resume" and task.waiting is not None:
                raise ValueError("still waiting")
            task.leave(t, op == "select")
            task.state = dest
            if dest == "ready":
                task.ready, task.wake = t, op == "wake"
                task.waiting = None
            elif op in ("block", "sleep"):
                task.waiting = op
        else:
            raise ValueError("unknown event")


def irq_union(events, max_depth=4):
    stack, total, last, start = [], 0, 0, None
    for t, entering, source in events:
        if t < last:
            raise ValueError("order")
        last = t
        if entering:
            if len(stack) >= max_depth:
                raise ValueError("depth")
            if not stack:
                start = t
            stack.append(source)
        else:
            if not stack or stack.pop() != source:
                raise ValueError("nesting")
            if not stack:
                total += t - start
    if stack:
        raise ValueError("unclosed")
    return total


def walk(blocks, arena, header=4, minimum=16):
    """Input is (used, physical length) per block after pool header."""
    if not blocks or not blocks[-1][0] or sum(size for _, size in blocks) != arena:
        raise ValueError("extent")
    out = Counter()
    prev = None
    for index, (used, size) in enumerate(blocks):
        if size % 4 or size < (header if index == len(blocks) - 1 else minimum):
            raise ValueError("geometry")
        if prev is not None and prev != used:
            out["heap.edges"] += 1
        prev = used
        if used:
            out["heap.occupied"] += size
            out["heap.live"] += size - header
        else:
            out["heap.free"] += size - header
            out["heap.holes"] += 1
            out["heap.largest"] = max(out["heap.largest"], size - header)
    free = out["heap.free"]
    out["heap.fragment"] = (free - out["heap.largest"]) * 1000000 // free if free else None
    out["heap.pressure"] = out["heap.occupied"] * 1000000 // arena
    return out


class Ledger:
    def __init__(self, live, arena):
        self.live, self.arena = live, arena
        self.stats = Counter({"alloc.peak": live})
        self.terminal = False

    def delta(self, change):
        if not 0 <= self.live + change <= self.arena:
            self.stats["alloc.errors"] += 1
            raise ValueError("invalid live")
        self.live += change
        self.stats["alloc.peak"] = max(self.stats["alloc.peak"], self.live)

    def event(self, op, requested=0, old=0, new=0):
        if self.terminal:
            raise ValueError("after fatal")
        if op == "realloc":
            self.stats["alloc.resizes"] += 1
        elif op == "failure":
            self.stats["alloc.failures"] += 1
            self.stats["alloc.failure_size"] = requested
            self.terminal = True
        elif op == "free":
            self.stats["alloc.freed"] += 1
            self.delta(-old)
        elif op in ("alloc", "tail", "resize"):
            if op != "resize":
                self.stats["alloc.new"] += 1
            self.stats["alloc.requested"] += requested
            self.delta(new - old)
        else:
            raise ValueError("unknown op")

    def reconcile(self, walk_live):
        if self.live != walk_live:
            self.stats["alloc.errors"] += 1
        return not self.stats["alloc.errors"]
