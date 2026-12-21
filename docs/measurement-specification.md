# mruby/c Profiler — Measurement Specification

**Status:** Stage 1.1 specification complete for the current implementation; correctness and runtime-overhead validation remain scheduled for Stages 1.3 and 1.4  
**Date:** 16 December 2026  
**Target:** STM32 NUCLEO-F401RE, Cortex-M4  
**Firmware clock observed in profiler output:** 84 MHz (the report reads `SystemCoreClock` at runtime)

This document describes what the current implementation measures. It does not claim that the measurements are calibrated or validated. Runtime overhead, repeatability and correctness experiments remain pending under Stages 1.3 and 1.4.

## 1. Measurement overview

The profiler uses the Cortex-M Data Watchpoint and Trace (DWT) cycle counter. The current execution path establishes the overall benchmark boundary around `mrbc_run()`:

1. Initialize mruby/c and create/register benchmark tasks.
2. Capture the initial memory-report snapshot, when enabled.
3. Reset opcode counters, when their features are enabled.
4. Initialize and start the DWT benchmark timer.
5. Execute `mrbc_run()`.
6. Stop the timer and save `benchmark_cycles`.
7. Print task, memory and opcode reports after the timer has stopped.

Consequences:

- Task creation, task registration and the initial memory snapshot are outside `benchmark_cycles`.
- Work performed during `mrbc_run()` is inside `benchmark_cycles`, including VM execution, scheduler activity, interrupts that execute during the interval, and enabled instrumentation hooks.
- Reporting and UART printing after `mrbc_profiler_stop()` are outside `benchmark_cycles`.
- The memory-report finish snapshot and block walk are also outside `benchmark_cycles`.

The overall timer therefore measures the elapsed core-cycle interval for the full `mrbc_run()` call, not just bytecode handler execution.

## 2. Overall performance

### 2.1 Total cycles

**Developer question:** How many core cycles did the benchmark execution consume?

**Implementation:** `mrbc_profiler_init()` enables the trace unit (`CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk`), resets `DWT->CYCCNT`, and enables `DWT_CTRL_CYCCNTENA_Msk`. `mrbc_profiler_start()` resets `DWT->CYCCNT` immediately before the benchmark. `mrbc_profiler_stop()` returns the current `DWT->CYCCNT` value.

**Calculation:** `benchmark_cycles = DWT->CYCCNT` after `mrbc_run()` returns.

**Includes:** all core cycles elapsed between start and stop, including VM, scheduler, enabled profiling hooks and interrupt execution during that interval.

**Excludes:** setup before the start call and reports/printing after the stop call.

**Limitations:**

- `CYCCNT` is 32-bit. It wraps after \(2^{32}\) cycles. At 84 MHz this is approximately 51.13 seconds. The current overall timer returns the raw counter value and does not detect or extend overflow; a run longer than one wrap can be underreported.
- No timer-read or instrumentation-overhead calibration is applied.
- The count represents core cycles during the measured interval, not an isolated count of VM instructions or application-only cycles.

**Usefulness:** Overall comparison of identical workloads and the main denominator for runtime-overhead experiments, provided all runs use the same clock, firmware and measurement boundary.

**Runtime overhead:** Not yet measured.

### 2.2 Execution time

**Developer question:** How long did the benchmark take in microseconds?

**Implementation:** `opcode_report()` converts `total_cycles` using the runtime `SystemCoreClock` value.

**Calculation:**

\[
T_{\mu s}=\left\lfloor\frac{\text{total cycles}\times 1,000,000}{\text{SystemCoreClock}}\right\rfloor
\]

**Includes/excludes:** Same interval as total cycles. The conversion truncates the fractional microsecond.

**Limitations:** Correctness depends on `SystemCoreClock` describing the clock used during the measured interval and the counter not having wrapped. A clock change during measurement is not accounted for.

**Usefulness:** Human-readable elapsed-time reporting and cross-run comparisons at a known clock rate.

