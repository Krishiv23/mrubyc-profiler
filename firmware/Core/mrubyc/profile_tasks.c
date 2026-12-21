#include "profile_hooks.h"
#include "profile_internal.h"
#if PROFILE_ENABLED
#include "../mrubyc_src/mrubyc.h"

/* IDs are 1-based lifetime indices. No slot is ever recycled in-session. */
static unsigned find_task(const void *tcb)
{
    if (tcb) for (unsigned i=0; i<profile.data.count; ++i)
        if (profile.data.task[i].tcb == tcb) return i+1;
    return 0;
}

static void order_error(void);
#if PROFILE_HAS(PROFILE_STATE)
/* Index order is the residence row order, independent of the queue encoding. */
static int state_index(uint8_t state)
{
    switch (state) {
    case TASKSTATE_READY: return 0;
    case TASKSTATE_RUNNING: return 1;
    case TASKSTATE_WAITING: return 2;
    case TASKSTATE_SUSPENDED: return 3;
    case TASKSTATE_DORMANT: return 4;
    default: return -1;
    }
}

static void end_state(struct task_record *t, uint64_t now, bool selected)
{
    int i = state_index(t->state);
    if (i < 0) {
        t->errors |= BAD_STATES;
        return;
    }
    uint64_t elapsed = now - t->since;
    profile_add(&t->residence[i], elapsed, &t->errors, BAD_STATES);
    if (t->state != TASKSTATE_READY || !(profile.data.caps & PROFILE_LATENCY)) return;
    if (!selected || t->seeded_ready) {
        profile_inc(&t->censored, &t->errors, BAD_CENSORED);
    } else {
        profile_inc(&t->ready_n, &t->errors, BAD_READY);
        if (elapsed > t->ready_max) t->ready_max = elapsed;
        if (t->wake) {
            profile_inc(&t->wake_n, &t->errors, BAD_WAKE);
            if (elapsed > t->wake_max) t->wake_max = elapsed;
        }
    }
    t->seeded_ready = t->wake = false;
}

static void change(struct task_record *t, uint8_t state, uint8_t reason,
                   enum profile_edge edge, uint32_t tick, uint32_t deadline)
{
    if (edge == PROF_CLEAR) {
        if (state != TASKSTATE_SUSPENDED || t->state != state || reason)
            t->errors |= BAD_STATES;
        t->reason = reason;
        return;
    }
    if (state != t->state) {
        uint64_t now = profile_now();
        end_state(t, now, state == TASKSTATE_RUNNING);
        if (state_index(state) < 0 ||
            (state == TASKSTATE_RUNNING && t->state != TASKSTATE_READY) ||
            (state == TASKSTATE_WAITING && !reason)) t->errors |= BAD_STATES;
        t->since = now;
    }
    if (edge == PROF_SLEEP) {
        t->deadline_known = (deadline - tick) < 0x80000000u;
    } else if (edge == PROF_TIMER || edge == PROF_WAKE) {
        if (t->state != TASKSTATE_WAITING || t->reason != TASKREASON_SLEEP ||
            state != TASKSTATE_READY) t->errors |= BAD_STATES;
        t->wake = true;
        if (edge == PROF_TIMER && (profile.data.caps & PROFILE_LATENCY)) {
            uint32_t late = tick - deadline;
            /* A seeded waiter lacks the original horizon. Never infer its age. */
            if (!t->deadline_known || !late || late >= 0x80000000u) t->errors |= BAD_LATE;
            else if (late > t->late_ticks) t->late_ticks = late;
        }
        t->deadline_known = false;
    }
    t->state = state;
    t->reason = reason;
}

void profile_transition(const void *task, uint8_t state, uint8_t reason,
                        enum profile_edge edge, uint32_t tick, uint32_t deadline)
{
    if (!profile_active(PROFILE_STATE)) return;
    uint32_t key = tb_lock();
    unsigned id = find_task(task);
    if (id) change(&profile.data.task[id-1], state, reason, edge, tick, deadline);
    tb_unlock(key);
}

void profile_idle(bool entering)
{
    if (!profile_active(PROFILE_STATE)) return;
    uint32_t key = tb_lock();
    struct vm_record *v = &profile.data.vm;
    uint64_t now = profile_now();
    if (v->idling == entering || v->open) order_error();
    else if (entering) v->idle_since = now;
    else profile_add(&v->idle, now - v->idle_since, &v->errors, BAD_IDLE);
    v->idling = entering;
    tb_unlock(key);
}
#endif

#if PROFILE_HAS(PROFILE_REQUEST)
void profile_request(const void *task, enum profile_intent kind)
{
    if (!profile_active(PROFILE_REQUEST)) return;
    uint32_t key = tb_lock();
    unsigned id = find_task(task);
    struct vm_record *v = &profile.data.vm;
    if (id) {
        struct task_record *t = &profile.data.task[id-1];
        if (id == v->owner && !v->requested) {
            v->request_at = profile_now();
            v->requested = true;
        }
        switch (kind) {
        case PROF_YIELD: profile_inc(&t->yields, &t->errors, BAD_YIELDS); break;
        case PROF_PREEMPT: profile_inc(&t->preempt, &t->errors, BAD_PREEMPT); break;
        case PROF_SLICE: profile_inc(&t->slice, &t->errors, BAD_SLICE); break;
        }
    }
    tb_unlock(key);
}
#endif

