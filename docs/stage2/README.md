# Stage 2 • production MVP software submission

19 December 2026 · [Evidence and reproduction](../../stage2_results/s2_mvp01/README.md) · [Metric register](metrics.md) · [Proposed physical protocol](physical.md)

## 1. Executive summary

S2.1–S2.6 pass internal software review for the timer-enabled STM32F401RE port. The production firmware offers explicit compiled OFF and bounded SUMMARY alongside the existing legacy build. Native tests exercised the actual hooks, allocator, serializer and host decoder. CubeIDE produced 15 selected images including repeat builds, plus two isolated interrupt observers. The principal OFF and SUMMARY repetitions were byte-identical within each configuration on this machine.

Full SUMMARY added **9,640 Flash bytes and 1,608 static RAM bytes** to Release P OFF. All 40 MVP definitions have a tested disposition, including two host calculations. No Stage 2 image has run on a board. Timing validity requires an independent service argument. Stack high-water, actual latency, slowdown, delivery and the complete working-set objective await physical evidence.

## 2. Owner decision carried forward

The [separate owner decision](../handover/11-stage-1-acceptance-and-stage-2-authorization.md) accepts S1.1–S1.5 for design, prototypes and the [implementation specification](../stage1/stage2-entry.md). It supersedes the historical pending-review text. The original Stage 1 seal and contract remain intact. Stage 0 physical acceptance applies to the earlier images under their recorded conditions. R0-P remains the frozen experimental reference, R0-C the compatibility reference and B0 archival.

## 3. Software acceptance matrix

Each row links to a separate internal technical review. PASS is limited to the stated gate.

|Increment|Decision and decisive evidence|Remaining gate|
|---|---|---|
|[S2.1](../../stage2_results/s2_mvp01/s2.1/review.md)|PASS. Selector and dependency rejection, no-evaluation probes, linked removal, build identity and legacy routes.|No assertion of zero cost.|
|[S2.2](../../stage2_results/s2_mvp01/s2.2/review.md)|PASS. Serialized clock, checked accumulation, lifecycle and adverse-service vectors.|Epoch continuity, progression and service bounds on the board.|
|[S2.3](../../stage2_results/s2_mvp01/s2.3/review.md)|PASS. Explicit outer VM pairing, independent native sequence, eight lifetimes, reuse and loss.|Physical dispatches and outcomes.|
|[S2.4](../../stage2_results/s2_mvp01/s2.4/review.md)|PASS. Actual scheduler commitments, synthetic state partitions, wake subsets, censoring and intent tests.|Tick delivery, IRQ latency and mask durations.|
|[S2.5](../../stage2_results/s2_mvp01/s2.5/review.md)|PASS. Event accounting, checked physical traversal, moving overlap and unchanged fatal policy.|Target accounting with the ARM layout.|
|[S2.6](../../stage2_results/s2_mvp01/s2.6/review.md)|PASS. M2 production frames, value oracle, control builds, provenance, resource accounting and protocol preparation.|External software decision and separate physical approval.|

## 4. Production organization

The [firmware modules](../../firmware/Core/mrubyc/) share one static context. `profile_config.h` and `profile_hooks.h` gate producers. `profile_internal.h` defines storage. [Session API](../../firmware/Core/mrubyc/profile_session.h), coordinator and application handshake own the lifecycle. `profile_clock` owns modular arithmetic, `profile_stm32` the hardware port, `profile_tasks` the scheduler aggregates, `profile_memory` the ledger and `profile_report` the stream. `profile_experiment` compiles only for selected experimental roles. The IRQ overlay exists under [tests](../../tests/stage2/latency/) and in disposable inputs.

[Startup](../../firmware/Core/mrubyc/start_mrubyc.c) creates the five tasks. [Scheduler](../../firmware/Core/mrubyc_src/rrt0.c) and [allocator](../../firmware/Core/mrubyc_src/alloc.c) produce authoritative events. Main guards clock changes. SysTick remains the existing interrupt owner. The runtime has no dependency on Python or Studio.

