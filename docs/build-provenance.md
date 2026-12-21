# Firmware build provenance

The [collector](../firmware_provenance.py) captures a fresh local STM32CubeIDE build and writes a versioned JSON record together with supporting files. It uses the matrix helper's feature order, dependency rules and size parser. It never runs the matrix. The [verified Release example](../stage0_results/s04_u2hpYY/e/verified/manifest.json) records a dirty workspace at `0a85969b5ed20de070ee62aeced34455683a40ac`. HEAD alone cannot reconstruct its inputs.

## Capture and verify

Run from the repository root on a trusted Linux project with Python 3.10+, Git, readable child process information in /proc and CubeIDE 2.2.0 in /opt/st. The output directory must be new and outside firmware. Keep it separate from earlier evidence. The optional mrbc path names a trusted executable queried for its version. Compilation uses the existing C arrays.

```bash
set -eu
work=$(mktemp -d)
python3 -B firmware_provenance.py capture "$work/release" --mode Release \
  --mrbc "$HOME/mruby/mruby-compiler/bin/mrbc"
python3 -B firmware_provenance.py verify "$work/release" --source firmware --installed
```

Both modes now verify reviewed arrays in the project copy. See [generation policy](stage0-corrective-maintenance.md). S0.4 removed a fixed Release hook in the temporary project. Avoid replaying old S0.3c or S0.4b scripts against working inputs.

The collector excludes Debug and Release outputs and uses separate Eclipse configuration and workspace directories for clean builds. Each unit must compile once. Select --mode Debug or Release and --features 1111110 or 1100110 for the observed routes. New captures record scheduler calls and check them against the feature selection. Earlier v1 bundles lack that check. Both modes passed S0.R integration. Keep partial output and use a fresh directory for retries.

To check the saved example without building or invoking any recorded command, run

```bash
r=stage0_results/s04_u2hpYY
python3 -B firmware_provenance.py verify "$r/e/verified"
(cd "$r" && sha256sum -c SHA256SUMS)
```

Offline verification reconstructs derived fields, checks internal consistency and compares the canonical record and evidence hashes. It works after relocating the bundle. Add `--source firmware` to compare all current original firmware paths and hashes, including additions and deletions. Add `--installed` only for trusted records to rehash the recorded local tool paths and external dependencies. These checks do not update the record. Keep an independently trusted digest or copy. An attacker able to rewrite both records and checksums could fabricate a consistent bundle.

## Schema mrubyc-profiler/build/1

Hashes use SHA-256. Timestamps are host UTC readings in ISO 8601. Times and absolute paths can legitimately differ. Compare the fields appropriate to the question instead of requiring identical manifest files.

| JSON field | Meaning and evidence boundary |
|---|---|
| schema, build_id, capture | Schema identifier, ELF content hash and capture type. Separate captures of identical ELF bytes share an ID. The start time identifies an observation. |
| snapshot | Pre-build time, mode, branch, HEAD, dirty state, firmware status and tracked paths. original hashes the repository inputs. inputs hashes the isolated copy after removing the hook. |
| untracked_inputs | Firmware inputs outside Git's tracked set, including ignored files. The example has two IDE settings files. |
| input_sha256, runtime_sha256 | Hash of UTF-8 compact JSON with sorted keys and separators comma and colon, using Python's default ASCII escaping. Values are file hashes. Keys are relative to firmware or Core/mrubyc_src respectively. No timestamps or build directory prefixes. |
| compile, link | Ordered driver argument arrays parsed from the actual build log. The objects.list response file is retained. processes.json records sampled executable paths, parent relationships and arguments. |
| configuration | Target flags, compilation flags, effective debug and assertion values, seven feature definitions and bits, runtime consumer count and requested VM wrapper linkage. See [runtime contract](runtime-debug-configuration.md). |
| observations | Build end time, command, exit, host platform, selected locale/time variables, helper hashes, tool paths and resolved hashes, versions, external file hashes, linker script, specs, generated make inputs, object hashes and post-build IDE metadata changes. |
| observations.effective_units | Per-source GCC replay using the logged include, target and definition options. Selected runtime, target and assertion macros and project/system dependencies. Missing macros are absent. |
| observations.ruby, mrbc_candidate, runtime_version | C, Ruby and bytecode identities, RITE headers and lengths, optional local compiler candidate and vendored VERSION. Candidate association does not establish historical use. |
| libraries | MAP LOAD paths and archive members selected to satisfy references. Extraction precedes section garbage collection. |
| evidence_sha256, size_bytes | Bundle file digests, GNU size totals and text+data flash and data+bss static RAM in bytes. observations.sections retains section-level size output. |
| unknown | Historical generator, original invocation, upstream commit and physical results explicitly null. An omitted or unavailable optional compiler also yields null. |

