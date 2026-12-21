# Stage 1 • Measurement contract and architecture

**Decision pending external review.** This is the design for future instrumentation. Stage 0 remains [externally accepted](../handover/10-stage-0-external-acceptance.md), including the tested physical scope. The existing firmware, Studio v1, legacy metrics and [historical measurement specification](../measurement-specification.md) retain their existing behavior. [Stage 1 evidence and acceptance](../../stage1_results/s1_contract01/README.md) covers isolated models, host observations and object inspection.

## Read in implementation order

|Decision|Contract|Executable or evidence|
|---|---|---|
|1. One fixed cycle epoch|[Timebase, windows, concurrency and failure](timebase.md)|[C interface](../../prototypes/stage1/timebase.h) and [synthetic counter tests](../../prototypes/stage1/test_timebase.c)|
|2. One compiled mode with an immutable subset|[Five modes, admission, legacy mapping and resource ownership](modes.md)|[Policy oracle](../../prototypes/stage1/policy.py)|
|3–4. Committed state and separate memory ledgers|[Scheduler, interrupt, memory, opcode and attribution contracts](metrics.md)|[Catalogue](../../prototypes/stage1/catalogue.psv), [shared rules](../../prototypes/stage1/catalogue.py), [collection and verification map](../../stage1_results/s1_contract01/s1.5/mvp.tsv)|
|5. Typed records, bounded transport and external provenance|[Framing, availability, comparisons and migration](reporting.md)|[Schema](../../prototypes/stage1/session.schema.json), [semantic checks](../../prototypes/stage1/report.py), [frames](../../prototypes/stage1/fixtures/v2/), [isolated adapter](../../prototypes/stage1/studio_bridge.py)|
|6. Matched controls before overhead claims|[Cost evidence, objectives and physical protocol](costs.md)|[Object and host evidence](../../stage1_results/s1_contract01/s1.5/) and [Stage 2 specification](stage2-entry.md)|

## From plan to accepted measurement

1. Match source, build, workload scenario, clock, task keys, effective capabilities and runtime policy to a host plan. Reserve a fresh token. Ordinary OFF collects no optional results. A separately identified common timing harness is required to evaluate OFF.
2. Check ownership, fixed clock, service bound, slot capacity and pool geometry. Inventory at quiescence. Open before scheduler entry and close at return. Only a continuous epoch can supply elapsed cycles. Preserve independent event counts when timing fails.
3. Observe outer VM calls independently of task states and requests. Keep interrupt-inclusive semantics explicit. Preserve unknown spans. Snapshot and reconcile usable payload and physical block geometry separately. Stop collection before reporting.
4. Validate framing, definitions, coverage and completion, then bind the artifact and verify workload outcomes. Gate comparisons per metric. Preserve the raw capture, failed attempts and the historical dialect. Never infer that two labels share a denominator.
5. Use R0-P for experimental context, R0-C for compatibility and B0 for archive history. Compare changed implementations with matched controls at the same revision. Nominal time, physical elapsed time and exclusive CPU work have different evidence requirements.

The [eight-stage roadmap](../handover/03-development-roadmap.md) remains in force. Stage 1 does not deploy a producer or a Studio migration. Statistical hotspots, event tracing and complete attribution remain later work.