## 5. Configuration and compiled OFF

Omitting `MRBC_PROFILE_MODE` retains legacy behavior, including the seven bits with their old meanings. The default legacy pair of IDE builds uses `1111110`. Explicit mode 0 selects OFF and mode 1 SUMMARY, with legacy producers disabled and no linker wrapper in either. The [configuration](../../firmware/Core/mrubyc/profile_config.h) rejects simultaneous producers. The isolated collector sets selectors and flags in the copy. P selects `MRBC_RUNTIME_DEBUG=0` and `NDEBUG`. C selects `MRBC_RUNTIME_DEBUG=1` with assertions enabled. Optimization and compiler debug information are separate. The underlying six runtime/assertion combinations remain tested.

The compiled SUMMARY mask bounds the immutable session selection. Window 1 and VM 2 are required. State 4 enables latency 8 and requests 16 independently. Heap 32 enables allocation events 64. Fifteen masks of 128 are legal, from 3 through 127 with dependencies. Plain OFF has mask zero. It has no handshake, optional output, heartbeat, event storage, sampling or tracing. The ordinary application still starts the tasks and runs the scheduler. The special paired OFF image adds an explicitly identified comparison harness. Historical `0000000` is a different configuration.

## 6. Timebase and validity

[Clock arithmetic](../../firmware/Core/mrubyc/profile_clock.c) and [port](../../firmware/Core/mrubyc/profile_stm32.c) lease an initially disabled 32-bit DWT CYCCNT without resetting it. Admission checks the HSI PLL and bus dividers, SystemCoreClock at nominal 84 MHz, trace and counter availability, debugger state and forward movement. Release disables the owned counter and restores trace enable if acquired. No normal TIM2 ownership.

PRIMASK save, mask, barriers and exact restore serialize updates on one privileged core, including nested maskable contexts. NMI, concurrent coordinators, DMA and external counter writers are excluded. Unsigned low-word differences feed a checked 64-bit accumulator. Reentry, known discontinuities, invalid clock, debugger indication, loss of ownership, detected excessive gaps and overflow invalidate affected timing. Notify before clock changes, resets, halts or unsupported power transitions. Use a new session after a broken epoch.

|Request|Admission and meaning|
|---|---|
|U|Unassured. The schema uses bounded policy with invalid timing on closure. Independent counts may survive.|
|B|A reviewed **whole window** must cover at most 4,294,967,295 true increments. Enforce the observed cumulative limit too.|
|E|Each true observation gap must be at most 84,000,000 increments. The existing SysTick observes at entry before runtime tick work during active E. Continuous service requires a separate proof or trusted guard.|

One full turn takes about 51.13 s nominally. A configured millisecond tick cannot rule out coalescing, long masking, hidden turns, a past reset, a stopped counter or unobserved sleep. The target accepts a requested policy. Host admission and human review must establish the conditions. Without that basis use U or decline the run. No independent absolute calibration is available.

## 7. Lifecycle and windows

One coordinator prepares a unique nonzero token and generation-checked handle, binds the workloads, seeds memory and inventories queues while disarmed. Up to three bounded inventory attempts recheck the tick before activation. The atomic first stamp opens `scheduler-v1`. The final stamp after the scheduler returns cuts active collection and releases the lease. Open intervals close at that cut. Memory reconciliation takes place off-lock with allocation quiescent. The frozen snapshot permits one emission attempt followed by release. Failed setup, stale handles, immediate token replay and generation exhaustion are explicit refusals. The ledger owns global uniqueness.

The window includes activity inside the stamps and interrupts. It excludes setup, post-cut reconciliation, output and transport. The paired DWT bracket is a separate, narrower interval around the same scheduler call in both experiments.

## 8. Task execution

