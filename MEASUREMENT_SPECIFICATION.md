# Measurement specification

This specification covers default legacy UART, experimental SUMMARY and host validation. It does not certify target timing. The typed source catalogue is `prototypes/stage1/catalogue.psv`; firmware serialization is in `firmware/Core/mrubyc/profile_report.c`. Tests check the catalogue and decoder together.

## Default legacy UART

The application counter spans mrbc_run after initialization and task creation, before printing. The 32-bit DWT window wraps after about 51.13 seconds at 84 MHz. Microseconds are floor(cycles × 1,000,000 / clock Hz). Legacy counters do not prove absence of wrap. Task VM cycles sum timed dispatch calls, including interrupt and runtime work. Averages use integer division. Tracked VM share divides by total registered VM cycles. Benchmark share uses whole-window cycles when consistent. Shares are rounded to tenths of a percent. A zero denominator gives N/A. Owner changes compare adjacent dispatched identities. Yield calls, time-slice expirations, preemption requests and actual changes measure different events.

Opcode frequencies count fetch observations. Per-opcode samples include dispatch and handler execution. Counters and sampling calls perturb timing. Current text reports total observed opcode cycles, sample count and cycles per sample truncated to hundredths. Historical Average cycles/fetch uses whole-window cycles divided by fetches. These averages are distinct. Per-opcode totals use 32-bit counters. Neither timing series gives exclusive Ruby costs.

The memory window starts after task setup. Before and after used/free bytes and block transitions describe the pool. Historical Fragmentation is a transition count. Successful request bytes measure traffic. Peak live usable bytes measure concurrent usable allocation. Block-walk checks reconcile live bytes. Accounting errors invalidate the observation. No fixed overhead correction is applied.

Studio retains raw file identities and normalized per-report fingerprints. The supported full legacy frame starts at TASK PERFORMANCE REPORT and ends after Total measured opcode cycles at the final separator. Missing optional data can produce partial views. Duplicate occurrences are retained for inspection. Only complete descriptive imports can enter the descriptive comparison, and identical report fingerprints are rejected. Legacy text has no authenticated target, workload or clock binding. Always record source, build, reset conditions and task mapping separately.

## Modes and admission

Existing legacy switches remain the default. Explicit OFF builds disable optional profiling. SUMMARY selects one compiled capability mask for window, VM, task state, latency, requests, heap and allocation. DIAGNOSTIC, HOTSPOT and TRACE are design directions, with no production implementation here. Runtime debugging and profiling selection are separate controls. A capability must be compiled and selected. Missing, disabled, unsupported, invalid, partial and unavailable are distinct from measured zero. A report can be complete yet contain unusable rows.

A selected SUMMARY session freezes target, build, mode, mask, task keys, pool geometry, clock assumptions and session token. A 32-character token is reserved before the attempt and cannot be reused. M2 reports include a BUILD banner, versioned session header, task declarations, typed rows, a normal or abnormal outcome, loss counters and an END record with byte length and CRC. A valid frame alone does not prove physical execution or process success. The host journal retains original raw bytes, failed attempts and explicit replacements.

## Timing and boundaries

The target uses a 32-bit DWT CYCCNT counter at the declared 84 MHz clock on the STM32F401RE. Counter ownership, progression and continuity are admission requirements. A short window must fit a reviewed bound. Long windows require serialized observations and reviewed extension across wraps. A debugger halt can stop CYCCNT while another timer continues. Debugger state, sleep behavior, IRQ effects and natural wrap require physical evidence. An unassured or failed epoch invalidates cycle values. Tick continuity has its own gate. Native process clocks are synthetic and cannot qualify target cycle performance.

Application cycles span the opened execution window through the final boundary. Inventory before opening and reconciliation and UART output after closing are excluded. Task VM cycles sum paired outer entries and returns. They include runtime helpers, C extensions and IRQ time. Task state residence uses committed scheduler transitions and can overlap VM spans. A ready or priority request is not a confirmed switch. Wake and response maxima need an observed population. Logical idle is no-ready time, not proof of physical sleep. A residual after subtracting known VM intervals is unknown, not instrumentation overhead or scheduler time.

## Memory and costs

