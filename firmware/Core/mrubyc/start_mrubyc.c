#include "main.h"
#include "observe.h"
#include "profile_config.h"
#include "profile_internal.h"
#include "profile_experiment.h"
#include "profiler.h"
#include "memory_report.h"
#include "memory_validation.h"
#include <stdio.h>
#include "../mrubyc_src/mrubyc.h"
#include "opcode_cycle_profiler.h"
#include "task_profiler.h"
#include "../mrubyc_src/profiler_config.h"


#ifndef MRBC_BENCH_SINGLE
#define MRBC_BENCH_SINGLE 0
#endif

#if !defined(PROFILER_CUSTOM) && __has_include("custom_tasks.h")
#include "custom_tasks.h"
#endif

#ifdef PROFILER_CUSTOM
#if !defined(OBS_CUSTOM)
#if MRBC_PROFILE_MODE != PROFILE_LEGACY || MRBC_BENCH_SINGLE || MRBC_ENABLE_MEMORY_VALIDATION || !MRBC_ENABLE_TASK_PROFILING
#error "Restore default tasks before selecting a controlled configuration"
#endif
#endif
#elif MRBC_BENCH_SINGLE
#if MRBC_PROFILE_MODE != PROFILE_LEGACY || MRBC_ENABLE_MEMORY_VALIDATION || !MRBC_ENABLE_TASK_PROFILING
#error "The single benchmark requires legacy task profiling in a benchmark image"
#endif
#include "../mrubyc_src/global.h"
extern const uint8_t bench_single[];
#else
extern const uint8_t bench_arithmetic[];
extern const uint8_t bench_control[];
extern const uint8_t bench_method[];
extern const uint8_t bench_yield[];
extern const uint8_t bench_preempt[];
#endif

#if MRBC_ENABLE_OPCODE_COUNTING
extern volatile uint32_t mrbc_opcode_fetch_count[256];
#endif

#if MRBC_PROFILE_MODE == PROFILE_LEGACY
volatile uint32_t benchmark_cycles = 0;
volatile int benchmark_status = 0;

// opcode_reporter
extern void opcode_report(uint32_t total_cycles);
#endif

/* mruby/c プログラムが使うワークメモリの確保 */
#define MRBC_MEMORY_SIZE (1024*30)
static _Alignas(void *) uint8_t memory_pool[MRBC_MEMORY_SIZE];