The timer-enabled scheduler directly brackets the outer `mrbc_vm_run` call. Startup VM work stays outside. Dispatch counts include lookup misses. Adjacent known lifetime changes count only genuine changes. An unknown owner breaks adjacency. Matched results 0, 1 and 2 distinguish continuation, completion and exception. A cut, bad ordering or unknown result invalidates dependent values. No exclusive CPU time or scheduler cost is inferred from the residual.

Eight retained lifetime slots are distinct from the five simultaneous VM limit in this configuration. Existing tasks seed at the cut, creation adds a record and deletion retires lookup. Reuse gets a new ID. Overflow records loss without evicting a task. Unknown calls and partial adjacency carry their own coverage. Five bound workloads use arithmetic, control, method, yield and preempt creation order at priority 128.

## 9. Scheduler and responsiveness

[Task code](../../firmware/Core/mrubyc/profile_tasks.c) observes committed READY, RUNNING, WAITING, SUSPENDED and DORMANT changes. The residence partition is local to a known lifetime. Per-task intervals can overlap, and a VM call can cross a state edge. Queue reorder alone leaves residence open. Idle means the scheduler found no ready task. Interrupts and intervening work remain included.

Fully observed READY selections contribute latency. Seeded, abandoned and open episodes are censored. Timer and explicit sleep wakes form a subset. Join and mutex releases are separate. Delivered tick lateness requires a known signed half-range horizon and strict positive expiry. Unknown seeded horizons invalidate that metric. Yield, preemption and slice requests are distinct from dispatch and owner change. Only the first eligible request in a paired call contributes request-to-return response. Hooks use bounded lifetime lookups and avoid heap traversal, formatting and I/O.

## 10. Allocator accounting

Open and close traverse physical blocks with extent, progression, alignment, previous-state and terminal checks. Only boundary walks inspect the pool. A saved extent detects inconsistent geometry. The event ledger begins at pre-existing usable live bytes and checks its final balance against the close walk. A moving resize includes the transient overlap before release. In-place updates, permanent tail growth, zero/null delegation, raw attempts and underlying events retain distinct meanings. Traffic counts successful raw sizes. Failure accounting precedes the existing fatal non-return. A fatal report is never promised.

Pool replacement, malformed geometry, saturation and imbalance invalidate dependent results. The implementation makes no claim about live requested bytes, owner, original calloc operands, free-list correctness or total SRAM. The on-target pool is 30,720 bytes, including 344 bytes of control and a 30,376-byte arena with four-byte used headers. The native fixture has a 30,048-byte arena.

## 11. All 40 MVP dispositions

The [complete register](metrics.md) is part of this decision. Each row gives the source operation, validity limits and a checked example. There are **38 direct firmware definitions and two host derivations**. Pressure uses occupied extent over arena. Fragmentation uses free payload less the largest payload, divided by free payload. Both use floored parts per million. A full pool has unavailable fragmentation. Nine later definitions remain outside the MVP.

The [independent expected sequence](../../tests/stage2/check_values.py) exercises 53 injected increments across a low-word boundary, two lifetimes and real host memory operations. [68/68 outcomes](../../stage2_results/s2_mvp01/s2.6/verify-values.log) matched including absent maxima, 64 wire rows and four endpoint derivations. Examples include 831 requested bytes and 768 peak usable bytes. Other tests cover invalid timing, overflow, censored populations, capacity, accounting errors and failure paths. Coverage of a row name alone was insufficient.

## 12. Production M2 reporting

[Application](../../firmware/Core/mrubyc/profile_application.c) emits `BUILD p<64 lowercase hex>` plus LF before timing. The 38-byte request contains a 32-character lowercase hex token, four hex mask digits, one service letter and LF. The firmware rejects missing data, invalid tokens and illegal selections. Admission, setup and output sit outside the application measurement.