**Runtime overhead:** The conversion and print occur after timing and do not contribute to `benchmark_cycles`.

### 2.3 Total opcode fetches

**Developer question:** How many bytecode instructions were fetched during the benchmark?

**Implementation:** When opcode counting is enabled, `vm.c` increments `mrbc_opcode_fetch_count[op]` once after fetching the opcode byte and advancing `vm->inst`.

**Calculation:** `total_fetches` is the 64-bit sum of the 256 32-bit per-opcode counters. The report displays this total separately from benchmark cycles and from the measured opcode-cycle statistics.

**Important interpretation:** The profiler no longer reports `whole benchmark cycles / opcode fetches` as an average opcode cost. That ratio mixed scheduler/runtime/instrumentation cycles with opcode execution and could be mistaken for opcode latency. The replacement metric, **Average measured opcode cycles**, uses the dispatch-and-handler cycle samples described in Section 3.2.

**Limitations:** Each per-opcode fetch counter is 32-bit and can wrap after \(2^{32}\) occurrences. The final sum is 64-bit, but that does not prevent an individual counter from wrapping first.

**Usefulness:** The total and distribution show workload size and bytecode composition. Fetch frequency does not measure execution cost; use the per-opcode cycle report for sampled dispatch/handler cost.

**Runtime overhead:** The increment executes on every opcode fetch when enabled; its incremental cost is not yet measured.

## 3. Opcode profiling

### 3.1 Opcode frequency / distribution

**Developer question:** Which bytecode operations execute most often?

**Implementation:** `mrbc_opcode_fetch_count[op]++` in the VM dispatch loop, guarded by `MRBC_ENABLE_OPCODE_COUNTING`.

**Calculation:** For each opcode, the report displays its count and its percentage of `total_fetches`:

\[
\text{Opcode frequency share}=\frac{\text{opcode fetch count}}{\text{total fetches}}\times100\%
\]

The report formats the percentage to two decimal places using integer arithmetic.

**Includes:** Every counted opcode fetch in the VM loop while the benchmark runs.

**Excludes:** Any VM execution path that does not pass through this fetch loop, if such a path exists in the application/runtime.

**Limitations:** Frequency alone does not identify expensive instructions. Counts are 32-bit per opcode and have no overflow detection.

**Usefulness:** Identifies common bytecodes and gives workload composition. It can point to candidate areas for further investigation, but is not by itself a hotspot-time measure.

**Runtime overhead:** One volatile 32-bit increment per fetched opcode; not yet measured.

### 3.2 Per-opcode cycle samples

**Developer question:** How much time is spent in each opcode's dispatch-and-handler interval?

**Implementation:** When `MRBC_ENABLE_OPCODE_CYCLE_PROFILING` is enabled, `vm.c` reads `DWT->CYCCNT` into `opcode_start_cycles` after the opcode fetch counter increment and before the `switch (op)`. After the switch and handler call complete, it reads the counter again, adds the unsigned 32-bit difference to `mrbc_opcode_cycle_count[op]`, and increments `mrbc_opcode_cycle_sample_count[op]`.

**Per-sample calculation:**

\[
C_{op,sample}=(uint32\_t)(CYCCNT_{end}-CYCCNT_{start})
\]

**Per-opcode total:** Sum of measured sample deltas for that opcode.  
**Per-opcode average:** Total measured cycles divided by that opcode's sample count, displayed to two decimal places.  
**Cycle share:** Per-opcode measured total divided by the sum of all per-opcode measured totals.

**Overall average measured opcode cycles:** The report sums all 256 per-opcode cycle totals and all 256 per-opcode sample counts using 64-bit aggregate variables, then calculates:

\[
\text{Average measured opcode cycles}=
\frac{\sum_{op=0}^{255}\text{cycle total}_{op}}
{\sum_{op=0}^{255}\text{sample count}_{op}}
\]

