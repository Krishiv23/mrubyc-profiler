# Stage 2 software review register

- S2.6 corrected the shared request length and the qualification-only DWT lease left active after a failed write. [Evidence](../../stage2_results/s2_mvp01/s2.6/review.md) includes failed and passing traces. Capacity, interrupted output, bad coverage, saturation and discontinuity have explicit dispositions. No known material software failure remains within the reviewed path.
- Keep the [workspace difference](../../stage2_results/s2_mvp01/final/resume/README.md) open as a provenance limitation. Earlier checks remain failed. Fresh isolated snapshots verify. Do not restore the ignored file or transfer a verdict between builds.
- Qualification remains outstanding for all Stage 2 images, especially service gaps, IRQ response, stack and pool margins, transport and control perturbation. No unconditional extended time, exclusive CPU attribution, actual sleep residency or absolute timing claim. Historical E-01 and L-01 persist. L-02 concerns sequential validation only. Accepted Stage 0 corrections and physical observations retain their original scope.
- The [metric register](../stage2/metrics.md) distinguishes pre-fatal count observation from delivery. No durable fatal report, live requested size or allocation ownership. Hardware authorization remains separate. Earlier entries below describe their own checkpoints.

---

# Stage 1 qualification register

- S1.1. Extended service bound, clock ownership and masking costs need target validation in a later authorized stage. Hidden wraps require prevention. Keep all Stage 0 limitations below.

- S1.2. OFF removal, stack and heap high water and deployable RAM budgets remain unverified. Policy tests do not measure overhead.

- S1.3. Selected IRQ bodies cannot establish exclusive CPU time. Per-owner or live requested bytes need metadata. Maximum-fit and actual hooks await integration.

- S1.4. Existing Studio misses unwrapped reference summaries and changed labels. Preserve raw reports. M2 is a host contract with future target and Studio integration pending.

- S1.4 integration. The isolated adapter preserves changed labels and rejects cross-origin comparisons. Studio v1 itself remains unchanged.

- S1.5. The initial outcome anchor pointed to the emulation branch and the task-array subtotal was wrong. [Corrected checks](../../stage1_results/s1_contract01/s1.5/closure-audit.log) confirm 40 mapped MVP IDs and 1472 B for the array. The 1960 B BSS total stands. Five existing unused-local warnings remain in the legacy disabled-task object experiment.
- S1.5. The [workspace difference](../../stage1_results/s1_contract01/resume/xml-disposition.md) is a retained provenance qualification. Six exact comparisons failed, each solely on the IDE language discovery fingerprint. No material effect on these direct probes was found. Future IDE imports need new inventories.
- S1.5. Native workload differences are inconclusive. Production stack, masked latency, hook and whole-workload cost, effective UART throughput and OFF removal await separate implementation and physical gates. No material Stage 1 design blocker remains.

# Stage 0 defect and qualification register

|Item|Disposition|Evidence and boundary|
|---|---|---|
|D-01|Closed within tested scope|alloc.c checks alignment, representable extent and geometry before publication. S0.Ra 708 host and 364 ARM minima, 128 checks. S0.6d invalid pointer state and inspected metadata remained zero on zero declared length. No exhaustive target proof.|
|W-01|Corrected and verified|Legacy MRBC_ALLOC_PROF type visible independently of event storage. 32 combinations, matching comparable objects. Unrelated disabled-feature unused locals remain warnings.|
|D-02|Corrected and verified|Both IDE hooks run project-local digest verification. Matrix edits isolated copies. Explicit generation requires a known executable hash. Existing old generated Makefiles remain unsafe to replay.|
|V-01|Closed within tested scope|Corrected validation-only image, BEGIN through COMPLETE, 42 PASS rows, event and walk agree, baseline 12300 restored. Incomplete reports cannot count as pass.|
|V-02|Closed within tested scope|Two exhaustion paths reached expected terminal loop during 15 s captures. IPSR and fault statuses zero, one failure, no accounting errors. No physical moving payload inspection or guarantee beyond tested conditions.|
|W-02|Closed within tested scope|Static Debug and Release routes agree. Physical 0010000 diagnostic 37 each dispatch/return/entry/match/wrapper return, five completions, no misses, one extra outside window. Diagnostic cost excluded from ordinary comparisons.|
|L-02|Closed within tested scope|S0.6 preparation repeat.log, intentional failure then pool reinit and two validations in each of two host modes. Concurrent and reentrant operation unverified.|
|E-01|Historical evidence unavailable|Original 24-failure transcript missing. A 21-check replay cannot reproduce that exact record.|
|L-01|Retained limitation|Native ABI differs and original alignment sanitizer exclusion remains.|
|Build and historical provenance|Retained limitation|Captured local tools and inputs, matching current payloads and local repeated builds. Unknown exact historical compiler, upstream revision and original environment. Digests provide integrity only.|
|Timing and board|Retained limitation|No calibrated clock, exact electrical independence, temperature control, confirmed residency or complete PCB-specific documentation. One board, diagnostic boundaries only.|
|Capabilities|Deferred investigation|Other hardware, deep sleep, DMA, ITM, SWO and ETM unqualified. No evidence they are unsupported.|

