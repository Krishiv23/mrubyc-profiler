# Stage 0 reference baselines

The [registry](../stage0_results/s05_ref01/registry.json) records digests, tool identities, evidence paths relative to its directory and qualification. The [closure](../stage0_results/s05_ref01/README.md) indexes commands and results. S0.R was externally accepted for software and non-hardware checks.

## Three distinct identities

| Release -Os, 0000000 | Runtime diagnostics | Project assertions | Flash B | Static RAM B |
|---|---|---|---:|---:|
| Historical B0 | supported by artifact | supported by artifact | 82584 | 35928 |
| R0-C compatibility | explicit 1 | active, NDEBUG absent | 82552 | 35928 |
| R0-P production-oriented candidate | explicit 0 | inactive, NDEBUG defined | 74856 | 35696 |

[Official B0](../baseline_results/B0.md) retains its original ELF. Ten [recorded reports](../baseline_results/b0_official_10runs.txt) each give 84 MHz, 15,211,998 cycles and 181,095 microseconds. This is one archived series with unknown measurement uncertainty. No independent observations were made here. Historical driver evidence and diagnostics support the policy inference. The [S0.4 limitations](build-provenance.md) apply to source completeness, dependencies, historical executable identities and generation. The earlier matrix minimal image is separate.

The current source includes Stage 0 allocator, failure handling, validation and configuration corrections. HEAD alone omits local edits. The source manifests are authoritative for these builds. Only .cproject and profiler_config.h differ from the original firmware inventory in the experiments. Only .cproject differs between the two effective inventories. R0-C uses 32 fewer flash bytes than B0 with equal static RAM. R0-P uses 7728 fewer flash and 232 fewer static RAM bytes than B0. These descriptive differences span source and policy changes. No historical overhead ratio is meaningful.

Use R0-C for future comparisons retaining diagnostics and checks. Use R0-P for comparisons with both switched off. Match source, compiler, optimization, workload, timer and test conditions across each comparison. Neither reference has physical qualification. The ordinary project defaults remain intact.

## What the window includes

Both current references target STM32F401RE Cortex-M4 Thumb hard float. The HSI PLL uses M=16, N=336, P=4, AHB /1, APB1 /2 and APB2 /1 for nominal 84 MHz HCLK. HAL startup, GPIO, USART2, initialization of the aligned 30 KiB pool and creation of arithmetic, control, method, yield and preempt tasks in that order precede the window. This order does not guarantee dispatch order or successful task creation.

The seven switches disable opcode counts, opcode cycles, task and scheduler profiling, allocation events, memory report and memory validation. DWT trace and cycle counting are still enabled by profiler initialization. Start clears CYCCNT and stop reads it without disabling it. The interval surrounds mrbc_run and includes boundary instructions, status storage, scheduling, VM execution, waiting and possible interrupt work. SysTick drives mrbc_tick and the HAL tick. The configured timeslice is ten ticks. The idle hook is empty. VM dispatch is direct. Global benchmark state and report code remain. After return opcode_report converts the 32-bit count with integer arithmetic using SystemCoreClock and prints the total and disabled-feature messages through UART. No wrap extension or independent timing check is provided. This configuration differs from the proposed architectural OFF mode.

## Static differences

R0-C has text/data/bss 81424/1128/34800 and R0-P 73960/896/34800. The joint policy change reduces text by 7464 and initialized data by 232 bytes. Flash differs by 7696 and static RAM by 232. Runtime and assertion effects overlap. Neither timing nor peak allocation follows from section sizes.

Target probes in [probe2.log](../stage0_results/s05_ref01/c/probe2.log) used each capture's compiler flags and matching header. Offset probe arrays encode offset plus one.

| Bytes | R0-C | R0-P |
|---|---:|---:|
| class | 24 | 16 |
| instance | 16 | 16 |
| kv | 24 | 24 |
| irep | 32 | 24 |
| callinfo | 40 | 36 |
| vm | 64 | 56 |
| tcb | 104 | 96 |
| irep.inst offset | 24 | 16 |
| vm.vm_id offset | 2 | 0 |
| tcb.vm offset | 40 | 40 |

R0-C retains allocator poisoning, diagnostic free checks including physical block traversal, and generated Object entries instance_methods, instance_variables, memory_statistics and object_id. R0-P omits those branches and entries. Both retain the corrected initialization guard. The replayed allocator objects matched their recorded hashes. Only R0-C's allocator references __assert_func. Both final images contain that symbol. Disassembly shows 50 distinct direct caller names in R0-C and 11 in R0-P. The latter are library routines including __gethex and multiprecision helpers. The R0-P MAP attributes the assertion dependency to prebuilt Newlib-nano. Project NDEBUG cannot recompile a linked archive.

## Reproducibility boundary

All six isolated builds used GCC 14.3.1 and GNU ld 2.44.0.20250616 from CubeIDE 2.2.0. The 53 compile commands and 23 runtime-consuming units per build agreed with each requested policy. Disassembly and MAP identify direct VM calls to 0x0800abe4 in R0-C and 0x08009b64 in R0-P. See c/check.log for actual addresses. The five RITE benchmark payloads and mrblib match their generated C sources and the historical image. Within each three-build group full ELF bytes, flat load bytes, section layout, sizes, symbols, MAP hashes and all 53 object hashes matched. The linker script temporary parent was normalized after checking its name and input digest. Compile command ordering also agreed. Absolute paths, times, generated metadata and manifests may differ. This is one local environment with trusted inputs. No cross-machine guarantee or authentication is implied.

## Subsequent physical qualification
S0.6 supersedes the pending physical status above for the tested board and reset protocol only. See [updated registry](../stage0_results/s06_exec_4c5hZa/registry.json). Ten reports per policy, no absolute calibration. The S0.5 snapshot stays unchanged.