/*! mruby/c プログラムの実行開始
*/
void start_mrubyc( void )
{
#if MRBC_ENABLE_MEMORY_VALIDATION
  /* A validation image is not a benchmark image. Flush before fatal paths. */
  printf("\r\nMEMORY VALIDATION RUN: BEGIN\r\n");
  fflush(stdout);
#endif
  mrbc_init(memory_pool, MRBC_MEMORY_SIZE);

  // ユーザ定義メソッドの登録
  //mrbc_define_method(0, 0, "led_write", c_led_write);
#if MRBC_ENABLE_TASK_PROFILING
  mrbc_task_profiler_init();
#endif

#ifdef PROFILER_CUSTOM
  for (size_t i = 0; i < sizeof profiler_registry / sizeof profiler_registry[0]; ++i) {
    mrbc_tcb *task = mrbc_create_task(profiler_registry[i].code, NULL);
#if OBS_ENABLED
    obs_bind(i, task, profiler_registry[i].code);
#endif
    if (!task
#if MRBC_ENABLE_TASK_PROFILING
        || mrbc_task_profiler_register(task) < 0
#endif
       ) {
      printf("Task %s creation or registration failed\r\n", profiler_registry[i].name);
      fflush(stdout);
      return;
    }
    mrbc_set_task_name(task, profiler_registry[i].name);
  }
#elif MRBC_BENCH_SINGLE
  mrbc_tcb *single = mrbc_create_task(bench_single, NULL);
  if (!single || mrbc_task_profiler_register(single) != 0) {
    printf("Single benchmark: task creation or registration failed\r\n");
    return;
  }
  mrbc_set_task_name(single, "single");
#else
  // Workload creation order is part of the experiment identity.
  mrbc_tcb *task0 = mrbc_create_task(bench_arithmetic, NULL);
  mrbc_tcb *task1 = mrbc_create_task(bench_control, NULL);
  mrbc_tcb *task2 = mrbc_create_task(bench_method, NULL);
  mrbc_tcb *task3 = mrbc_create_task(bench_yield, NULL);
  mrbc_tcb *task4 = mrbc_create_task(bench_preempt, NULL);

#if !MRBC_ENABLE_TASK_PROFILING && !MRBC_ENABLE_MEMORY_VALIDATION
  (void)task0; (void)task1; (void)task2; (void)task3; (void)task4;
#endif
#if MRBC_ENABLE_TASK_PROFILING
  if (task4 != NULL) {
      mrbc_set_task_name(task4, "preempt_test");
      mrbc_task_profiler_register(task4);
  }

  if (task3 != NULL) {
      mrbc_set_task_name(task3, "yield_test");
      mrbc_task_profiler_register(task3);
  }

  if (task0 != NULL) {
      mrbc_set_task_name(task0, "arithmetic");
      mrbc_task_profiler_register(task0);
  }

  if (task1 != NULL) {
      mrbc_set_task_name(task1, "control");
      mrbc_task_profiler_register(task1);
  }

  if (task2 != NULL) {
       mrbc_set_task_name(task2, "method");
       mrbc_task_profiler_register(task2);
   }

#endif /* MRBC_ENABLE_TASK_PROFILING */
#endif /* MRBC_BENCH_SINGLE */

#if MRBC_ENABLE_MEMORY_VALIDATION
  if (!task0 || !task1 || !task2 || !task3 || !task4) {
    printf("MEMORY VALIDATION RUN: INCOMPLETE (task creation)\r\n");
  } else {
    unsigned int failures = mrbc_memory_validation_run();
    printf("MEMORY VALIDATION RUN: COMPLETE failures=%u\r\n", failures);
  }
  fflush(stdout);
  return;
#elif OBS_ENABLED
#ifndef PROFILER_CUSTOM
  if (!task0 || !task1 || !task2 || !task3 || !task4) return;
  obs_bind(0, task0, bench_arithmetic);
  obs_bind(1, task1, bench_control);
  obs_bind(2, task2, bench_method);
  obs_bind(3, task3, bench_yield);
  obs_bind(4, task4, bench_preempt);
#endif
  obs_run();
#elif MRBC_PROFILE_MODE == PROFILE_OFF
#if defined(MRBC_EXPERIMENT_PAIR)
  if (task0 && task1 && task2 && task3 && task4) experiment_off();
#else
  (void)mrbc_run();
#endif
#elif PROFILE_ENABLED
  const void *tasks[] = {task0, task1, task2, task3, task4};
  profile_handle session = profile_application_prepare(tasks);
#if defined(MRBC_EXPERIMENT_QUALIFICATION)
  if (session && !experiment_setup()) {
    profile_release(session);
    return;
  }
#endif
  if (!session || !profile_begin(session)) {
    if (session) profile_release(session);
    return;
  }
#if defined(MRBC_EXPERIMENT_PAIR)
  int result = experiment_run();
#else
  int result = mrbc_run();
#endif
  if (profile_finish(session, result)) {
    /* A failed write leaves an incomplete attempt. Never retry or print a
       success line outside the serializer. */
#if defined(MRBC_EXPERIMENT_QUALIFICATION)
    experiment_disarm();
#endif
    bool emitted = profile_emit(session, profile_port_send, NULL);
    (void)profile_release(session);
#if defined(MRBC_EXPERIMENT_PAIR)
    if (emitted) experiment_result(profile.token, result);
#elif defined(MRBC_EXPERIMENT_QUALIFICATION)
    /* The independent report timer also needs releasing on sink failure. */
    experiment_report(emitted ? profile.token : NULL);
#else
    (void)emitted;
#endif
  }
#else
#if MRBC_ENABLE_MEMORY_REPORT
  mrbc_memory_report_start();
#endif

  // Clear provious profile data.
#if MRBC_ENABLE_OPCODE_COUNTING
  for (int i = 0; i < 256; i++) {
      mrbc_opcode_fetch_count[i] = 0;
  }
#endif

#if MRBC_ENABLE_OPCODE_CYCLE_PROFILING
    mrbc_opcode_cycle_profiler_reset();
#endif

  mrbc_profiler_init();
  mrbc_profiler_start();

  // 実行開始
  benchmark_status = mrbc_run();

  benchmark_cycles = mrbc_profiler_stop();
#if MRBC_ENABLE_TASK_PROFILING
  mrbc_task_profiler_report(benchmark_cycles);
#endif

#if MRBC_ENABLE_MEMORY_REPORT
  mrbc_memory_report_finish();
#endif

#if MRBC_BENCH_SINGLE
  /* Read the actual Ruby result outside the measured window. */
  mrbc_value *value = mrbc_get_global(mrbc_str_to_symid("$single_checksum"));
  if (value && mrbc_type(*value) == MRBC_TT_INTEGER) {
    long checksum = (long)mrbc_integer(*value);
    printf("Single checksum: %ld status=%d %s\r\n", checksum, benchmark_status,
           checksum == 27454 && benchmark_status == 0 ? "PASS" : "FAIL");
  } else {
    printf("Single checksum: missing status=%d FAIL\r\n", benchmark_status);
  }
#endif
  opcode_report(benchmark_cycles);
#endif /* MRBC_ENABLE_MEMORY_VALIDATION */
}


/*! オンボードLED ON/OFF メソッドの実装
*/

/*
static void c_led_write(mrbc_vm *vm, mrbc_value v[], int argc)
{
  int on_off = GET_INT_ARG(1);
  HAL_GPIO_WritePin( GPIOA, GPIO_PIN_5, on_off );
}
*/

/*! HAL（ダミー）
*/
int mrbc_hal_write(int fd, const void *buf, int nbytes)
{
  return 0;
}
int mrbc_hal_flush(int fd)
{
  return 0;
}
void mrbc_hal_abort(const char *s)
{
  (void)s;
  /* mruby/c allocation callers assume fatal exhaustion never returns. */
  Error_Handler();
  /* Fail closed even if the platform error handler is changed later. */
  __disable_irq();
  for (;;) {}
}
