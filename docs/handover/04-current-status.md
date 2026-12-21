# Stage 2 software submitted for external review

19 December 2026. [Stage 1 was accepted by the owner](11-stage-1-acceptance-and-stage-2-authorization.md). S2.1–S2.6 are internally accepted for the production MVP and non-hardware verification. See the [consolidated report](../stage2/README.md), [evidence](../../stage2_results/s2_mvp01/README.md) and [last checkpoint](../../stage2_results/s2_mvp01/CHECKPOINT.md). The current selection is exclusively under s2.6/boundary. Both principal Release P images reproduced locally. A resumed XML fingerprint change and its effect on recipe identities are documented.

No Stage 2 hardware work or Stage 3 work has begun. The owner must decide software acceptance and physical authorization separately. Earlier status and pending-review text below are chronological records.

---

# Stage 1 submitted for external technical review

S1.1–S1.5 internally accepted for the [design and isolated prototypes](../stage1/README.md). The [consolidated report](../../stage1_results/s1_contract01/README.md) and [evidence guide](../../stage1_results/s1_contract01/reproduce.md) supersede the operational next steps in the checkpoint history. **Stage 2 has not started.** Await formal external acceptance and separate authorization.

S1.5 checked the 40 MVP paths, synthetic reports, four archived image layouts and 20 standalone object matches. The host timing comparison remains inconclusive. Target costs remain unmeasured. Exact S0.5 live-source verification failed in all six cases on [two IDE fingerprint fields](../../stage1_results/s1_contract01/resume/xml-disposition.md). Sealed integrity, offline provenance and installed checks passed. No production change, hardware operation or reference rebuild in Stage 1.

## Stage 1 checkpoint history

[Stage 0 externally accepted](10-stage-0-external-acceptance.md). These entries supersede historical pending statuses.

- S1.1 internally accepted. [Timebase](../stage1/timebase.md) and synthetic plus isolated ARM object checks complete. Next S1.2.

- S1.2 internally accepted. [Mode and resource policy](../stage1/modes.md) checked against legacy rules and linker evidence. Next S1.3.

- S1.3 internally accepted. [Metric and hook contract](../stage1/metrics.md) and 17 host model tests. Next S1.4.

- S1.4 internally accepted. [Reporting and Studio contract](../stage1/reporting.md), executable aggregate framing and 28 host tests. Next S1.5.

- Resumed S1.4 integration confirmed by six additional offline bridge cases and an eight-active-task fixture. The S1.5 cost review follows.

## Historical Stage 0 record

# Status — 2026-12-17
S0.1: fatal OOM HAL contract implemented; host 8/8; local STM32 Debug build passed; physical pending.
S0.2a: aggregate validation 4/4; historical accounting defect replayed, not exact historical 24 failures.
S0.2b: allocator invariants 24/24.
S0.2c: actual runtime initialization 4/4; validator unsigned int return interface.
S0.2d completed implementation and non-hardware verification. The cumulative host checkpoint was 50/50. The [preserved validation image](../../stage0_results/s02d_target_validation_20261217_104214/) used 0000101 with no wrapper. Two clean operations and one Debug build completed without errors or warnings. Five original comparisons and six checksums matched. Physical validation remains pending.

## S0.3 closure checkpoint

| Increment | Review status | Evidence |
|---|---|---|
| S0.3a runtime debug audit | Accepted | [Debug and Release audit](../../stage0_results/s03a_4lqQIZ/README.md) |
| S0.3b explicit control | Accepted | [34 focused checks and 50 behavioral cases](../../stage0_results/s03b_w5wPtO/README.md) |
| S0.3c non-hardware verification | Accepted | [38 focused checks, 50 independent behavioral cases and seven cross-builds](../../stage0_results/s03c_ETlUtY/README.md) |
| S0.3d documentation | Accepted | [Contract](../runtime-debug-configuration.md) and [closure record](../../stage0_results/s03d_DPZioG/closure.md) |

Defaults and historical evidence preserved. Physical runtime validation remains pending. W-02 remains a separate measurement integrity defect. Correct it before relying on wrapper-derived task data. D-01 and W-01 remain separate.

S0.3 closed for implementation, documentation and non-hardware verification. S0.4 externally accepted and closed. S0.R authorized. S0.5–S0.7 pending.