The [writer](../../firmware/Core/mrubyc/profile_report.c) uses `mrubyc-profiler/session/2.0` via the [M2 contract](../stage1/reporting.md) and catalogue SHA-256 `2050f564387d7e69ac4e1bdffa496e38b21291ce93eee4c2fa8fd8ba9be13c6b`. Headers carry the token, catalogue, policy, timing, pool, outcome and lifetime metadata. An external plan supplies the verified build association. A single 161-byte buffer holds up to 160 bytes including LF and a spare terminator. Manual integer formatting bounds every append. No heap allocation, transport or formatting in an event hook. A write failure stops the attempt. A receiver needs the complete END with matching token, body row and byte counts and CRC-32. An earlier prefix cannot qualify. Integrity checks offer no authentication.

|Limit|Contract|Largest retained native observation|
|---|---:|---:|
|Task lifetimes|8|8|
|Logical records including derivations|224|188|
|Line including LF|160 bytes, row limit 132|101 bytes|
|Frame|31,488 conservative, 36,000 hard|9,166 bytes|
|Compact logical JSON|65,536 bytes|20,041 bytes|

The envelope is 224 × 132 + 12 × 160. The eight-task normal example is 8,905 bytes. The largest was an invalid-gap case. A native five-workload M2 body including trailer took 6,117 bytes plus the separate 72-byte banner. At 115200 8N1, 9,166 bytes would occupy about 0.796 s of ideal line time. Firmware formatting, polling, USB delivery and actual transmission duration remain unmeasured.

## 13. Host association, comparison and history

[Offline ledger](../../profile_capture.py) binds a verified build/1 bundle to one immutable reservation, reviewed evidence, a fresh random token and one raw attempt. It checks recipe, artifact, mask, service, experiment, complete framing and expected metadata. It neither operates hardware nor authenticates the operator. A banner alone cannot identify a particular final ELF. The saved [ordinary plans](../../stage2_results/s2_mvp01/s2.6/boundary/plans.json) and [observer plans](../../stage2_results/s2_mvp01/s2.6/boundary/irq-plans.json) have no issued session. The ten templates share the workload and distinguish four procedures.

The [Studio bridge](../../prototypes/stage1/studio_bridge.py) reads archived B0, R0-C, R0-P and original Studio dialects with their own labels. [Production frame checks](../../tests/stage2/check_reports.py) exercise direct, qualified and incompatible comparisons. Legacy versus M2 and invalid timing are rejected for these cycle comparisons. Raw bytes are retained. Native captures identify their actual host emitter with synthetic origin. Reassigning them to STM32 is rejected. No Studio product rewrite or historical session migration occurred.

## 14. Host regression results

These are grouped executions. Rows overlap across integration, focused reruns and cross-reads. No grand test count is implied. The selected commands exited zero. [Contract log](../../stage2_results/s2_mvp01/s2.6/contracts.log), [regression audit](../../stage2_results/s2_mvp01/s2.6/check-regressions.log), [integrated host log](../../stage2_results/s2_mvp01/s2.6/host-final.log) and [follow-up](../../stage2_results/s2_mvp01/s2.6/lease/verified.log) retain details.

