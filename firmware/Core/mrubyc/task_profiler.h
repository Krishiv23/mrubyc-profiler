/*
 * task_profiler.h
 *
 * Task and scheduler profiling configuration.
 */

#ifndef MRUBYC_TASK_PROFILER_H_
#define MRUBYC_TASK_PROFILER_H_

#include <stdint.h>

#include "../mrubyc_src/mrubyc.h"
#include "../mrubyc_src/profiler_config.h"

/* Task execution profiling */
#if MRBC_ENABLE_TASK_PROFILING

void mrbc_task_profiler_init(void);

int mrbc_task_profiler_register(mrbc_tcb *tcb);

void mrbc_task_profiler_report(uint32_t benchmark_cycles);

#endif /* MRBC_ENABLE_TASK_PROFILING */


/* Scheduler event profiling */
#if MRBC_ENABLE_SCHEDULER_PROFILING

#define MRBC_PROFILE_EVENT_YIELD       1
#define MRBC_PROFILE_EVENT_TIMESLICE   2
#define MRBC_PROFILE_EVENT_PREEMPTION  3

void mrbc_task_profiler_record_scheduler_event(
    mrbc_tcb *tcb,
    uint8_t event
);

#endif /* MRBC_ENABLE_SCHEDULER_PROFILING */

#endif /* MRUBYC_TASK_PROFILER_H_ */
