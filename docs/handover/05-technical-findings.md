# Stage 2 implementation findings

The [production MVP](../stage2/README.md) has explicit OFF and SUMMARY selectors. Unselected builds keep the seven legacy switches. SUMMARY uses a single lease, serialized timestamps, a bounded lifetime table, direct scheduler hooks, reconciled allocator observations and a frozen M2 stream. The [40-ID register](../stage2/metrics.md) defines coverage. An independent admission argument is required to claim valid timing. U retains counts and invalidates cycle results. The two principal local repeats match. Release P SUMMARY adds 9,640 Flash bytes and 1,608 linked RAM bytes to OFF. Static frame chains do not measure high-water or interrupt response.

The [resumed XML comparison](../../stage2_results/s2_mvp01/final/resume/README.md) identifies an intervening workspace change. It changed the embedded recipe bytes in ten affected captures. Seven untagged loads were identical. Archive checks and earlier exact-source failures retain their original meaning. The [physical pilot](../stage2/physical.md) uses only the selected boundary identities. The following findings are historical.

---

# Stage 1 integrated findings

Use [the design index](../stage1/README.md). The DWT extension needs proven service. The current wrapper brackets an inclusive VM invocation. Scheduler occupancy, readiness, requests and IRQ coverage need distinct observations. The [source and verification map](../../stage1_results/s1_contract01/s1.5/mvp.tsv) corrects the initial no-timer return anchor. On STM32 the pertinent rrt0.c lines are 389–390 and 407–415.

The isolated [reporting adapter](../stage1/reporting.md) preserves legacy occurrence labels, bounds M2 and gates comparisons. The [cost study](../stage1/costs.md) separates native thread CPU time, target object sizes and nominal UART time. The 1960 B layout hypothesis includes eight 184 B slots. Actual stack high water and hook costs remain open.

## Stage 0 qualification
Use the [measurement freeze](../../stage0_results/s07_close01/c/foundation.md) and [registry](../../stage0_results/s07_close01/c/registry.json). Earlier findings below retain their original checkpoint scope.

# Technical findings to verify against source
- OOM: allocator callers assume fatal abort never returns; moving realloc formerly reached memcpy with NULL. S0.1 HAL abort calls Error_Handler then disables IRQ and loops as fallback. Host controlled longjmp tests are not physical fatal proof.
- Historical 32dc1b1 corrected permanent allocation accounting from full terminal block to delta. Replay 64/96/128 allocations yielded old counter 512 vs walk 288; injected historical defect caused 21 current checks to fail, not exact historical 24. Original transcript missing.
- Validator previously accepted unchanged nonzero accounting errors and was not invoked by startup. S0.2d rejects unhealthy baseline, returns unsigned failure count, resets static count each call, validation-only startup before sync and benchmark. BEGIN/COMPLETE markers; fatal interruption cannot return. Verify actual code.
- Runtime init includes globals, classes/mrblib, symbols, VM and five tasks. Host 64-bit layout differs from target. Alignment sanitizer disabled.
- DWT CYCCNT 32-bit wraps about 51.13s at 84MHz. Current timing includes interrupts and instrumentation, excludes init/report. Clock conversion at report; no independent calibration yet. Opcode fetch counts differ from timing samples; OP_EXT may skip sample (disabled in current config). 32-bit accumulators can overflow. Task wrapper measures VM calls, not exclusive app time; residual not scheduler time. Tick 1ms, timeslice 10, idle busy loop. Verify actual hardware capabilities using authoritative ST/Arm docs, not assumptions.
- Memory report sync after task creation can mask incremental discrepancy; physical used/free differ from usable payload. Fragmentation transitions are not a fragmentation ratio. MRBC_ALLOC_VMID not enabled in inspected config.
- Historical Release -Os did not imply NDEBUG; debug allocator strings present in archived Release/B0. S0.3a and S0.3c verified current macros and layouts. Host release tests use -DNDEBUG.
- Studio parser historical labels differ from current firmware (Tracked VM share, preemption requests, transitions, average measured opcode cycles); B0 splitter/parser compatibility issues; verify with fixtures. Comparison warnings are not gates. Studio tests not established in prior review.
- Matrix seven bits: opcode count/cycles/task/scheduler/allocation events/memory report/validation. Scheduler requires task; validation requires events. Default historically 1111110. 72 legal builds passed historically, compile only. Preserve local --save-elf change.
- Provenance: archived B0 GCC comment STM32 14.3.1; Fedora shell GCC 15.2.0 distinct. Exact linker, mrbc and upstream runtime revisions unresolved. Historical mrbc path /home/zuflucht/mruby/mruby-compiler/bin/mrbc. Verify actual compiler/linker commands, hashes and revisions.

