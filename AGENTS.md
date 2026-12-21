# Engineering instructions
Read docs/handover/01-project-context.md through 08-next-task.md before work. Read existing docs/measurement-specification.md and inspect actual source; historical specifications may differ from accepted direction. Treat current-status as a checkpoint, not proof of current working tree. Work in manageable increments, with evidence and exact commands. Preserve existing uncommitted changes (especially run_profiler_build_matrix.py --save-elf), historical B0, logs and artifacts. Never commit, push, reset, clean, discard changes, overwrite evidence, flash hardware or perform risky hardware experiments without explicit approval. Ask before system installs or major architecture departures. Local source edits, host tests and isolated cross-builds are permitted within assigned scope. No blanket authorization for entire roadmap. Report actual results, failures, limitations and decisions; distinguish host, cross-build and physical runtime evidence. Do not fabricate results. Update status and defect register after each increment. Start with S0.3a audit, read-only source inspection and isolated build probes; no production edits in audit.

## Approved work packages
Unless the owner specifies another review boundary, execute each approved work package autonomously through its constituent increments. The initial S0.3a audit instruction above applied to project onboarding and remains satisfied.
- At each checkpoint inspect the actual implementation and evidence, challenge assumptions, run reproducible checks, investigate discrepancies, correct confirmed defects within scope and repeat affected checks.
- Preserve separate evidence and an internal acceptance record per increment. Record objectives, commands, results, decisions and limitations. Update persistent handover status and the defect register at each checkpoint.
- Proceed automatically after verification without routine external approval between increments. Describe internal technical review accurately. Never present self-review as independent external verification.
- Seek approval before major architectural departures, destructive operations, flashing, physical experiments, system changes or material scope expansion. Never commit or push without explicit authorization.
- Submit one consolidated report and stop at the approved work-package boundary. This grants no authority to start the next package.

### Build isolation finding
Use project-local digest verification for both configurations and fresh isolated build directories. See docs/stage0-corrective-maintenance.md. Old generated Makefiles and historical scripts may still refer to the original working tree. Do not run them against original generated files.

## Stage 0 closure boundary
Use stage0_results/s07_close01/README.md and the latest owner decision. S0.6 execution contains private device flash and identifiers. Keep evidence local, exclude it from publication, and never replay device drivers as verification. Use offline checks. Preserve B0, R0-C and R0-P as frozen identities. R0-P is the primary experimental reference. A Stage 1 brief is not authorization to implement it.

## Stage 1 review boundary
Stage 0 including S0.6 is externally accepted within its recorded scope. Read docs/handover/09-stage-0-closure-and-stage-1-authorization.md and 10-stage-0-external-acceptance.md in that directory. Use docs/stage1/README.md for the proposed measurement contract and stage1_results/s1_contract01/README.md for verification. Stage 1 is submitted for external technical review. Preserve its evidence by addendum. Stage 2 requires separate owner authorization. No device operations follow from this checkpoint.

Keep archival integrity, offline provenance, installed dependencies and live source checks separate. All six S0.5 exact live checks failed at Stage 1 closure on the ignored firmware/.settings/language.settings.xml. See stage1_results/s1_contract01/resume/xml-disposition.md. Do not repair that file or relax verification to force a match. Inventory the actual workspace and effective inputs of any future authorized build.

## Stage 2 software boundary
The [new owner decision](docs/handover/11-stage-1-acceptance-and-stage-2-authorization.md) supersedes pending Stage 1 review. Use docs/stage1/stage2-entry.md, the accepted Stage 1 contracts, and stage2_results/s2_mvp01/CHECKPOINT.md. Preserve sealed Stage 0 and Stage 1 archives. Fresh isolated builds must retain original and effective inventories. Keep legacy defaults and use explicit OFF or SUMMARY in selected copies. No device operations, commits, pushes or Stage 3.

## Stage 2 software submission
The latest [handover](docs/handover/08-next-task.md) and [software report](docs/stage2/README.md) supersede in-progress checkpoints. S2.1–S2.6 await external software acceptance. Use the sealed stage2_results/s2_mvp01/ guide and only s2.6/boundary identities for the proposed pilot. Preserve the older failed source checks and the subsequent XML difference documented under final/resume. Do not edit the ignored XML, rewrite old identities or modify a sealed bundle.
A separate owner decision is required before any hardware action. Use docs/stage2/physical.md and a fresh verified backup and recovery gate. No Stage 3 work is implied.