Heap snapshots distinguish live usable bytes, occupied physical pool bytes, free bytes, largest free payload, free blocks and transitions. Fragmentation is derived as `(free - largest) / free` in parts per million when free is positive. Pressure is occupied physical bytes divided by arena bytes. Neither block transitions alone nor allocation request totals prove fragmentation or live occupancy. Allocation traffic sums successful requested arguments. Peak usable allocation is an observed maximum. Failures and accounting errors are explicit. Zero free makes fragmentation unavailable.

Static Flash is linked allocatable non-RAM sections. Static RAM includes initialized data, BSS, linker heap and minimum stack reservations, with padding accounted separately. It does not establish actual stack high-water or complete working set. The matched OFF and SUMMARY linked images differ by 9,640 Flash bytes and 1,608 static RAM bytes in the retained controlled example. Dynamic memory, runtime, hook, serialization, observer and UART costs need separate matched observations. Legacy opcode frequency counts dispatch observations. Legacy opcode cycles are inclusive observations with their original wrapper and runtime semantics and no claim to exclusive Ruby cost.

## Validity and comparison

For each metric validate identifier, unit, width, subject, point, capability, coverage, outcome, saturation and source-specific consistency. Preserve a machine-readable reason when a value is denied. A native observation requires a successful independent process, valid function and unique evidence. Comparison checks build controls, workload and runtime configurations, origin, clock, task mapping and selected metrics. Changed workload contrasts require the matching human review. Replay never creates another experimental unit. Synthetic cycle rows are prohibited for target performance.

Matched pairs are scheduled slots, including AB and BA order. A failed attempt leaves its position open for an explicit replacement. The primary descriptive estimate is the median of eligible candidate minus baseline differences. Percentage change uses each baseline denominator, percentage reduction reverses its sign for a lower-is-better duration, and speedup is baseline divided by candidate. Difference of medians, median paired difference, mean paired ratio and ratio of means differ. Zero denominators are unavailable. Integers and rational strings retain exact arithmetic where supported. Sample standard deviation and coefficient of variation are decimal approximations. No population confidence interval, significance claim or general optimization verdict is supplied.

## SUMMARY metric catalogue

The unit, capability and validity columns below come from the maintained typed catalogue. All 40 identifiers are checked by the host validation tests. The source and limit columns preserve each definition and its interpretation boundary.