static bool insert(const void *tcb, uint8_t state, uint8_t reason, bool seed)
{
    struct profile_data *d = &profile.data;
    if (!tcb || find_task(tcb)) return false;
    if (d->count == PROFILE_SLOTS) {
        profile_lost();
        return true; /* unregistered, global dispatches still count */
    }
    struct task_record *t = &d->task[d->count++];
    t->tcb = tcb;
    t->state = state;
    t->reason = reason;
#if PROFILE_HAS(PROFILE_STATE)
    if (d->caps & PROFILE_STATE) {
        t->since = seed ? 0 : profile_now();
        t->seeded_ready = seed && state == TASKSTATE_READY;
        if (state_index(state) < 0 || (state == TASKSTATE_WAITING && !reason))
            t->errors |= BAD_STATES;
    }
#endif
    if (seed) {
        for (unsigned i=0; i<5; ++i)
            if (profile.workload[i] == tcb) t->key = i+1;
    }
    return true;
}

bool profile_seed(const void *tcb, uint8_t state, uint8_t reason)
{
    return profile.phase == PROFILE_PREPARED && insert(tcb, state, reason, true);
}

static void order_error(void)
{
    profile.data.vm.errors |= BAD_ORDER;
    profile_lost();
}

void profile_register(const void *tcb, uint8_t state, uint8_t reason)
{
    if (!profile_active(PROFILE_VM)) return;
    uint32_t key = tb_lock();
    if (!insert(tcb, state, reason, false)) order_error();
    tb_unlock(key);
}

void profile_retire(const void *tcb)
{
    if (!profile_active(PROFILE_VM)) return;
    uint32_t key = tb_lock();
    unsigned id = find_task(tcb);
    if (id) {
        struct task_record *t = &profile.data.task[id-1];
        if (profile.data.vm.open == tcb) order_error();
#if PROFILE_HAS(PROFILE_STATE)
        if (profile.data.caps & PROFILE_STATE) end_state(t, profile_now(), false);
#endif
        t->tcb = NULL;
    }
    tb_unlock(key);
}

void profile_enter(const void *tcb)
{
    if (!profile_active(PROFILE_VM)) return;
    uint32_t key = tb_lock();
    struct vm_record *v = &profile.data.vm;
    if (v->open || !tcb || v->idling) {
        order_error();
        tb_unlock(key);
        return;
    }
    unsigned id = find_task(tcb);
    profile_inc(&v->dispatches, &v->errors, BAD_DISPATCHES);
    if (id) {
        struct task_record *t = &profile.data.task[id-1];
        if ((profile.data.caps & PROFILE_STATE) && t->state != TASKSTATE_RUNNING)
            t->errors |= BAD_STATES;
        profile_inc(&t->calls, &t->errors, BAD_CALLS);
        if (v->previous) {
            profile_inc(&v->pairs, &v->errors, BAD_CHANGES);
            if (id != v->previous) profile_inc(&v->changes, &v->errors, BAD_CHANGES);
        }
    } else {
        profile_inc(&v->unmatched, &v->errors, BAD_MISSES);
    }
    v->owner = v->previous = id;
    v->open = tcb;
    v->entered = profile_now();
    tb_unlock(key);
}

void profile_leave(const void *tcb, int result)
{
    if (!profile_active(PROFILE_VM)) return;
    uint32_t key = tb_lock();
    uint64_t at = profile_now();
    struct vm_record *v = &profile.data.vm;
    if (!tcb || v->open != tcb) {
        order_error();
    } else if (v->owner) {
        struct task_record *t = &profile.data.task[v->owner-1];
        profile_add(&t->cycles, at - v->entered, &t->errors, BAD_CYCLES);
#if PROFILE_HAS(PROFILE_REQUEST)
        if (v->requested) {
            uint64_t delay = at - v->request_at;
            profile_inc(&t->response_n, &t->errors, BAD_RESPONSE);
            if (delay > t->response_max) t->response_max = delay;
        }
#endif
        if (result == 1) profile_inc(&t->completed, &t->errors, BAD_COMPLETED);
        else if (result == 2) profile_inc(&t->exceptions, &t->errors, BAD_EXCEPTIONS);
        else if (result != 0) t->errors |= BAD_OUTCOME;
    }
    v->open = NULL;
    v->requested = false;
    v->owner = 0;
    tb_unlock(key);
}

void profile_close_tasks(uint64_t end)
{
    struct vm_record *v = &profile.data.vm;
#if PROFILE_HAS(PROFILE_STATE)
    if (v->idling) {
        profile_add(&v->idle, end - v->idle_since, &v->errors, BAD_IDLE);
        v->idling = false;
    }
    if (profile.data.caps & PROFILE_STATE) {
        for (unsigned i=0; i<profile.data.count; ++i)
            if (profile.data.task[i].tcb) end_state(&profile.data.task[i], end, false);
    }
#endif
    if (v->open) {
        if (v->owner) {
            struct task_record *t = &profile.data.task[v->owner-1];
            profile_add(&t->cycles, end - v->entered, &t->errors, BAD_CYCLES);
            t->errors |= CUT_CALL;
        }
        profile_lost();
        v->open = NULL;
    }
}
#endif