The result is displayed to two decimal places. If the total sample count is zero, the report displays `N/A`. This is an average of the sampled dispatch-and-handler intervals; it is not whole-benchmark cycles per fetch. The per-opcode stored totals and sample counts remain 32-bit, so the 64-bit aggregation cannot recover values lost to an individual counter overflow.

**Includes:** Switch dispatch and the selected opcode handler's work within the two DWT reads.

**Excludes:** The opcode fetch and `vm->inst++` before the start timestamp; the opcode-count increment before the timestamp; updates to the cycle-total and sample-count arrays after the ending timestamp; work between opcode samples, scheduler work outside the VM loop, and post-run reporting.

**Important interpretation:** The report correctly labels this as **dispatch + handler execution**. It is not a pure handler-only cost and not a CPU-cycle attribution for all work in the benchmark.

**Limitations:**

- The start/end timestamps are not calibrated for measurement overhead.
- The 256 total-cycle accumulators and 256 sample counters are 32-bit and can overflow; no overflow detection is currently implemented.
- The unsigned per-sample subtraction handles a single counter wrap for an individual interval shorter than one full 32-bit counter period, but cannot represent intervals of one or more complete wraps.
- Summed opcode cycles need not equal whole benchmark cycles because the measurement windows omit fetch/count updates, loop gaps, scheduler/runtime work and other overhead.

**Usefulness:** More directly useful for identifying bytecode dispatch/handler paths with high accumulated measured cost. Read total cycles together with count and average: a frequent cheap opcode and a rare expensive opcode can have very different optimization priorities.

**Runtime overhead:** Two DWT reads and two 32-bit statistic updates per opcode sample, plus the surrounding code; not yet measured. The statistic updates occur outside the sampled opcode interval but still add to overall benchmark runtime.

## 4. Task profiling

### 4.1 Dispatch count and VM cycles

**Developer question:** Which registered task invokes the VM most often, and how many cycles are spent inside its VM execution calls?

**Implementation:** GNU ld wraps `mrbc_vm_run()` with `__wrap_mrbc_vm_run()`. The wrapper looks up the VM pointer against registered task TCBs. For a matched task, it reads DWT immediately before calling `__real_mrbc_vm_run(vm)` and immediately after it returns. The unsigned difference is accumulated into that task's 64-bit `total_cycles`; `dispatch_count`, minimum and maximum are updated.

**Dispatch count:** Number of matched wrapper invocations of `mrbc_vm_run()` for that task. It is not a bytecode instruction count and should not automatically be interpreted as the number of completed OS context switches.

**Per-task average:** `total_cycles / dispatch_count`, integer division.  
**Minimum/maximum:** Smallest/largest individual matched VM-call interval observed.

**Includes:** Execution inside the real `mrbc_vm_run()` call. Interrupt execution that occurs during this interval also advances DWT and is included.

**Excludes:** Wrapper entry bookkeeping, VM-to-task lookup, task-owner bookkeeping before the start read, and task-statistic/outcome updates after the end read. These wrapper costs remain inside the overall benchmark interval.

**Attribution:** Only calls whose VM pointer matches a registered task are attributed. Unmatched wrapper calls increment `wrapper_unmatched` and execute the real VM function without task-cycle measurement.

**Limitations:**

- The wrapper depends on GNU ld `--wrap=mrbc_vm_run` being enabled and on correct task registration/VM-pointer matching.
- The per-task intervals include interrupts and therefore are not pure task instruction execution time.
- The DWT difference is 32-bit per call; accumulated task totals are 64-bit. A single VM call lasting at least one full counter period cannot be measured correctly.
- Task timing adds wrapper/lookup overhead to the overall benchmark, although the wrapper's lookup and statistic updates are outside the individual task interval.

**Usefulness:** Shows which registered workload consumes the most VM execution cycles and how variable each task's VM-call duration is.

**Runtime overhead:** Wrapper entry, task lookup, DWT reads and statistic updates; not yet measured.

### 4.2 Task share metrics

