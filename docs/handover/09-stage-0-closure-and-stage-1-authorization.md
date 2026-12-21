# Stage 0 closure and Stage 1 authorization

**External technical review decision · 18 December 2026**

The project owner formally accepts **S0.7a through S0.7e** and **officially closes Stage 0** within the documented qualification boundaries. The owner separately authorizes Stage 1. **Stage 1 implementation has not started.** The immediate next task is **S1.1 — Timebase, measurement windows and execution semantics**.

This decision supersedes pending-review and proposed-authorization language in earlier checkpoints. The [full historical closure record](../../stage0_results/s07_close01/README.md), [acceptance matrix](../../stage0_results/s07_close01/a/matrix.md), internal reviews and sealed evidence remain unchanged. The [accepted architecture](02-accepted-architecture.md) and [eight-stage roadmap](03-development-roadmap.md) remain in force.

## External acceptance

| Increment | Accepted outcome |
|---|---|
| S0.7a | Consolidated requirements, evidence and acceptance decisions |
| S0.7b | Defect dispositions and qualification audit |
| S0.7c | Reference identities and measurement terminology freeze |
| S0.7d | Stage 1 entry readiness and private evidence protection |
| S0.7e | Final verification and Stage 0 closure |

**S0.6 physical qualification is externally accepted within its documented scope.** The [S0.6 decision](../../stage0_results/S06_external_acceptance.md) covers the tested NUCLEO-F401RE, eight applicable diagnostic images, twenty scheduled reference observations and verified restoration of original user flash. No additional hardware campaign is required for closure.

## Reference policy

The [frozen registry](../../stage0_results/s07_close01/c/registry.json) identifies the exact images, inputs, tools and workloads.

| Reference | Approved use | Recorded cycles per observation |
|---|---|---:|
| R0-P | **Primary experimental reference** for Stage 1 and subsequent development. Runtime diagnostics and project assertions disabled. Precompiled libraries retain assertion references. | 10,855,963 |
| R0-C | Compatibility reference with runtime diagnostics and project assertions enabled. | 15,253,849 |
| B0 | Immutable historical archive. Preserve original artifacts and observations. Exclude from controlled current overhead comparisons. | 15,211,998 |

Each current reference produced ten valid reports with zero observed sample dispersion. This does not establish zero uncertainty. R0-P used 4,397,886 fewer cycles (28.83%, a 1.405× cycle ratio). Both policies changed together, so neither effect is isolated. The ten B0 reports are historical records without independent observation here. All-zero feature bits retain overall timing and reporting. Neither current image implements architectural OFF. Keep frozen binaries unchanged and assign new identities to future matched controls.

## Accepted boundaries carried forward

The [defect audit](../../stage0_results/s07_close01/b/audit.md) and [measurement foundation](../../stage0_results/s07_close01/c/foundation.md) remain authoritative.

- **Timing.** The 32-bit DWT counter tracked TIM2 in the tested active windows, including controlled and natural rollover. Bound modular deltas to less than one full period (about 51.13 seconds at nominal 84 MHz) without resets or clock discontinuities. Both counters share the oscillator. Independent absolute calibration was not executed. Converted times are nominal. Diagnostic adjacent reads of one cycle and empty windows of 18 cycles provide no universal subtraction.
- **Execution scope.** The scheduler window includes interrupts, VM work, waiting and instrumentation. Residual time cannot identify scheduler cost. CYCCNT stopped during the observed debugger halt while unfrozen TIM2 advanced. Sixteen guarded WFI windows showed wake and counter progression across the windows. Actual sleep residency, continuous counting during residency and energy use are unverified. Logical idle alone establishes none of these.
- **Correctness.** D-01 covers tested initialization boundaries and physical zero-length rejection. V-01 covers 42 physical checks. V-02 covers the two observed fatal paths and observation windows only. Moving-reallocation payload contents were not inspected physically. W-02 covers tested static routes and 37 matched scheduler-window calls with five completions. The separate outside-window entry and diagnostic cost are excluded. Sealed reference reports alone do not prove per-task completion.
- **Host and builds.** W-01 and D-02 remain corrected within verified configurations. Use fresh isolated copies and reviewed inputs. Avoid stale generated build hooks. Apply consistent runtime settings across translation units and clean rebuilds. The configuration guard requires compilation. L-02 covers sequential host calls only. Concurrent and reentrant behavior remains outside scope. L-01 retains native ABI differences and the alignment sanitizer exclusion.
- **Evidence.** E-01 remains unavailable. The historical 24-failure transcript cannot be reconstructed from the replay. Exact historical source and generation tool identities remain incomplete. Local binary reproducibility provides no cross-machine, hermetic or authentication guarantee. Keep [private recovery and device evidence](../../stage0_results/s07_close01/d/privacy.md) local. Restoration established internal flash identity and observed startup only.
- **Hardware.** Exact electrical probe independence, temperature effects, other hardware variants and complete revision-specific PCB documentation remain unverified. Deep sleep, DMA, ITM, SWO and ETM remain unqualified.

## Separately approved Stage 1 work package

Follow the [Stage 1 entry brief](../../stage0_results/s07_close01/d/entry.md) and AGENTS.md. The five approved increments are:

1. **S1.1 — Timebase, measurement windows and execution semantics.** Define bounded and extended timing, rollover, clock changes, halt, sleep, interrupt attribution and window boundaries.
2. **S1.2 — Runtime policy and profiling modes.** Specify independent diagnostics and assertions plus OFF, SUMMARY, DIAGNOSTIC, HOTSPOT and TRACE contracts.
3. **S1.3 — Task execution, scheduler state, responsiveness and allocator metrics.** Separate dispatch, state transitions, wake latency and memory accounting scopes.
4. **S1.4 — Versioned measurement schema, provenance and Studio compatibility.** Specify availability, validity, integrity, loss and legacy semantics.
5. **S1.5 — Instrumentation cost methodology, reference comparisons and architectural acceptance.** Specify matched controls and evidence-based evaluation without inventing performance targets.

The authorization covers Stage 1 only. It does not authorize Stage 2, additional hardware operations, commits or pushes. This record documents the decision only.
