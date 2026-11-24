/*
 * profiler.h
 *
 *  Created on: Nov 18, 2026
 *      Author: zuflucht
 */

#ifndef MRUBYC_PROFILER_H_
#define MRUBYC_PROFILER_H_

#include <stdint.h>

void mrbc_profiler_init(void);
void mrbc_profiler_start(void);
uint32_t mrbc_profiler_stop(void);

#endif /* MRUBYC_PROFILER_H_ */