The report exposes two complementary percentages. Both are calculated from the task's accumulated VM-call cycle total and are rounded to one decimal place.

**Tracked VM share** answers: what fraction of all tracked task VM cycles belongs to this task?

\[
\text{Tracked VM share}_i=
\frac{\text{task}_i\text{ total VM cycles}}
{\sum_j\text{tracked task}_j\text{ total VM cycles}}\times100\%
\]

This describes the distribution of measured VM execution among registered, matched tasks. It is a relative share; the values across tasks should be approximately 100% in total, subject to display rounding.

**Benchmark share** answers: what fraction of the whole benchmark interval was spent inside this task's measured VM-call intervals?

\[
\text{Benchmark share}_i=
\frac{\text{task}_i\text{ total VM cycles}}
{\text{benchmark cycles}}\times100\%
\]

The report calculates this only when `benchmark_cycles > 0` and the sum of tracked task cycles does not exceed `benchmark_cycles`. If either check fails, it displays `N/A`. The values across tasks are not expected to total 100%, because time outside tracked VM-call intervals remains outside the task shares.

**Important interpretation:** `Tracked VM share` must not be described as a share of whole benchmark time. `Benchmark share` is the benchmark-relative measure. Neither metric is a pure application-instruction share because task VM intervals include interrupt cycles occurring during those intervals.

**Usefulness:** Use tracked VM share to compare the relative distribution among tasks; use benchmark share to understand each task's measured VM time in the context of the complete benchmark.

### 4.3 Task outcomes and lifecycle counts

**Developer question:** How do VM calls return, and what lifecycle state is observed afterward?

**Implementation:** After the real VM call returns, the wrapper increments outcome counters. Return value `1` is counted as a normal VM stop; return value `2` is counted as an unhandled exception. For return value `0`, the wrapper examines the TCB state and records waiting reasons (sleep, mutex, join or unknown), suspension, dormant/external termination, or a return while still `TASKSTATE_RUNNING` (reported as a ready/preemption return).

**Limitations:** These are classifications of the VM return result and TCB state observed by the wrapper. They are not independent measurements of time spent blocked or suspended. `ready_return_count` includes both time-slice preemption and explicit relinquishment according to the source comments; it is not equivalent to a confirmed context-switch count.

**Usefulness:** Helps diagnose task completion, exception and blocking/lifecycle behaviour.

### 4.4 Wrapper diagnostics and system summary

- `wrapper_entries`: calls entering the wrapper.
- `wrapper_matches`: calls matched to a registered task VM.
- `wrapper_unmatched`: calls that could not be attributed.
- Pointer fields: diagnostic addresses, not performance metrics.
- `total_dispatches`: sum of matched task VM-call dispatches.
- `task_handoffs`: increments when the index of the current matched task differs from the previous matched task. It is a change between observed matched VM owners, not a direct observation of every scheduler context switch.
- `total_task_cycles`: sum of tracked task VM-cycle totals.
- `non-task residual`: `benchmark_cycles - total_task_cycles` when the task sum does not exceed the benchmark total; otherwise the report marks it unavailable.

The residual is not a direct measurement of scheduler time. It can contain scheduler/runtime work, wrapper work outside task intervals, interrupts outside/inside the measured segments as applicable, and other benchmark work. A negative residual is an accounting warning, not a metric to reinterpret as time.

## 5. Scheduler profiling

Scheduler events are recorded through `mrbc_task_profiler_record_scheduler_event()`, which searches the registered task list for the matching TCB and increments a per-task counter.

| UART report label | Recording point | Meaning and limitation |
|---|---|---|
| `Voluntary yield calls` | `mrbc_relinquish(tcb)` | Counts calls to the relinquish/yield operation. It is not a separately timed yield latency or proof of a completed handoff. |
| `Time-slice expirations` | The scheduler decrements `timeslice` and observes it become zero | Counts the time-slice expiration condition, at which the VM preemption flag is set. It does not measure the eventual handoff. |
| `Scheduler preemption requests` | `preempt_running_task()` marks a running task's VM preemption flag | Counts requests/flag-setting events for running tasks. It is not proof that a context switch completed. |

