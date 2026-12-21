# S1.5 • Cost evidence and matched experiment design

## What was actually measured

Evidence under [s1.5](../../stage1_results/s1_contract01/s1.5/). No hardware interaction during Stage 1. Current firmware, the isolated contract and the future MVP have different identities.

### Stack and static resources

The [target inspection](../../stage1_results/s1_contract01/s1.5/target.log) checks four archived S0.Rc ELFs against their original manifests and size tables. Within each pair compiler commands, tools, payloads and runtime policy agree. Only .cproject and profiler_config.h input identities differ. The project XML change is wrapper linkage. The link comparison removes only the temporary script directory and checks the wrapper argument separately. The ELF scheduler branch changes from direct to wrapped. Bits 3 and 4 change **together**, including registration and reporting. Other probes remain enabled. This is a legacy static contrast.

|Archived image|Flash bytes|Static RAM bytes|Difference for task + scheduler|
|---|---:|---:|---|
|Debug 1100110|136176|40176|Control|
|Debug 1111110|140700|40852|+4524 flash, +676 RAM|
|Release 1100110|86536|39136|Control|
|Release 1111110|89700|39820|+3164 flash, +684 RAM|

Recompiled only ten translation units per Release variant with the recorded GCC 14.3.1, flags, archived feature header and digest-checked source copies. All 20 objects matched the recorded hashes. Five existing disabled-task unused-local warnings remain. The [linked instructions](../../stage1_results/s1_contract01/s1.5/callpath.log) corroborate the corresponding compiler stack estimates.

|Selected Release path at VM entry|main|start_mrubyc|mrbc_run|wrapper|mrbc_vm_run|Frame sum|
|---|---:|---:|---:|---:|---:|---:|
|Direct|48|8|32|—|96|184 B|
|Matched registered wrapper|48|24|32|24|96|224 B|

These are selected static frames. They exclude deeper VM and native calls, asynchronous exceptions, interrupt or FPU stacking, library internals and other execution paths. GCC marks some functions as ignoring inline assembly. The additional 40 bytes on this path cannot establish actual production stack consumption. Compiler output also lists 72 bytes for opcode_report, 48 for enabled task report and 24 for memory report. Do not sum sequential frames. Verify peak stack separately.

### Controlled native comparisons

The [predeclared pilot](../../stage1_results/s1_contract01/s1.5/native-plan.md) used Linux x86-64, GCC 16.2.1, -Os, project diagnostics and assertions disabled, no HAL tick. The separate timing binaries were checked against matching source configurations built with ASan and UBSan and the inherited native alignment exclusion. LeakSanitizer could not run under sandbox tracing in two initial attempts. The authorized host retries ran all eight primary and two follow-up checks successfully. Both failure logs are retained. No sanitizer finding was reported by those successful checks.

The host substitutes CLOCK_MONOTONIC nanoseconds for the inner hardware reads. Outer measurements use thread CPU time. Each row below has 30 alternating pairs with 15 in each order. Columns A and B are medians. Δ is the median of paired B − A, which need not equal the difference of column medians. SD is the sample standard deviation of differences. Batches measure averages, without interrupt-latency guarantees.

|Contrast and unit|A|B|Δ|SD|Positive pairs|
|---|---:|---:|---:|---:|---:|
|Raw observation → extended model, ns/read|44.4|50.4|+6.5|7.3|24|
|Dummy direct → legacy wrapper, ns/call|4.8|79.0|+73.4|16.4|30|
|Five benchmark arrays, separate host binaries, μs/run|2010|1518|−526|276|1|
|Same-image direct → legacy wrapper, μs/run|1502|1482|−45|178|11|
|Same-image direct → direct, μs/run|1475|1501|+29|189|17|
|Python validation → validation plus framing, μs/report|1064|1224|+162|114|29|

See [raw reductions](../../stage1_results/s1_contract01/s1.5/measured/summary.json), [single-image investigation](../../stage1_results/s1_contract01/s1.5/control.log) and [second reduction](../../stage1_results/s1_contract01/s1.5/recheck.log). The first two contrasts use 100000 operations per run. Codec batches use 20 iterations of the active eight-task example per run. The reference encoder includes host validation. Its measured cost does not estimate a target serializer.