|Scope|Observed result|
|---|---|
|Five original suites|50/50 original and 50/50 independent runtime/assertion executions. Each family contains 8 OOM, 4 validation, 24 invariants, 4 initialization and 10 reliability cases including intended failures.|
|Other Stage 0 coverage|128/128 pool boundary checks, 38/38 runtime probes (12 executable and 26 intended compile refusals), 2/2 sequential validator configurations, 17/17 provenance and routing unit methods. Build isolation and the two-configuration matrix dry run with `--save-elf` passed.|
|Stage 1|63/63 Python methods, seven C reference groups in each of two assertion settings. Historical report parsing and comparison included.|
|Production configuration|4/4 methods including exhaustive seven-capability-mask admission and OFF argument suppression.|
|Production timebase|Seven vector groups and three lifecycle groups per assertion policy plus one port-register group. Each long sequence observed 10,000 deltas across 97 crossings. Both lifecycle runs balanced 14 leases each.|
|Execution and scheduler|Three task groups, two native workloads, two synthetic state groups and three actual scheduler groups passed. Each native policy had one startup observation outside, 20 paired calls, 15 changes, five completions, ten yields and five preemption requests. No hardware tick. Stage 0's 37 physical dispatches are from another program and environment.|
|Memory|Five groups across four runtime/assertion settings. Exact-fit 3,416-byte fixture, one extra byte, fatal moving growth, permanent allocation, event-to-walk reconciliation and deliberate invalid cases covered.|
|Reporter|31 accepted and two deliberately interrupted attempts per P/C emitter. All 15 effective selections per policy. Every proper prefix of the 473-byte minimal case and one bit flip per byte rejected. Tests include measured zero, partial 7/8 adjacency, disabled, absent, invalid, overflow, replay, oversize, bad units, CRC and terminal outcome.|
|Experiments and admission|Both paired register paths, artificial wrap, diagnostic refusal cleanup and host-only IRQ double passed. Ten ledger and four IRQ validator methods passed. The stack guard refused native stack painting.|
|Provenance mutations|27/27 for Release SUMMARY and 27/27 for Debug C SUMMARY including expected refusals. Temporary copies only.|

No ASan or UBSan finding in the successful runs. Native runtime alignment exclusion remains L-01. Native header warnings are retained. A ptrace/LeakSanitizer incompatibility required running untraced without relaxing sanitizers.

## 15. Isolated STM32 build results

The [selected matrix](../../stage2_results/s2_mvp01/s2.6/boundary/target.json) and [two observer checks](../../stage2_results/s2_mvp01/s2.6/boundary/reconstruct.log) passed. These 17 captures include the two repeats. No warning or error was reported in the selected application builds. Earlier attempts are retained separately. Each main build compiled 60 C units and startup assembly using CubeIDE 2.2.0's GNU Tools for STM32 GCC 14.3.1 and ld 2.44.0.20250616, Cortex-M4 Thumb, fpv4-sp-d16 hard float. Release C flags include `-Os`, Debug `-O0 -g3`. The same reviewed five benchmark byte arrays and mrblib are identified across the comparisons.

|Selected build|Captures|Flash bytes|Static RAM bytes|
|---|---:|---:|---:|
|Release P OFF|2|74,040|35,688|
|Release P SUMMARY 127|2|83,680|37,296|
|Release P SUMMARY 3|1|81,320|37,296|
|Release C OFF / SUMMARY|1 each|81,732 / 91,332|35,920 / 37,528|
|Debug C OFF / SUMMARY|1 each|129,148 / 144,220|36,960 / 38,568|
|Legacy Release / Debug|1 each|89,700 / 140,700|39,820 / 40,852|
|Legacy validation `0000101`|1|84,852|35,960|
|Pair OFF / SUMMARY|1 each|75,168 / 83,896|35,696 / 37,304|
|Qualification|1|85,832|44,616|
|IRQ OFF / SUMMARY|1 each|76,712 / 85,440|42,968 / 44,568|

## 16. Generated-code verification

The [target audit](../../tests/stage2/audit_target.py) checked actual compiler and linker commands, generated make fragments, preprocessed sites, object symbols, disassembly, load bytes, section layout, routes and MAP symbols. [OFF inspection](../../stage2_results/s2_mvp01/s2.6/boundary/target/off/inspection/) found no optional argument work, DWT measurement, buffers, benchmark reporting, trace, timing wrapper or collector path. SysTick still calls `mrbc_tick` and `HAL_IncTick`. Generic UART support can survive through the ordinary system-call path.