S0.3 default remains coupled to NDEBUG absence unless explicitly overridden. MRBC_DEBUG is presence-based including external 0. Explicit runtime 0 conflicts with externally present MRBC_DEBUG. Configuration must agree across units and be cleanly rebuilt. The compiled guard cannot be evaluated fully by preprocessing alone. No material unresolved implementation defect found.

## Historical checkpoints (superseded)
### S0.R entry register

| ID | Finding and disposition |
|---|---|
| D-01 | Host undersized initialization corrected. ARM geometry cross-compiled. Physical validation pending. |
| W-01 | Corrected legacy profile declaration visibility. Unrelated unused locals remain. |
| W-02 | Measurement integrity defect corrected in four static routing checks. Verify physical entry and match counts before use. |
| D-02 | Fixed Release path replaced with local verification in both modes. Stale generated builds excluded. |
| E-01 | Original historical 24-failure transcript missing. The 21-check replay cannot establish exact reproduction. |
| V-01 | Physical STM32 memory validation pending. |
| V-02 | Physical fatal OOM verification pending. Host handler substitution establishes only host behavior. |
| L-01 | Original host sanitizer configuration excludes alignment. Native 64-bit layouts differ from STM32. |
| L-02 | Validator failure counter reset inspected. Dedicated repeated-invocation test absent. |

The [S0.3a audit](../../stage0_results/s03a_4lqQIZ/README.md) identified W-02 and [S0.3c](../../stage0_results/s03c_ETlUtY/README.md) reconfirmed it. S0.3c corrected the multi-token runtime selection bypass with regression coverage. S0.3d changes documentation only. Physical experiments require separate approval.

S0.4a inventory confirmed historical gaps. All open items retained.
S0.4b found a Release prebuild path outside copied trees. Isolate that step in future provenance probes. Existing defects unchanged.
S0.4c established exact local regeneration. Historical generator and upstream commit remain unknown. No defect closures.
S0.4d collector rejects unexpected prebuild hooks. No changes to existing runtime defects.
S0.4e retains D-01, W-01, W-02, E-01, V-01, V-02, L-01 and L-02. The collector isolates the fixed prebuild path only in its copy. The original build configuration still has that risk. Historical tool identity gaps remain documented separately in the provenance record.

## S0.R corrective maintenance
At entry D-02 was open. The fixed Release hook could reach working inputs from copies.
S0.Ra D-01 corrected in software. Boundary tests passed, ARM allocator cross-compiled. V-02 remains separate.
S0.Rb W-01 corrected, including the independent legacy profiling configuration. Unused-variable warnings remain distinct.
S0.Rc W-02 corrected for verified static routes. Physical wrapper entry and timing remain unverified.
S0.Rd D-02 corrected for both verified headless workflows. Regenerate stale IDE build directories before use.

S0.Re retains E-01, V-01, V-02, L-01, L-02 and physical task validation. Earlier checkpoint entries are historical.
S0.R externally accepted in software. S0.5a retains historical gaps.
S0.5b retains physical timer uncertainty.
S0.5c eight unrelated unused-variable warnings per build. No recurrence of corrected declarations.
S0.5d confirms payload identity, historical tool gaps remain.
S0.5e retains E-01, V-01, V-02, L-01, L-02 and physical routing/timing obligations. No new firmware defects established.
S0.6a board revision, documentation, probe and timing equipment unresolved. No physical verification.
S0.6b L-02 dedicated sequential host coverage passed twice, concurrency unsupported. V-01/V-02, physical routing and recovery qualification remain open.
S0.6c relative counter checks passed. Absolute calibration not executed. L-02 sequential host closure accepted.
S0.6d V-01, V-02, D-01 rejection and W-02 physical routing passed for tested images and conditions only.
S0.6e twenty valid frames. No absolute calibration or per-task proof on sealed images.
S0.6f retains E-01, L-01, absolute accuracy and board revision gaps. L-02 sequential host only. Fatal handler and wrapper qualification limited to tested diagnostics.
S0.7a owner acceptance supersedes earlier physical pending rows.
S0.7b current dispositions are at the top of this register.
S0.7c retains measurement uncertainty even with sample SD zero.
S0.7d advanced capabilities remain deferred. No additional defect closure.
S0.7e final audit found no unresolved material defect within the accepted boundaries.

## Stage 2 implementation register

- S2.1. Three allocator warnings exposed leftover event intermediates in OFF. Guarded computation and verified clean Debug and Release removal. No timing cost conclusion. Historical XML qualification remains.
- S2.2. The service guarantee remains external. Unqualified windows invalidate cycle rows. The saved-mask port and carry arithmetic are software-checked only.
- S2.3. Fixed missing NULL declaration. Explicit hook coverage checked with a native observer. Hardware correspondence and physical timing remain separate from the old W-02 verification.
- S2.4. No exclusive interrupt attribution. Timer lateness for a pre-existing sleeper is invalid without its initial horizon. Guarded wake results remain distinct from actual sleep residency.
- S2.5. Corrected a four-edge fixture expectation. Event accounting excludes request ownership, arbitrary malformed free-list recovery and post-fatal output. The host alignment exclusion remains in force for native runtime tests.
