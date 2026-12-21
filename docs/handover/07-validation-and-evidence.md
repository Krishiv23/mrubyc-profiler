# Stage 2 validation and evidence

Use [the package guide](../../stage2_results/s2_mvp01/README.md), [S2.6 review](../../stage2_results/s2_mvp01/s2.6/review.md) and [software report](../stage2/README.md). Verify SHA256SUMS inside the package before reviewing. The selected ordinary and IRQ inputs live under s2.6/boundary. Superseded attempts, earlier XML failures and synthetic provenance are preserved. Compare current sources only with the specified inventory. The Stage 1 snapshot is checked against its archived handover and original membership. Later handover additions and the production source changes are intentional.

No hardware scripts are verification tools. Keep all raw evidence internal and all recovery material private. Review [physical preflight](../stage2/physical.md) before any future authorized test. The material below predates this submission.

---

# Stage 1 evidence

Use the [consolidated decision](../../stage1_results/s1_contract01/README.md) and [reproduction guide](../../stage1_results/s1_contract01/reproduce.md). Verify the Stage 1 seal within its own directory. Use verify-archives.sh for historical evidence, then inspect the separate [live results](../../stage1_results/s1_contract01/resume/live.log). The six strict-source failures remain in the record. Keep device backups private.

The 57-case integrated log includes 5 policy, 17 metric, 28 reporting and 7 composition cases. The six additional Studio bridge cases give 63 distinct Python methods across the two logs. Two C assertion builds each exercised the same seven timebase groups. Preserve these scopes. The [final map](../../stage1_results/s1_contract01/s1.5/mvp.tsv) and [corrected resource check](../../stage1_results/s1_contract01/s1.5/closure-audit.log) supersede earlier indexing and subtotal drafts.

## Stage 0 consolidated verification
Follow [S0.7 offline checks](../../stage0_results/s07_close01/README.md). Earlier build and workspace examples are historical. Keep private recovery evidence local. Never replay hardware scripts for verification.

# Verification and evidence
Run from repository root with bash and fail-fast chaining:
```
bash tests/stage0/run_host_oom.sh &&
bash tests/stage0/run_host_memory_validation.sh &&
bash tests/stage0/run_host_allocator_invariants.sh &&
bash tests/stage0/run_host_runtime_init.sh &&
bash tests/stage0/run_host_validation_reliability.sh
```
Expected 8+4+24+4+10=50. Negative validation FAIL messages intentional (counts 2,2,1); fatal tests must reach handler without normal return. Capture logs with pipefail, preserve exact commands and exit codes. Check git diff --check and status; no commit. Cross-build isolated copy with CubeIDE headless, preserve ELF/MAP/config/.cproject/log/provenance/checksums. Validation-only 0000101: only events and validation enabled, wrapper absent, no benchmark timing. Physical acceptance: verified flash only after approval, capture UART before reset, BEGIN, zero initial errors/failures, matching walk, PASS 0, COMPLETE failures=0, no benchmark report. Missing completion = incomplete, not proof of cause.
Historical B0 official ten identical captures 15,211,998 cycles / 181095 us at 84MHz; no independent proof of separate runs or zero uncertainty. Official flash 82584 RAM35928; matrix B0 flash82592 RAM35928. Preserve differences. Official ELF SHA256 a7a3b6471be93d435d1068d01c4ae27c756dabeef2ed86b05263c789c0032f93. Historical matrix two 72/72 compile reports, not runtime validation. Preserve original archive and baseline_results/B0.md. Proposed future experiments: production off, timing, summary, latency, sampling rates, trace, debug off instrumentation, debug validation; independent timer/GPIO, wrap, ISR, scheduler transitions, high-water, fragmentation, parser, sampling accuracy, trace saturation, real optimization. No physical experiments without approval.

## S0.4 verification
[Procedure and limits](../build-provenance.md). From repository root with Python assertions enabled, run the following checks. Use --installed only with trusted local paths. The integration test mutates disposable copies.
```bash
set -eu
r=stage0_results/s04_u2hpYY
(cd "$r" && sha256sum -c SHA256SUMS)
python3 -B firmware_provenance.py verify "$r/e/verified" --installed
python3 -B -m unittest discover -s tests/stage0 -p test_provenance.py -v
python3 -B tests/stage0/check_provenance_bundle.py stage0_results/s0r_cgIGYJ/d/final/Release
```
S0.3c and S0.4b original build scripts can invoke the working-tree prebuild. For future captures use the guarded procedure in docs/build-provenance.md. Never use an existing evidence directory as output. The reviewed bundle is e/verified. The e/example preliminary bundle is retained for audit only.

## S0.R
See [review and reproduction](../../stage0_results/s0r_cgIGYJ/README.md). Compare current source with d/final captures only. Earlier S0.4 input hashes differ by design.

## S0.5
[Registry](../../stage0_results/s05_ref01/registry.json) and [verification procedure](../../stage0_results/s05_ref01/README.md). Earlier working-input lists describe their respective checkpoints. Use the original S0.R closure and checkpoint with the [external acceptance addendum](../../stage0_results/S0R_execution_checkpoint.acceptance.md).
S0.6a–b evidence stage0_results/s06_prep01/{a,b}, PLAN.md and AUTHORIZATION.md. Verify SHA256SUMS from the package directory. Preserve c–f for later authorized evidence.
S0.6 execution in stage0_results/s06_exec_4c5hZa/. Private backups and serials. Never publish or replay hardware drivers. See README and f/results.