[SUMMARY](../../stage2_results/s2_mvp01/s2.6/boundary/target/summary/inspection/) orders prepare, begin, run, finish and emit. Its scheduler has explicit entry, direct VM and leave. Both paired controls place DWT loads around the direct `mrbc_run` call. IRQ observers use a separate indirect site and a verified TIM2 vector. Both legacy builds route through `__wrap_mrbc_vm_run`. Validation enters the isolated validator and skips benchmark execution. Fourteen selected object identities per Release P mode and 14 Debug C OFF identities reproduced in the [stack analysis](../../stage2_results/s2_mvp01/s2.6/boundary/resources.log). Debug clone comparison remapped only the compilation directory.

## 17. Full resource accounting

[MAP and ELF recomputation](../../stage2_results/s2_mvp01/final/account2.log) reconciles the plain Release P pair. The 9,640-byte Flash change contains 8,616 text and 1,024 pooled read-only bytes. The text contributions are 7,452 from the seven new active modules, 474 scheduler, 424 allocator, 174 HAL UART, 72 startup, 8 main, 4 tick and 8 alignment. Both binary load spans also include two holes totaling 16 bytes. RAM uses data plus BSS including the linker's 512-byte heap and 1,024-byte minimum stack reserve. No new allocator pool, dynamic profiler storage or duplicate legacy ledger.

|Release P SUMMARY addition|Bytes|
|---|---:|
|8 × 144-byte task records|1,152|
|Pool snapshots and accounting|104|
|VM aggregates|64|
|Timebase|24|
|Other data fields and layout in 1,368-byte payload|24|
|Session owner, handle, token, bindings and phase|64|
|Output line|161|
|Port lease flags|2|
|Saved pool extent|4|
|Net external padding, 7 + 2|9|
|**Linked increase**|**1,608**|

The 1,432-byte context already includes 74 internal padding bytes. Named static storage totals 1,599. Even the minimal mask reserves the complete context. Pair-only storage adds 7 named bytes and one padding byte to OFF, five named and three padding to SUMMARY. Qualification adds 144 bytes of trial state, eight more named bytes and 7,168 additional reserved stack bytes to SUMMARY. The two IRQ variants add 100 bytes of observer state to their respective paired controls, adjust padding and reserve 8,192 total stack bytes each.

The [stack chains](../../stage2_results/s2_mvp01/s2.6/boundary/resources/resources.json) use compiler frame information and selected assembly. Selected totals are 96 bytes for open, 104 entry, 136 return, 104 heartbeat, 200 wake, 400 UART and 440 decimal output. They include shared frames on different paths and omit unbounded assumptions about nesting, exception frames and runtime call depth. Adding 440 to 1,608 gives 2,048 arithmetically. That calculation cannot establish incremental stack use or a safe high-water bound. The **2,048-byte objective remains unverified**. Preserve alignment and widths while measuring full paths before reducing capacity or buffers.

## 18. Local reproducibility and provenance

[Build collector](../../firmware_provenance.py) keeps the pre-link recipe distinct from the artifact. The tag is `p` plus the canonical digest of version 1, build configuration, original file inventory and profile recipe. The SUMMARY tag is `p1891d6f34d0a6a80ff464e25ee36427e8a2efeb89d35c0925cc6fa689bcb9d08`. Its [specific manifest](../../stage2_results/s2_mvp01/s2.6/boundary/target/summary/manifest.json) hashes to `df8aa41b3ad1bd511aea95c6d684741916d2cf4d98cdc3d7b162eaa575700d04`. The full ELF digest is assigned after linking. Capture admission joins that result and the reviewed programming record to a unique request. Neither timestamped sidecars nor an image's own digest feed back into its code.