**Discrepancy.** The separate legacy host builds (0000000 and 0010000) moved mrbc_vm_run from 0x414b99 to 0x414ede with identical symbol size. The unexpectedly negative workload delta appeared in both orders. An additional [control](../../stage1_results/s1_contract01/s1.5/same-image-plan.md) held placement fixed, charged both paths an identical selection branch and dispatch observer, and interleaved direct/direct pairs. It confirmed the same 20-call order, five dormant tasks, normal scheduler return and native pool endpoints 13192 → 13020 bytes. The wrapped path recorded five completions. No independent comparison of every Ruby result was made. The small signed difference in the control is within the observed spread. Placement, host execution variability and other layout effects remain plausible contributors. The cause is unresolved. Neither a speedup nor a general slowdown follows. The 20 host calls and the 37 physical S0.6 diagnostic calls have distinct scheduling conditions.

### Proposed limits and hypotheses

|Quantity|Starting objective and basis|Required decision evidence|
|---|---|---|
|Flash|Fit the 512 KiB region and account for load addresses, vectors, tables and initialized data. Investigate SUMMARY approaching the current legacy full Release size of 89700 B before adding detail.|Compare matched maps, load segments and disassembly. This review trigger uses a historical scale, not an accepted cost ceiling.|
|Static RAM|Provisional 2 KiB SUMMARY working set including serializer scratch. The isolated [ARM layout](../../stage1_results/s1_contract01/s1.5/layout.log) uses 1472 B for eight tasks (184 B each), 320 B session, 161 B line and seven padding bytes, total 1960 B. This leaves 88 B against the trial objective. The [decimal symbol check](../../stage1_results/s1_contract01/s1.5/closure-audit.log) includes alignment.|Check final BSS and data, linker padding, descriptors, library state and worst stack/heap concurrence against 96 KiB. No production fit claim.|
|Collection|Zero instrumentation allocations inside hooks and zero reduction of the existing 30720-byte pool. Eight lifetimes, bounded lookup, saturation and status flags. Partial metadata in the layout has eight slots. Beyond those mark affected rows invalid with coverage loss.|Stress full slots, interrupted operations, overflow and fatal paths. Task keys index a predeclared mapping in host plan or flash, with unknown fallback.|
|Latency|No blocking or printing in hooks. Require a proven service gap, no lost ticks attributable to probes and adherence to declared application deadlines. At nominal 84 MHz one 1 ms tick corresponds to 84000 active cycles, a scale for interference, never a safe masking allowance.|Measure saved-mask sections, worst observed wake delays and interrupt response under load. Final bounds require real application slack and worst-case analysis.|
|Report|Stream one line at a time. Prefer less than one nominal second of wire occupancy for the reference-size summary when achievable. At 115200 8N1 that is 11520 bytes. The eight-task sizes motivate the trial objective.|Measure formatting separately from final wire drain and backpressure. No claimed upper time bound from byte count.|
|Later modes|No resident sample or trace arrays in MVP. Budget capacity × entry stride plus producer metadata, index alignment, stack and loss counters before each later stage.|Use observed peak rates, drain bandwidth and required capture duration. Reject a reservation that would displace validated application margin.|

The [synthetic sizing case](../../stage1_results/s1_contract01/s1.5/sizing/eight.m2) has two active and six dormant tasks with exception outcome, 9075 bytes, ideal serialization 0.788 s. The separate [active case](../../stage1_results/s1_contract01/s1.4/active/eight.m2) has 8690 bytes, 0.754 s nominal. Both contain 188 logical rows, 184 sent, with four ratios computed on the host. Unavailable reasons can take more space than small numbers. A conservative maximum R line is 132 bytes including LF from schema field limits. At most 224 such lines plus 12 other lines at 160 B fit within 31488 B and the independent 36000 B cap. At capacity, actual wall time can exceed the ideal line time. No MCU formatting or UART latency was measured here.

## ADR 6 • Matched revision before overhead claims

R0-P is the frozen experimental anchor (10855963 cycles per accepted physical observation) and R0-C is the compatibility anchor (15253849). Each has ten observations on the qualified configuration. R0-P disables project assertions but linked libraries retain assertion references. Both diagnostics and assertion policy differ. Neither reference implements architectural OFF. B0 remains archival. Do not reflash or use any of these alone as the denominator for changed code.

### Future physical protocol, separate authorization required

