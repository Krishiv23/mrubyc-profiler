# S1.2 • Selection, admission and ownership

## ADR 2 • Select one compiled mode and freeze its session subset

[Executable rules](../../prototypes/stage1/policy.py). The mode sets the envelope of compiled hooks. Choose an explicit build mode and mask with the same definitions in every translation unit. The future standalone contract defaults to OFF with an empty mask if deliberately integrated without a profile. An absent new integration today leaves the entire legacy build untouched. Keep a separate compatibility build path. Never simultaneously collect equivalent legacy and new events.

|Mode|required|other legal capabilities|scope|
|---|---|---|---|
|OFF|none|none|No optional target profiler code, counter lease, metadata, timer, buffer, events, wrapper, serializer or report. Host stores build and attempt metadata only.|
|SUMMARY|window, vm|state, latency, requests, heap, alloc|Bounded scheduler and task totals, selected responsiveness and pool summaries. First implementation priority.|
|DIAGNOSTIC|window|vm, state, latency, requests, heap, alloc, check, irq, segments, opcode_count, opcode_time|Opt into each detailed probe. Opcode sampling of durations here means handler measurement on instrumented paths. It is distinct from statistical hotspots.|
|HOTSPOT|window, sample|vm|Later periodic native and Ruby context samples in a bounded table. No implicit detailed probes.|
|TRACE|window, trace|vm, state, latency, requests, heap, alloc, irq|Later timestamped records for an explicit event filter. Require the source capability for every filtered probe. Base trace alone covers window markers.|

- state requires vm. requests and latency each require state. segments requires state. alloc requires heap for seeding and reconciliation. check requires alloc. opcode_count and opcode_time are independent. Unknown names, extra bits, dependency gaps and an OFF session with any target feature are errors. Activation of a trace filter or sample rate also needs a supported producer, memory bound and clock lease. The model validates masks only.
- The effective mask defaults to compiled. A caller may explicitly reduce it within the same row and all dependencies before opening. Reject unsatisfied requests with reason and no partially started session. Never label an inactive runtime subset as compiled OFF. Distinguish excluded at build, disabled by request, unsupported by port, runtime loss and incomplete delivery in reports. Deferred capabilities have no production provider now.
- Initialize storage with hooks disarmed, acquire resources, inventory tasks and seed heap at quiescence, then open atomically. Forbid changes while active. End, disarm, reconcile, snapshot, release leases, serialize outside the measurement window and retire the session. Preserve failures. A reset or fatal exit can lose the report. Never allocate or block for output on a fatal path. Require a fresh identity for each attempt.
- Record immutable build digest, mode, compiled and effective masks, source provenance, buffer bounds, runtime override and effective diagnostics, external debug presence, assertion policy, optimization and debug information independently. No automatic coupling to IDE configuration. A different mask or policy is a different experiment.

## Compatibility boundary

[Runtime rule](../runtime-debug-configuration.md) stays in vm_config.h. Explicit expanded 0/1 controls diagnostics, NDEBUG presence controls project C assertions. If omitted, diagnostics follow absence of NDEBUG unless external MRBC_DEBUG is present, even if defined as 0. Reject external presence with explicit runtime 0. The full C compile catches some expressions that preprocessing misses. Preserve generated headers, consistent TU policy and clean rebuilds. Optimization and debug symbols remain compiler choices. Precompiled library assertions can survive project NDEBUG.

|Legacy bit position from left|Original meaning and migration|
|---|---|
|1|Opcode fetch count → opcode_count|
|2|Opcode cycle samples and totals → opcode_time|
|3|Task wrapper → vm dispatch and return hooks|
|4|Scheduler counters require bit 3 → separate requests, state and latency with explicit transitions|
|5|Allocator events → alloc, with new snapshot requirement|
|6|Memory report → heap, legacy report can omit event totals|
|7|Validation-only run requires bit 5 → retain separate test firmware. Future check reconciles events and snapshots without running a destructive test workload.|

Preserve profiler_config.h defaults 1111110 and all 72 legal legacy bit strings. This mapping is conceptual. No automatic translation. Legacy 0000000 still enables DWT scheduler timing and reporting. Validation-only returns before benchmark timing. The sealed references remain in that historical contract.

## Bounds and tests for removal

One static owner per session. No dynamic allocation from the pool or libc by probes. One eight-lifetime registry with fixed identifiers, no reuse within a session, matching the current slot count and leaving three slots above the five-task workload. Excess registrations increment a saturating loss counter. Continue aggregate accounting and mark affected coverage partial. Use fixed accumulators and bounded critical sections. Keep UART, sorting, ratios, heap walks and formatting out of critical paths. Stream after close with a bounded scratch buffer. Reject capacity arithmetic overflow and conflicting timer or RAM reservations at build or admission. Future sample and trace storage belongs to their respective modes only. Fix capacity at link time, drop new entries on saturation, count loss with overflow flag, retain sequence gaps. No unbounded nested ISR storage. See [costs](costs.md) for quantities to test.

STM32F401RE has 524288 flash and 98304 SRAM bytes in the linker script. [Section and symbol inspection](../../stage1_results/s1_contract01/s1.2/source.log) confirms R0-P flash 74856, RAM 35696 = 896 data + 33260 bss + 1540 linker reservation. R0-C flash 82552, RAM 35928. The aligned 30720-byte allocator array is inside bss. The four-byte pointer of the same name is separate. The last 1540 bytes include four alignment bytes, minimum heap 512 and stack 1024. The 62608 byte difference to SRAM capacity is **not** an allocation budget. sysmem.c grows from _end toward the stack limit and real stacks need independent high-water evidence. The S0.R Release example uses 39820 static RAM, including 640 task and three 1024-byte opcode arrays. Its build differs in several ways. These numbers establish scale only.

Stage 2 must preprocess, link, inspect map, symbols, call sites and disassembly for OFF in isolated Debug and Release. Verify no optional reads, reporting, registry, DWT startup, wrapper routes, ISR work, hidden argument evaluation or allocated arrays. Preserve application HAL, SysTick, fatal handling and workload. Compare against a matching stripped control and inspect actual output and timing when authorized. Any common test harness must be identified and charged equally in separate experiment images. OFF itself emits no measurement. No zero-cost claim follows from a preprocessor switch.
