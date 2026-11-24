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

#endif /* MRUBYC_TASK_PROFILER_H_ */