1. Assign new IDs to the candidate and an OFF control at one exact revision including dirty inputs. Verify runtime, compiler and linker identities and commands, effective flags, board, clock, pool, workload hashes, order, task priorities, interrupt sources and window boundaries. Change one capability at a time after the full OFF/SUMMARY contrast. Record inseparable groups explicitly. Preserve ELF, MAP, commands, raw captures, disassembly and hashes for every variant. Use a second matched pair if the common harness changes.
2. Inspect a plain OFF image first. For timing use two separate matched test images with an identical external-to-profiler harness and declared cost. A single coordinator owns the counter lease and grants both the harness and profiler read access. The harness uses the same reads and brackets the same mrbc_run call in both. A profiled image may consume that epoch but never reset it. The harness must not introduce collection into ordinary OFF. Measure empty brackets for that exact build and placement with a known interval bound. Retain raw values. Never apply the historical 18-cycle empty-window observation or an across-build constant correction.
3. Predeclare a pilot of ten pairs, alternating AB and BA five times, matching the evidence scale of S0.6. Each attempt starts after verified programming when changing images, quiet serial line, new capture before reset and detached debugger. No discarded warm-ups. Record all attempts with a unique token, power/reset cause, stimulus and board conditions. Require valid epoch, outcome and workload invariants and a complete frame or equivalent external harness evidence. Preserve incomplete attempts, timeouts, failures and duplicates separately. Never replace scheduled rows silently. Extend only under a predeclared precision rule and authorization.
4. Report individual data, count by disposition, extrema, mean, median, sample SD, signed paired differences and order sensitivity. For positive matched baseline A, slowdown = (B − A) / A for each pair. Always give the denominator and uncertainty sources. Check pairing, observer effect, placebo variation, layout, task order and interrupt phase. Treat unresolved shifts as inconclusive. Identical observations cannot establish zero error. Use active cycles and explicitly labelled nominal conversions only.
5. Protect and restore existing target firmware under a separately approved backup, verification and recovery plan. Never alter security settings. No device procedure in this document authorizes attachment, programming or execution.

|Experiment|Measurement boundary and controls|What to retain|
|---|---|---|
|Stack and pool|Read linker limits and .su call paths. In authorized diagnostic builds reserve and pattern only proven unused stack before the observed path, exclude guard, live frames and libc heap. Combine minimum observed MSP/PSP samples, post-window scan and exception nesting stress. Include FPU lazy stacking where applicable. Measure setup, run and report separately. Compare heap and pool walks plus event peaks at identical endpoints.|Memory map, direction, margins, overwritten extent, unobserved stores, probe cost, recursion and worst interrupts. A watermark is an observed bound, never proof of worst case.|
|Local hook|Use the same call site and code alignment where possible. Vary matched/missed first/last task slot, transitions and paths, saturations and contention. Batch K equivalent events against a same-code empty fixture. Report raw blocks and paired difference divided by K. Preclude hidden wraps. Keep compiler barriers and inspect the actual call.|Individual and batched distributions, masked spans, observation cost. A helper loop cannot predict a workload delta.|
|IRQ and scheduler|Use a separately leased timer with a known compare edge and documented clock. Capture request-to-ISR-entry response, service body, mask windows and wake-to-running maxima under controlled background load. Cover the tick boundary, idle and blocked tasks. Align available state diagnostics, order and outcomes with an observer present on both sides.|Resource ownership, freeze bits, clock ratios, missed/coalesced interrupts, nesting, event counts and user deadlines. No subtraction of partial ISR observations.|
|Report|Time model traversal, formatting, enqueue, last-byte transmit complete and host processing separately. Compare suppressed, sink and actual transport variants. Do not include post-stop output in scheduler overhead.|Wire bytes, baud and framing, waits/errors/drops, capture and CRC. Host receipt times are not calibrated MCU times.|
|Sampling and trace|Later compare disabled/enabled sources, fixed rates, attribution fidelity, buffer fill/drop and drain separately. Use controlled known hotspots and deterministic event sequences. Sweep capacities within measured margin.|Service cycles, interrupt delays, lost/unknown samples, sequence gaps and achieved coverage.|
|End-to-end|Use an additional common outer launch-to-completion boundary if setup or reports matter. Preserve the inner scheduler measurement separately. Check expected outputs and failure paths beyond status, including test oracles for the Ruby work.|New build identities, matched pairs, result digests, dispatch and state changes, observed dispersion and known blind spots.|
