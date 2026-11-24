/*
 * task_profiler.h
 *
 *  Created on: Nov 20, 2026
 *      Author: zuflucht
 */

#ifndef MRUBYC_TASK_PROFILER_H_
#define MRUBYC_TASK_PROFILER_H_

#include <stdint.h>
#include "../mrubyc_src/mrubyc.h"

void mrbc_task_profiler_init(void);
int mrbc_task_profiler_register(mrbc_tcb *tcb);
void mrbc_task_profiler_report(uint32_t benchmark_cycles);

#define MRBC_PROFILE_EVENT_YIELD       1
#define MRBC_PROFILE_EVENT_TIMESLICE   2
#define MRBC_PROFILE_EVENT_PREEMPTION  3

void mrbc_task_profiler_record_scheduler_event(
    mrbc_tcb *tcb,
    uint8_t event
);

#endif /* MRUBYC_TASK_PROFILER_H_ */