The original and isolated inventories include all files under firmware except the two build output directories. The example has 185 files each. CubeIDE changed the isolated language.settings.xml detector hash during import. This exception is recorded. Other input drift aborts capture. Tool and external file hashes are observations on the same host immediately after compilation. Per-file definitions and system header dependencies are compiler replays, not a filesystem trace. For comparisons, check the recorded tool hashes, dependency identities, Ruby arrays, scripts, effective policy, commands, workload and image identity as well as the source digest.

Only LANG, LC_ALL, TZ and SOURCE_DATE_EPOCH are copied from the environment. This is not a hermetic build or a complete inventory of Java, Eclipse plugins, host shared objects or environment variables. Process sampling can miss short-lived children and can observe a fork before exec. Deduplicate actual command arguments. The ephemeral linker response file was not archived. The link driver, collect2, observed ld process, object list, map and verbose replay constrain the link. Never execute commands from an untrusted bundle. The tool assumes this project's GCC command syntax, generated C array format, current GNU MAP format and a single linker script without INCLUDE. It does not authenticate a source archive, decode every opcode or prove runtime operation.

## Verified toolchain and link

[Live build](../stage0_results/s04_u2hpYY/b/run/build.log), [tool probes](../stage0_results/s04_u2hpYY/b/tools.log), [process evidence](../stage0_results/s04_u2hpYY/b/check.log) and [final capture](../stage0_results/s04_u2hpYY/e/verified/) establish the following for this host.

- The IDE RPM was stm32cubeide_2.2.0-2.2.0-29186_20260626_0934.x86_64. Bundled make reported 4.4.1_st_20260330-0700. GCC 14.3.1 invoked cc1 and the assembler. The link chain was GCC → collect2 → GNU ld 2.44.0.20250616. Relative to the GNU Tools for STM32 plugin's tools directory, these are bin/arm-none-eabi-gcc, lib/gcc/arm-none-eabi/14.3.1/{cc1,collect2} and arm-none-eabi/bin/{as,ld}. Exact paths, tool hashes and versions are in observations.tools.
- Fedora ARM GCC 15.2.0 and native GCC 16.2.1 were available separately. Running collect2 --version directly also queried Fedora ld 2.45. The actual build process tree and verbose driver replay resolved the bundled linker. S0.3a and S0.3c corroborate the compiler version and configuration.
- Release used GNU11, -Os, no -g, Cortex-M4 Thumb, FPv4-SP-D16 hard float, no NDEBUG, runtime diagnostics and assertions active, 1111110 and --wrap=mrbc_vm_run. The wrapper call was checked by disassembly. W-02 remains open for Debug.
- STM32F401RETX_FLASH.ld has no INCLUDE. The linked inputs include startup_stm32f401retx.o, crti.o, crtbegin.o, crt0.o, crtend.o and crtn.o. The verbose driver read nano.specs and nosys.specs from the base ARM library directory. The thumb/v7e-m+fp/hard query candidates have matching bytes.
- [Archive evidence](../stage0_results/s04_u2hpYY/b/members.txt) shows 63 newlib-nano libc_nano.a members and 13 libgcc.a members selected. Both appear at mapped addresses. Full libc.a, libm.a and libnosys.a occur in LOAD records without selected members. The script's DISCARD references are another reason to avoid treating an archive name as linked code.
- Three S0.4 Release builds produced the same ELF digest. The first ran the original prebuild without regeneration. Two guarded captures omitted the hook. Current S0.R source differs.

