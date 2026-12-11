# Arithmetic Workload Scaling — mruby/c Profiler Studio

## Research question

How does doubling the arithmetic workload affect mruby/c execution cost, opcode behaviour and scheduler activity?

## Hypothesis

Increasing arithmetic loop iterations from 5,000 to 10,000 will increase the arithmetic task's VM execution cycles and alter the overall opcode distribution.

## Experimental methodology

**Baseline:** Arithmetic loop with 5,000 iterations.

**Candidate:** Arithmetic loop with 10,000 iterations.

The other four benchmark workloads were left unchanged.

Both reports indicate an 84 MHz system clock. The profiler instrumentation was kept unchanged during the experiment.

## Results

| Measurement | Baseline | Candidate | Change |
|---|---:|---:|---:|
| Whole benchmark cycles | 18,473,433 | 23,217,454 | +25.68% |
| Execution time | 219,921 µs | 276,398 µs | +25.68% |
| Opcode fetches | 140,679 | 195,679 | +39.10% |
| Average cycles/fetch | 131.31 | 118.65 | −9.64% |
| Arithmetic task VM cycles | 4,743,336 | 9,485,246 | +99.97% |
| Task dispatches | 40 | 46 | +15.00% |
| Peak live memory | 12,352 B | 12,352 B | No change |

## Opcode observations

- OP_ADD executions increased from 8,000 to 13,000.
- OP_MOVE executions increased from 41,020 to 61,020.
- OP_MOVE's measured cycle share increased from 21.14% to 25.73%.
- OP_SSEND remained at approximately 3,000 executions.

## Interpretation

Doubling the arithmetic loop increased the arithmetic task's VM cycles by approximately 100%.

The complete benchmark's cycle count increased by approximately 25.68%, because arithmetic is only one component of the five-task workload.

The reduction in average cycles per opcode fetch reflects a change in opcode composition. It does not establish that individual instructions became faster.

Memory measurements remained unchanged in this experiment.

## Limitations

- One captured run per configuration; statistical repeatability has not yet been established.
- Firmware revision and build configuration were not recorded in the original UART reports.
- No allocation-site attribution or scheduler event timeline is available.
- Results describe this particular benchmark configuration, not all mruby/c applications.

## Conclusion

The profiler successfully captured workload-dependent changes in execution cycles, opcode frequency, task execution distribution and scheduler activity.

The experiment demonstrates the usefulness of collecting multiple layers of runtime measurements when investigating embedded scripting performance.

**Software:** mruby/c Profiler Studio  
**Target:** STM32F401RE  
**Reported system clock:** 84 MHz
