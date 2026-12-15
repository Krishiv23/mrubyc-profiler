/*
 * memory_report.h
 *
 *  Created on: Nov 20, 2026
 *      Author: zuflucht
 */

#ifndef MRUBYC_MEMORY_REPORT_H_
#define MRUBYC_MEMORY_REPORT_H_

#include "../mrubyc_src/profiler_config.h"

#if MRBC_ENABLE_MEMORY_REPORT

void mrbc_memory_report_start(void);
void mrbc_memory_report_finish(void);

#endif /* MRBC_ENABLE_MEMORY_REPORT */

#endif /* MRUBYC_MEMORY_REPORT_H_ */