## S0.3b runtime debug selection
MRBC_RUNTIME_DEBUG must expand to the single token 0 or 1 when supplied. Omission keeps legacy selection by NDEBUG or an external MRBC_DEBUG presence flag (even a value of 0). Explicit 0 conflicts with any pre-existing MRBC_DEBUG. Explicit 1 enables the presence flag regardless of NDEBUG. Standard assertions still follow NDEBUG. CubeIDE defaults remain debug-on in both configurations as confirmed by S0.3c T1 and T2. Runtime layouts and generated Object method tables depend on the effective setting. Use consistent flags across all translation units and clean rebuilds after changes. Host checks run with python3 tests/stage0/run_host_runtime_debug.py. See [S0.3b results](../../stage0_results/s03b_w5wPtO/README.md).

## S0.3c verification
The S0.3b pasted token check rejected foo || !bar but admitted foo && bar. The added stringified length guard runs at C compilation, so use at least -fsyntax-only for negative probes. Some malformed tokens also trigger preprocessing errors. Both host GCC and bundled STM32 GCC rejected all nine malformed probe values after correction. S0.3c T1/T2/T4/T7 use debug layouts and Object debug methods, T3/T5/T6 omit them. Assertions active T1–T4 only. All match S0.3a layouts. See [commands and evidence](../../stage0_results/s03c_ETlUtY/README.md). Clean rebuild all translation units after policy changes.

## S0.3d configuration reference
Use the [runtime configuration contract](../runtime-debug-configuration.md) for build flags, the six selection cases, invalid-input diagnostics, layouts, measurement constraints and reproducible isolated builds. The S0.3c full allocator replays matched 7/7. T1's preliminary reduced replay omitted two options recorded in debug metadata. This establishes allocator object reproducibility for those inputs only. See [S0.4 scope](08-next-task.md) for unresolved provenance.

## S0.4 provenance
See [authoritative provenance record](../build-provenance.md). Live CubeIDE Release used bundled GCC 14.3.1 → collect2 → GNU ld 2.44.0.20250616. The 53 object files and current ELF agreed across the observed and guarded builds. Newlib-nano and libgcc supplied archive members. The fixed Release hook reaches the working workload directory even in an isolated copy. Use the new collector, which disables only that hook in the copy. The original probe reported no work there.

Local mrbc 4.0.0, associated checkout 831da26b9021de0369d17b71b5667e2941a1a32d, regenerated all five C arrays and mrblib exactly. All 15 generated headers matched. Local runtime digest 1f84e8e6deaafeacb4000af549ba477949e44f28d58b0fa918ece26a33b71b81. Upstream runtime commit and historical generator identity remain unknown. The archived B0 log contains driver invocations and B0 ELF payloads match all six arrays. Do not backdate current tool hashes.

## S0.R findings
[Corrections](../stage0-corrective-maintenance.md) supersede earlier defect dispositions. The size bounds are layout dependent. Task-on and task-off call sites agree in both modes. Digest verification does not establish historical compiler identity.

## S0.5
[Reference results](../reference-baselines.md) distinguish historical observations, compatibility and production-oriented policies. NDEBUG does not remove prebuilt library assertions. All-zero feature bits retain DWT, scheduling and reporting. Local ELF reproducibility established for each current reference.
S0.6: observed CYCCNT stopped during debug halt with TIM2 running. Nominal conversions only. See docs/measurement-specification.md and stage0_results/s06_exec_4c5hZa/docs/capability.md.