**Developer question:** How often do tasks call relinquish, reach their time-slice expiration condition, or receive scheduler preemption requests?

**Usefulness:** Helps characterize cooperative and time-slice scheduling behaviour and identify unexpectedly frequent scheduling events.

**Limitations:** These are event counts only. No scheduler latency, context-switch duration, blocked duration or completed-switch count is measured. The current event recorder performs a registered-task lookup for each recorded event.

**Runtime overhead:** Scheduler hook calls and task-list lookup when enabled; not yet measured.

## 6. Memory profiling

### 6.1 Pool statistics

**Developer question:** How did allocator pool usage and the sequence of used/free blocks change between the before and after snapshots?

**Implementation:** `mrbc_memory_report_start()` calls `mrbc_alloc_statistics(&before)` before the DWT timer starts. `mrbc_memory_report_finish()` calls `mrbc_alloc_statistics(&after)` after the DWT timer has stopped.

The report displays initial and final `total`, `used`, `free` and `Used/Free block transitions`, along with signed used/free deltas.

**Timing boundary:** These two snapshots are outside `benchmark_cycles`. The allocator's normal operation during `mrbc_run()` is inside the benchmark interval.

**Used/Free block transitions:** During the physical-block walk, the first block establishes the initial used/free state. The counter starts at zero and increments once whenever a subsequent block has a different used/free state from the preceding block. It therefore counts adjacent used/free state boundaries (equivalently, changes between used and free runs). The internal statistics member may still be named `fragmentation`, but the UART report exposes it as `Used/Free block transitions`. It is not a standardized fragmentation percentage, a measure of free-space external fragmentation, or a direct measure of the largest free block.

**Usefulness:** Provides a before/after view of pool consumption and a simple count of how often used and free regions alternate in physical block order.

**Limitations:** A before/after snapshot can hide transient peaks during execution. The transition count is a simple layout descriptor; it does not quantify the size of the largest free block, total free-space usability, allocation success probability, or a standard fragmentation ratio.

### 6.2 Allocation event counts and requested bytes

**Developer question:** How much allocation activity occurred during the benchmark?

**Implementation:** When `MRBC_ENABLE_ALLOC_EVENT_PROFILING` is enabled, hooks in `alloc.c` update `alloc_event_stats`. The memory report snapshots event statistics at the start and finish and reports counter differences.

- `allocations`: successful allocation-record events.
- `frees`: recorded free events.
- `reallocations`: calls entering `mrbc_raw_realloc()`; this increments at function entry, so it is a call count, not a count of successful reallocations only.
- `failures`: allocation failure events recorded on the allocator's failure path.
- `successful_requested_bytes`: requested sizes added by successful allocation/resize recording paths; it is not current live memory or a count of unique bytes retained.

**Timing boundary:** Event hooks execute during the benchmark and contribute to runtime overhead. The report's snapshot and printing execute outside the DWT benchmark interval.

**Usefulness:** Reveals allocation-heavy workloads and repeated allocation/free/reallocation activity. Counts and requested bytes can indicate pressure and churn, but do not identify allocation call sites or measure allocation latency.

### 6.3 Live, peak and block-walk usable bytes

**Developer question:** How many usable allocator-pool bytes are live, and what high-water mark was observed?

**Implementation:** The event profiler tracks live usable bytes by adding usable block bytes after successful allocation, subtracting them on free, and applying the usable-size difference on resize. The report start synchronizes the event profiler's live count to `mrbc_alloc_calculate_live_usable_bytes()` and sets the peak baseline to that starting live value. A separate block walk is performed at report start and finish.