## S0.4 internal checkpoints
- a accepted. [Inventory](../../stage0_results/s04_u2hpYY/a/review.md). Next resolve actual compiler and linker.
- b accepted. [Observed toolchain](../../stage0_results/s04_u2hpYY/b/review.md). Release prebuild references the working tree. Guard future copies. Next compare bytecode.
- c accepted. [Bytecode and runtime](../../stage0_results/s04_u2hpYY/c/review.md). Next implement the manifest.
- d accepted for integration testing. [Collector and tests](../../stage0_results/s04_u2hpYY/d/review.md). Next verify a fresh guarded capture.
- e internally accepted. [Closure and review](../../stage0_results/s04_u2hpYY/e/closure.md). 10 unit checks and 27 integration cases passed. Verified the final [manifest](../../stage0_results/s04_u2hpYY/e/verified/manifest.json) and [contract](../build-provenance.md). S0.4 externally accepted. See [acceptance addendum](../../stage0_results/s0r_cgIGYJ/S04-acceptance.md). No physical runtime work. S0.5 has not started.

## S0.R internal checkpoints
- Ra internally accepted. [D-01 verification](../../stage0_results/s0r_cgIGYJ/a/review.md). Next W-01.
- Rb internally accepted. [W-01 verification](../../stage0_results/s0r_cgIGYJ/b/review.md). Next W-02.
- Rc internally accepted. [W-02 static call routing](../../stage0_results/s0r_cgIGYJ/c/review.md). Physical coverage pending. Next D-02.
- Rd internally accepted. [Isolation checks](../../stage0_results/s0r_cgIGYJ/d/review.md). Next consolidated review.

- Re internally accepted. S0.R awaits external review. [Closure](../../stage0_results/s0r_cgIGYJ/README.md). S0.5 has not started.

## S0.5
[S0.R externally accepted](../../stage0_results/S0R_execution_checkpoint.acceptance.md). S0.5a historical evidence verified.
- S0.5b specifications accepted internally. Both retain DWT.
- S0.5c six captures verified. Compare full images next.
- S0.5d three matching builds per policy. Local scope only.
- S0.5e internally accepted for local non-hardware scope. [References](../reference-baselines.md). Await external review. S0.6 planned only.

## S0.6
[S0.5 externally accepted](../../stage0_results/S05_external_acceptance.md). S0.6a local capability inventory complete, physical facts pending.
- S0.6b software preparation internally accepted. [Physical gate](../../stage0_results/s06_prep01/PLAN.md) pending. Nine isolated images, no board operations. S0.6c–f unstarted.
S0.6a/b externally accepted. S0.6c executed on F401RE. See stage0_results/s06_exec_4c5hZa/c/review.md. Proceed to d.
S0.6d physical checks passed. See stage0_results/s06_exec_4c5hZa/d/review.md. Next sealed references.
S0.6e sealed reference UART runs passed 10 per policy. Original firmware fully compared and startup observed.
S0.6f internally qualified for bounded cycle comparisons on the tested target. Await S0.6 external review. No S0.7 work.
S0.6 externally accepted. S0.7a evidence consolidated, 1306 prior entries verified.
S0.7b defect scope audited. No unresolved material defect.
S0.7c registry frozen. R0-P primary. See stage0_results/s07_close01/c/registry.json.
S0.7d Stage 1 entry brief prepared only.
S0.7e internal closure recommended. Preserve the historical status lines above as checkpoint records.

## Stage 2 software checkpoints (latest supersedes earlier handoffs)

Owner [accepted Stage 1](11-stage-1-acceptance-and-stage-2-authorization.md). [S2.1](../../stage2_results/s2_mvp01/s2.1/review.md) OFF and isolated recipe checks passed. Continue through S2.6 under the software authorization.
[S2.2](../../stage2_results/s2_mvp01/s2.2/review.md) serialized clock and lifecycle passed native vectors, mocked registers and ARM object checks. Proceed with task instrumentation.
[S2.3](../../stage2_results/s2_mvp01/s2.3/review.md) explicit VM hooks passed native correspondence checks and a minimal ARM link. Next trace committed states and request pairs.
[S2.4](../../stage2_results/s2_mvp01/s2.4/review.md) native and synthetic scheduler and latency checks passed, including a tick-injected idle experiment. Next allocator accounting.
[S2.5](../../stage2_results/s2_mvp01/s2.5/review.md) memory ledger, boundary walks, fatal substitutes and Stage 0 regression passed. Next M2 reporting and matched integration.
