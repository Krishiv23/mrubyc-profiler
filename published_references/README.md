# Published firmware identities

These five ELF files are selected, unmodified engineering artifacts. B0 is archival. R0-C and R0-P are frozen Stage 0 references. The Stage 2 OFF and SUMMARY images passed software and isolated build checks. Physical qualification of the Stage 2 images is pending.

The full historical and Stage 2 evidence packages remain local because they include private recovery material, device identifiers, build directories and transient files. Their sealed manifests retain their original membership.

Run `cd published_references && sha256sum -c SHA256SUMS` to verify this publication set. Build settings and measured results are documented in `docs/reference-baselines.md` and `docs/stage2/README.md`.
