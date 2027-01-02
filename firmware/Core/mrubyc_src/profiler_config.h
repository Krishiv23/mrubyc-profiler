/*
 * profiler_config.h
 *
 *  Created on: Dec 15, 2026
 *      Author: zuflucht
 */

#ifndef MRUBYC_SRC_PROFILER_CONFIG_H_
#define MRUBYC_SRC_PROFILER_CONFIG_H_

/*
 * mruby/c Profiler Configuration
 *
 * 1 = Enabled
 * 0 = Disabled
 *
 * Defaults preserve full-profiler behavior.
 */

#if __has_include("../mrubyc/custom_tasks.h")
#include <stdint.h>
#define PROFILER_OPTIONS
#include "../mrubyc/custom_tasks.h"
#undef PROFILER_OPTIONS
#endif

/* Opcode instrumentation */
#ifndef MRBC_ENABLE_OPCODE_COUNTING
#define MRBC_ENABLE_OPCODE_COUNTING 1
#endif

#ifndef MRBC_ENABLE_OPCODE_CYCLE_PROFILING
#define MRBC_ENABLE_OPCODE_CYCLE_PROFILING 1
#endif

/* Task execution profiling */
#ifndef MRBC_ENABLE_TASK_PROFILING
#define MRBC_ENABLE_TASK_PROFILING 1
#endif

/* Scheduler event profiling */
#ifndef MRBC_ENABLE_SCHEDULER_PROFILING
#define MRBC_ENABLE_SCHEDULER_PROFILING 1
#endif

/* Memory instrumentation */
#ifndef MRBC_ENABLE_ALLOC_EVENT_PROFILING
#define MRBC_ENABLE_ALLOC_EVENT_PROFILING 1
#endif

#ifndef MRBC_ENABLE_MEMORY_REPORT
#define MRBC_ENABLE_MEMORY_REPORT 1
#endif

/* Diagnostic tools */
#ifndef MRBC_ENABLE_MEMORY_VALIDATION
#define MRBC_ENABLE_MEMORY_VALIDATION 0
#endif

/*
 * Scheduler profiling currently uses per-task
 * statistics maintained by the task profiler.
 */
#if MRBC_ENABLE_SCHEDULER_PROFILING && \
    !MRBC_ENABLE_TASK_PROFILING
#error "Scheduler profiling requires task profiling"
#endif

#if MRBC_ENABLE_MEMORY_VALIDATION && \
    !MRBC_ENABLE_ALLOC_EVENT_PROFILING
#error "Memory validation requires allocation event profiling"
#endif

#if defined(MRBC_PROFILE_MODE) || defined(MRBC_PROFILE_MASK)
#include "../mrubyc/profile_config.h"
#endif

#endif /* MRUBYC_SRC_PROFILER_CONFIG_H_ */
