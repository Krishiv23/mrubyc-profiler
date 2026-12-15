/*
 * opcode_cycle_profiler.h
 *
 *  Created on: Nov 24, 2026
 *      Author: zuflucht
 */

#ifndef MRUBYC_OPCODE_CYCLE_PROFILER_H_
#define MRUBYC_OPCODE_CYCLE_PROFILER_H_

#include <stdint.h>
#include "../mrubyc_src/vm_config.h"

#if MRBC_ENABLE_OPCODE_CYCLE_PROFILING

#include "main.h"

#define MRBC_OPCODE_CYCLE_NOW() ((uint32_t)DWT->CYCCNT)

extern uint32_t mrbc_opcode_cycle_count[256];
extern uint32_t mrbc_opcode_cycle_sample_count[256];

void mrbc_opcode_cycle_profiler_reset(void);

#endif

#endif /* MRUBYC_OPCODE_CYCLE_PROFILER_H_ */