|ID|Meaning|Unit|Collection source|Capability|Validity|Interpretation limit|
|---|---|---|---|---|---|---|
|app.cycles|Scheduler window|cycles|open and close|window|closed continuous epoch|Includes scheduler, VM, idle, IRQ and probe work, excludes reports|
|vm.dispatches|VM calls|count|call entry|vm|all outer entries|Include unmatched, exclude startup|
|vm.unmatched|Unmatched calls|count|registry miss|vm|all lookups|Exclude matched calls|
|vm.changes|Owner changes|count|adjacent dispatch IDs|vm|adjacency known|Exclude first and unknown pairs, include across idle|
|task.calls|Task dispatches|count|identified entry|vm|registered|Outer scheduler calls only|
|task.cycles|Task VM cycles|cycles|call and return|vm|paired and continuous|IRQ and native inclusive, exclude caller bookkeeping|
|task.completed|Completed activations|count|VM return 1|vm|paired returns|Exclude yield, exception and explicit termination alone|
|task.exceptions|Exceptional endings|count|VM return 2|vm|paired returns|Escaped exceptions only|
|task.ready|Ready residence|cycles|state transition|state|continuous lifecycle|READY only, includes time while others run|
|task.running|Running residence|cycles|state transition|state|continuous lifecycle|RUNNING only, excludes wait inside call|
|task.waiting|Wait residence|cycles|state transition|state|continuous lifecycle|WAITING only, excludes suspended wait|
|task.suspended|Suspended residence|cycles|state transition|state|continuous lifecycle|SUSPENDED regardless of reason|
|task.dormant|Dormant residence|cycles|state transition|state|continuous lifecycle|DORMANT until deletion or restart|
|sched.idle|Logical idle|cycles|idle branch enter and exit|state|paired idle spans|Include intervening wake IRQ, exclude final exit test and physical residency inference|
|task.ready_n|Ready observations|count|ready to running|latency|both endpoints|Only complete ready episodes|
|task.ready_max|Maximum ready delay|cycles|ready to running|latency|ready_n positive|Exclude censored episodes|
|task.wake_n|Sleep wakes dispatched|count|sleep wait released|latency|both endpoints|Ready subset from sleep, include explicit early wake|
|task.wake_max|Maximum wake delay|cycles|sleep wake to running|latency|wake_n positive|Exclude mutex, join, resume and time before actual ready|
|task.censored|Censored ready episodes|count|open boundary or interrupted ready|latency|state coverage known|Once per episode, never a fabricated latency|
|task.late_ticks|Latest timer wake|ticks|tick minus stored deadline|latency|valid signed horizon and at least one timed wake|Timer wake only, includes strict greater test|
|task.yields|Yield requests|count|relinquish|requests|site coverage|Include repeat requests, exclude sleeps|
|task.preempt|Preemption requests|count|preempt_running_task write|requests|site coverage|Exclude tick slice, blocking and exception flags|
|task.slice|Timeslice requests|count|slice reaches zero|requests|tick coverage|Head even when not RUNNING|
|task.response_n|Request responses|count|first active request to VM return|requests|paired|One pair per invocation, exclude inactive targets|
|task.response_max|Maximum request response|cycles|first active request to VM return|requests|response_n positive|Includes handling and IRQ, no switching assumption|
|heap.live|Live usable|bytes|used block walk|heap|valid full walk|Includes used tail payload, excludes headers|
|heap.occupied|Physical used blocks|bytes|used block walk|heap|valid full walk|Includes headers and sentinel, excludes pool header|
|heap.free|Aggregate free payload|bytes|free block walk|heap|valid full walk|Subtract one used header per free block|
|heap.largest|Maximum free payload|bytes|free block walk|heap|valid classes and representable request|Exclude alignment overhead and used header, zero when full|
|heap.holes|Free blocks|count|free block walk|heap|valid full walk|Each physical free block once|
|heap.edges|Used/free transitions|count|neighbor walk|heap|valid full walk|Include terminal block, no edge before first|
|heap.fragment|Free payload dispersion|ppm|host free and largest|heap|free positive|Exclude headers, undefined when full|
|heap.pressure|Physical pressure|ppm|host occupied and arena|heap|nonzero arena|Arena excludes pool header, includes sentinel|
|alloc.requested|Successful requested bytes|bytes|success and resize|alloc|all size arguments known|Per committed request, exclude failure and repeated internal credit|
|alloc.peak|Peak usable|bytes|seed and event deltas|alloc|seed and reconciliation agree|Include simultaneous moving blocks, exclude startup peaks|
|alloc.new|Allocation successes|count|allocation commit|alloc|event coverage|Include moves, no-free growth and fallback once|
|alloc.freed|Blocks released|count|accepted free|alloc|event coverage|Include old moved block, exclude invalid and null|
|alloc.resizes|Realloc attempts|count|raw realloc entry|alloc|event coverage|Include null, zero, moving and failed calls|
|alloc.failures|Failed requests|count|out of memory branch|alloc|record available|Before abort, exclude invalid pool init|
|alloc.errors|Accounting errors|count|checked update and reconcile|alloc|detector active|Underflow, overflow or mismatch, exclude ordinary OOM|


## Studio evidence display

The SUMMARY inspector exposes all 40 catalogue definitions with their canonical ID, unit, scope, interpretation and validity requirements. The displayed observations retain task lifetime, point, availability, coverage and validation reason. Missing values stay unavailable. The versioned Studio API serializes integers outside JavaScript’s safe range as decimal strings and preserves exact statistical fractions as rational strings.

M2 syntax and CRC checks establish frame integrity. Imported M2 fields and structured session claims require separate firmware and execution provenance. Studio retains them for restricted inspection. A successful supervised native process can support functional and allocation observations. Its timebase stays synthetic. A matched review binds the exact design, journal heads, workloads and paired measurement identities before an application contrast is eligible. A generated report may document a prohibited comparison.

The Tasks workspace separates lifetime IDs from task names. Native charts admit only validated cycle measurements with valid timing assurance. Legacy VM share remains descriptive and interrupt-inclusive. A missing latency population is unavailable rather than evidence of zero delay.

Standalone M2 diagnosis records what the bytes establish, including missing END, bad CRC, incomplete framing or a diagnostic response. A BUILD banner alone cannot establish build identity or process disposition. Validated attempt records supply those conclusions when the associated evidence supports them.