- `live_usable_bytes`: tracked live usable bytes, reported at start and finish.
- `peak_usable_bytes`: highest tracked live usable-byte value since the report-start baseline was synchronized. The printed value is an absolute high-water mark, not a delta above the starting baseline.
- `block-walk usable`: independently calculated live usable bytes from the allocator's physical-block walk, shown before and after.
- `accounting_errors`: event-accounting underflow/error counter; the report prints the difference across the benchmark.
- `live accounting check`: compares final event-tracked live usable bytes with the final block-walk result.

**Usefulness:** Estimates application memory requirements, exposes peak live usage, and provides an independent consistency check between event accounting and allocator state.

**Limitations:**

- Live/peak usable bytes describe allocator usable payload capacity according to this implementation; they are not the same as total pool bytes or application-level object sizes.
- The peak value includes the starting live baseline.
- Allocation-event totals do not provide allocation-site attribution or latency.
- Correctness depends on every relevant allocator path updating the event counters consistently; the live accounting check is useful but does not by itself validate every event count.

**Runtime overhead:** Event updates occur in allocator paths during `mrbc_run()` and are part of the overhead being evaluated. Start/finish block walks and report printing are outside `benchmark_cycles`.

## 7. Counter width and overflow summary

| Measurement storage | Current width | Risk |
|---|---:|---|
| DWT `CYCCNT` | 32-bit | Wraps after \(2^{32}\) cycles; no overall extension/detection |
| `benchmark_cycles` | 32-bit | Cannot represent a whole run longer than one complete counter period |
| Opcode fetch count per opcode | 32-bit | Individual opcode count can wrap |
| Opcode cycle total per opcode | 32-bit | Accumulated measured cycles can wrap |
| Opcode cycle sample count per opcode | 32-bit | Sample count can wrap |
| Per-task individual elapsed sample | 32-bit | A single VM call spanning a full counter period is not represented correctly |
| Per-task accumulated total cycles | 64-bit | Much larger range; its inputs are still 32-bit elapsed samples |
| Allocation event counters/byte totals | `unsigned int` | Width is target/toolchain-dependent; no explicit saturation/overflow reporting in the inspected code |

At the observed 84 MHz clock, one 32-bit DWT period is approximately:

\[
\frac{2^{32}}{84,000,000}\approx51.13\text{ seconds}
\]

## 8. Measurement overhead status

No measured overhead values are asserted in this specification. The expected instrumentation work is:

| Feature | Work added during benchmark | Overhead status |
|---|---|---|
| Opcode counting | One volatile counter increment per opcode fetch | Not measured |
| Opcode cycle profiling | DWT start/end reads, cycle accumulation and sample increment per opcode | Not measured |
| Task profiling | GNU linker wrapper, task lookup, DWT reads, per-dispatch statistics and outcome accounting | Not measured |
| Scheduler profiling | Event-hook calls, registered-task lookup and counter increment | Not measured |
| Allocation event profiling | Counter/live-byte updates in allocator paths | Not measured |
| Memory report | Start/finish snapshots, block walks and output; outside current DWT benchmark boundary | Not measured as separate wall-time cost |

Binary flash and static-RAM costs have been measured separately in the 72-configuration build matrix. Those binary-size results do not quantify runtime overhead.

## 9. Known limitations and claims to avoid

Until further validation, the profiler should avoid claiming that:

- opcode cycle values are pure handler costs; they cover dispatch plus handler execution within the measured interval;
- the removed whole-benchmark-cycles-per-fetch ratio represents opcode latency; the current average uses measured opcode cycle samples;
- tracked VM share is a share of whole benchmark time; only benchmark share uses `benchmark_cycles` as its denominator;
- scheduler preemption requests, voluntary yield calls or time-slice expirations are completed context switches;
- used/free block transitions are a fragmentation percentage or a direct measure of allocatable free-space quality;
- allocation counts explain where allocations originate;
- peak live usable bytes equal total SRAM or total allocator-pool capacity;
- current DWT totals are valid for arbitrary-duration runs without overflow handling.

## 10. Source map

Primary implementation files inspected for this specification:

- `firmware/Core/mrubyc/profiler.c` — DWT initialization, start and stop.
- `firmware/Core/mrubyc/start_mrubyc.c` — benchmark setup, measurement boundary and report order.
- `firmware/Core/mrubyc_src/vm.c` — opcode fetch and opcode cycle sampling.
- `firmware/Core/Src/opcode_report.c` — overall, frequency and opcode-cycle report calculations.
- `firmware/Core/mrubyc/task_profiler.c` — VM wrapper, task statistics, outcomes and report calculations.
- `firmware/Core/mrubyc_src/rrt0.c` — scheduler event recording points.
- `firmware/Core/mrubyc/memory_report.c` — before/after memory snapshots and report output.
- `firmware/Core/mrubyc_src/alloc.c` — allocation event hooks, pool statistics and live usable-byte walk.

## 11. Measurement perturbation and non-interference

The profiler is intended to observe workload execution and update profiler-owned counters; the reporting changes described in this specification do not intentionally change application results or allocator decisions. For example, the used/free transition calculation updates only the returned statistics structure and does not alter allocator blocks or allocation policy.

That does **not** mean the profiler is timing-neutral. DWT reads, counter increments, wrapper logic, task lookups and allocator/scheduler hooks execute additional instructions. They consume cycles and can shift timing relationships in a real-time system. Depending on workload and scheduler timing, that may change when a time-slice expires or how many VM dispatches occur in a run, even when the bytecode workload is unchanged.

In the comparison runs captured during Stage 1.1, the opcode fetch total remained 140,679 while the observed task dispatch total changed from 42 to 43. This is evidence of run-to-run variation in the current test setup; it does not by itself identify the cause or prove that instrumentation caused the difference. Stage 1.4 must quantify overhead, and Stage 1.3 must establish repeatability and correctness under controlled conditions.

The project should therefore make two separate claims only when supported by tests:

- **Functional non-interference:** profiler instrumentation does not change workload outputs or allocator/scheduler decisions beyond the explicitly instrumented observation hooks.
- **Timing perturbation:** the added execution cost and any resulting scheduling variation are measured and documented; zero timing impact must not be claimed.

## 12. Follow-up validation questions

These require targeted tests and are intentionally not treated as proven by this specification:

1. Verify the `used`, `free` and used/free-transition calculations against controlled allocator pool layouts, including edge cases such as an empty or single-run pool.
2. Verify opcode counts against a tiny known bytecode workload with independently predicted opcode frequencies.
3. Check whether 32-bit per-opcode cycle/count accumulators can overflow under expected benchmark lengths.
4. Verify task pointer matching for all supported workload/task creation paths, including unmatched VM calls.
5. Design scheduler tests that distinguish yield calls, time-slice expiration, preemption requests and completed task handoffs.
6. Re-run the memory accounting validation harness and preserve its successful cases as tests; validation is currently disabled by default and is not automatically run by the benchmark path.
7. Measure overhead and run-to-run variation for each independently configurable feature.

---

**Document status:** Stage 1.1 specification is complete for the current implementation. It defines the reported metrics, measurement boundaries, formulas, known exclusions and current unmeasured overhead. It is not a certification of measurement accuracy or timing neutrality; those require the Stage 1.3 correctness and Stage 1.4 overhead experiments.

## S0.6 physical scope (2026-12-18)

See [execution evidence](../stage0_results/s06_exec_4c5hZa/README.md). On the tested F401RE the active-window cycle counter tracked TIM2 across short spans and rollover. It stopped during the observed debug halt. WFI windows included counter progression. Exclude debugger halts and ambiguous multiple wraps. The raw report uses integer floor(cycles × 1000000 / SystemCoreClock). The 84 MHz value is nominal. TIM2 shares the oscillator. Host timestamps and UART arrival are sequencing aids only. Zero sample dispersion does not bound clock error, instrumentation bias, oscillator drift, interrupt phase or between-device variation.

External absolute timing calibration — NOT EXECUTED: independent calibrated equipment unavailable.