|Principal local pair|ELF SHA-256|Load SHA-256|
|---|---|---|
|[OFF](../../stage2_results/s2_mvp01/s2.6/boundary/target/off/)|`696f8e9c6bea631f841ca69e9c9116136934aea1d4b83510f2628224098ee4b8`|`2cd5af367797fb0aa22b12af39ef9854fe5222b13e956f60ebe49847ff28ef70`|
|[SUMMARY](../../stage2_results/s2_mvp01/s2.6/boundary/target/summary/)|`8a5f009000ab8fdcab6393d836dfc482da0c3aed5ae11ad7cc832ff038bc248f`|`9ff754a2be6d71515312c3aa56c54846a69e8932fb8e758764354960b4d4fe06`|

[Independent isolated repetitions](../../stage2_results/s2_mvp01/s2.6/boundary/audit.log) matched 61/61 object digests for each pair, byte-exact ELFs, MAPs and load images, disassembly, symbols, section layouts, tools, dependencies, input inventories, generated make fragments and effective definitions. Compile commands are compared as sorted rows because parallel issue order may change. Only the temporary project root is mapped in linker commands. The additional cross-mode comparison allows just the intended mode, mask and tag flags. No cross-machine, hermetic or authenticity claim follows.

## 19. XML qualification and fresh inputs

The [workspace record](../../stage2_results/s2_mvp01/final/resume/README.md) retains actual bytes and failed verdicts. The ignored `firmware/.settings/language.settings.xml` differed on resumption from the Stage 2 entry snapshot. Its digest moved from `aee4b70a…` to `38bf58ed…`, with two discovery environment fingerprints changed. Cause unknown. We did not edit or restore it. The six failed historical exact checks and 17 earlier Stage 2 live mismatches stand. Their offline and dependency checks are separate.

This input participates in build identity. Fresh isolated copies against the observed tree were necessary. The [effect comparison](../../stage2_results/s2_mvp01/s2.6/boundary/effects.log) found seven identical loads and ten differing only within the embedded 65-byte tag. Current 15 main bundles pass offline, installed and exact original-input verification. The two observers pass against reconstructed copies after checking their ordinary base. The 200-file ordinary inventory is `e7adda3f71d46baa9a449f6d2575f5244a83f69e187ed437d50e49b6448cbd8c`. Each capture separately records effective inputs and importer differences. No general claim about future IDE behavior.

## 20. Internal technical review

The six reviews in section 3 distinguish implementation, tests and open conditions. The final [cross-check](../../stage2_results/s2_mvp01/final/results.log) read the catalogue, saved request bytes, raw frames, CRCs, compact JSON, expected oracle values, actual hashes, section tables, scenario identities and proposed image list. A separate section and symbol walk reconciled the compiler resource output. No physical data were synthesized or attributed to ARM. These are internal checks, subject to owner review.

## 21. Defects and corrective actions

- OFF initially retained four allocator intermediates, including a volatile read. Gated the computations, then checked preprocessed units and linked instructions in both IDE configurations.
- Per-observation gap checks needed a whole-window check for B. The production path enforces both, including at close. Reentry invalidates the epoch. Idle unmask and suspended wait transitions received focused coverage.
- Fixed a missing declaration include and a request-length mistake caused by array decay in the shared handshake. Verified the complete transaction for ordinary and paired images. Fixed a qualification-only lease left enabled on a failed first write. The [before](../../stage2_results/s2_mvp01/s2.6/lease/refusal.log) and [after](../../stage2_results/s2_mvp01/s2.6/lease/verified.log) show release with no success suffix.
- Corrected the test expectation for four occupied/free edges. Tightened inspection around load addresses, retained HAL code, DWARF paths and MAP whitespace. Separated observer scenarios in the ledger. Failed attempts and earlier artifacts remain available. The XML refresh changed selected identities without modifying workspace metadata.

## 22. Remaining limits

