"""Environmental monitoring workloads for the existing bounded native harness."""
from collections import deque
from pathlib import Path

from firmware_provenance import require
from profile_capture import WORK

SCHEMA = "mrubyc-profiler/environment/1"
ROOT = Path(__file__).resolve().parent / "benchmarks/environment_v1"
TASK_NAMES = dict(zip(WORK, ("Acquisition", "Moving average", "Alarm", "Telemetry", "Supervisor"),
                      strict=True))
STRATEGIES = ("fresh", "ring")


def oracle():
    window = deque(maxlen=4)
    checksum = 0
    rows = []
    for index in range(32):
        sample = 190 + (index * 17 + 5) % 61
        window.append(sample)
        average = sum(window) // len(window)
        alarm = int(average >= 222)
        packet = (index + 1) * 1024 + average * 2 + alarm if index % 4 == 3 else 0
        checksum = (checksum * 31 + sample + average * 3 + alarm * 7 + packet) % 1000003
        rows.append(dict(sample=sample, filtered=average, alarm=alarm, packet=packet, checksum=checksum))
    return rows


def definition(strategy):
    require(strategy in STRATEGIES, "unknown environmental workload variant")
    rows = oracle()
    expected = [sum((i + 1) * r[key] for i, r in enumerate(rows))
                for key in ("sample", "filtered", "alarm")]
    expected.extend([sum(r["packet"] for r in rows), rows[-1]["checksum"]])
    return dict(schema=SCHEMA, strategy=strategy, items=32, expected=dict(zip(WORK, expected, strict=True)),
                operations=dict(samples=32, window_slots=4, telemetry_packets=8, mailbox_slots=1))


def sources(spec):
    require(definition(spec["strategy"]) == spec, "environment workload definition drift")
    names = ("acquire", "filter_" + spec["strategy"], "alarm", "telemetry", "supervise")
    symbols = ("arithmetic", "control", "method", "yield", "preempt")
    return {"bench_" + symbol: (ROOT / (name + ".rb")).read_bytes()
            for symbol, name in zip(symbols, names, strict=True)}


def registry(groups):
    return dict(id="environment", version=1, family="application", tasks=TASK_NAMES,
                description="Environmental acquisition, moving average, alarm and periodic telemetry",
                parameters=dict(samples=32, window=4, alarm_threshold_tenths=222, packet_interval=4),
                requires="Integer, Array, cooperative Task.pass, globals",
                oracle="Five stage results plus an order-sensitive checksum over all mailbox observations",
                groups=groups, resources=dict(pool_bytes=30720, mailbox_slots=1, window_slots=4),
                limitations="Deterministic inputs, synthetic native clock, no physical sensor or transport",
                inputs="benchmarks/environment_v1")