## Ruby and runtime lineage

The [local compiler record](../stage0_results/s04_u2hpYY/c/details.log) resolves /home/zuflucht/mruby/mruby-compiler/bin/mrbc to build/host/bin/mrbc. It reports mruby 4.0.0 (2026-04-20). Its associated clean checkout points to https://github.com/mruby/mruby.git, detached tag 4.0.0 at 831da26b9021de0369d17b71b5667e2941a1a32d. The top-level build_config.rb redirects the reader to build_config/default.rb, which selects the default gembox. Host object dependency records support association with the checkout. Two GCC comment strings and the current files cannot reconstruct the original build flags.

[Workload identities](../stage0_results/s04_u2hpYY/c/workloads.json) include individual source, C and payload hashes. The actual make rule invokes mrbc -vB -Bbench_NAME bench_NAME.rb. The five symbols are bench_arithmetic, bench_control, bench_method, bench_preempt and bench_yield. Their lengths are 122, 137, 181, 143 and 121 bytes respectively. mrblib_bytecode is 4,281 bytes. All six use RITE0400, MATZ0000 and a big-endian length at bytes 8–11 matching the extracted size.

The local mrubyc-release4.0.0 archive and extracted regular entries agree. Its README points to https://github.com/mrubyc/mrubyc. No exact upstream commit was recovered. [File comparison](../stage0_results/s04_u2hpYY/c/runtime.json) matched 58 vendored files with release src. Five differ (alloc.c, alloc.h, vm.c, vm_config.h and rrt0.c). LICENSE, hal.h and profiler_config.h are additional to src. The HAL differs from the release STM32 HAL. Use the local runtime digest for unambiguous comparisons.

[Isolated regeneration](../stage0_results/s04_u2hpYY/c/compare.log) reproduced all 15 generated headers including class, method, symbol and Unicode tables. It used local support scripts with the vendored sources and release Ruby inputs. mrblib used -Bmrblib_bytecode --remove-lv with enum, array, global, hash, numeric, object, range and string in that order. All six C files and all bytecode bytes matched exactly. The tools for regenerating these inputs are not entirely vendored. For a repeat with the same trusted local checkout and release tree, run the following from the repository root. The scripts write into temporary directories and the new output folder.

```bash
out=$(mktemp -d)
python3 stage0_results/s04_u2hpYY/c/compare.py "$out" > "$out/compare.log"
```

Inspect the individual equality flags, generated table comparisons and compiler output. A zero process exit alone does not establish equality.

## Historical B0 boundary

[Official B0](../baseline_results/B0.md) retains SHA-256 `a7a3b6471be93d435d1068d01c4ae27c756dabeef2ed86b05263c789c0032f93`. The [archived build log](../profiler_b0_build_20261216_logs/01_0000000.log) supplies driver commands, Release -Os, no wrapper, no regeneration and 30 warnings. The ELF comment identifies STM32 GCC 14.3.1. Debug allocator strings and assertion support survive. [ELF extraction](../stage0_results/s04_u2hpYY/e/historical.log) matches all six bytecode payloads. These checks identify bytes and recorded settings. They cannot establish which historical mrbc generated them, the exact historical linked tools and dependencies, a complete source snapshot, or independent physical repetitions. There is no retrospective build manifest for B0. Its ten recorded observations and official footprint remain unchanged. Baseline reproducibility belongs to S0.5.

## S0.5 references
Use capture NEW_DIRECTORY --reference R0-C or --reference R0-P with the command above. The selector requires Release and 0000000 and applies definitions in the copied project. Verification checks the requested policy against command flags and effective macros. Older bundles omit the optional selector. See [reference results](reference-baselines.md).