Conditional B/E service, interrupt and debugger behavior, actual stack usage, measured perturbation, capacity and sink behavior on STM32 and UART cost await qualification. Any halting or sleeping interval is outside the proposed continuous run contract. The MVP provides interrupt-inclusive data. Physical sleep residency, interrupt-exclusive accounting, inferred residual scheduler work, absolute elapsed calibration and other boards are unqualified. Limits include eight retained lifetimes, no timer-emulation admission, a quiescent allocator at the two cuts, possible absent output after a fatal path and no general reentrant validator guarantee. E-01 and L-01 remain. Legacy runtime diagnostics and compiler-library assertions retain their historical scope. No new numerical slowdown requirement or universal read-cost correction was adopted.

## 23. Changed-file inventory

[Inventory](../../stage2_results/s2_mvp01/final/inventory.tsv) and [implementation](../../stage2_results/s2_mvp01/final/implementation.patch) and [documentation](../../stage2_results/s2_mvp01/final/documentation.patch) deltas compare against the dirty package entry. There are 22 production files, two host tools, 41 test and inspection files and ten documentation or instruction files. The ignored XML is a separate observed change and is excluded from the authored patches. Its bytes and the complete observed delta remain in the evidence. The package seal lists the evidence files separately.

## 24. Integrity and privacy

[Preservation log](../../stage2_results/s2_mvp01/final/preservation.log) covers the 1,306 Stage 0 entries through S0.6, 31 S0.7 entries and 18 overlapping nested manifests. Stage 1 has 199 entries and 49 archived workspace files. The original B0 and six R0-C/R0-P ELF copies are pinned. Nine earlier bundles were checked offline and against installed dependencies. The 22 private recovery binaries remain restricted, untracked and outside this package. Continue to treat source, build logs and local environment details as internal. Export only reviewed allowlisted derivatives.

[Package verification](../../stage2_results/s2_mvp01/README.md) checks the manifest against actual members. The final seal digest and count are reported separately to avoid self-reference. Checksums establish identity. The implementation checks and qualification limits determine the claims.

## 25. Repository preservation

Branch `main` at `0a85969b5ed20de070ee62aeced34455683a40ac` already led its upstream by one commit. The entry included 12 modified tracked files. The submission has 18 modified tracked files plus unstaged new and earlier local material. Read [entry status](../../stage2_results/s2_mvp01/before/status) and [submission status](../../stage2_results/s2_mvp01/final/status). The index remains unchanged. Existing `start_mrubyc.c` and `alloc.c` edits were the base for the new hooks. The working CubeIDE configuration, matrix helper including `--save-elf`, runtime defaults, workloads and sealed historical evidence are preserved. No commit, push, Git cleanup, hardware operation or next-stage work occurred.

## 26. Proposed physical qualification

Use the [separately gated plan](physical.md). Seven identified artifacts include one static-only OFF control. Up to 29 starts cover plain SUMMARY, qualification, matched IRQ observers and ten balanced direct-call pairs, with E conditional on service evidence. Tests include natural wrap, masking, controlled delayed IRQ, selected hooks, workload and memory invariants, stack guards, capacity loss, sink refusal and report duration. Auxiliary telemetry has its own scope. A common DWT bracket around the scheduler is the comparison boundary. Compare paired runs only and retain every attempt.

Require unique target identification, stable access, a fresh two-read full-range backup, plausible content and a reviewed recovery procedure before any write. Verify each image, recover on interruption and compare the entire restored flash byte for byte. Existing private backups confer no authority. No use of B0, R0-P or R0-C as a matched instrumentation control.

## 27. Software acceptance recommendation

Recommend acceptance of S2.1–S2.6 for the specified implementation, host behavior, cross-builds and static measurements. No known material software blocker remains in that scope. The proposed pilot and timing service guarantees remain open. Physical evidence can still require corrections with new identities and review.

## 28. Decisions requested

1. Formally accept or return the **Stage 2 software submission** with its stated limits.
2. Separately authorize the bounded **physical pilot** in section 26, including only the identified target, recovery preflight, conditional temporary programming, verification, measurements and restoration. Defer hardware until that decision.

Record any owner decision by addendum. Stop here. Stage 3 requires separate authorization.

