#include "main.h"
#include "profiler.h"
#include "memory_report.h"
#include "../mrubyc_src/mrubyc.h"
#include "opcode_cycle_profiler.h"
#include "task_profiler.h"
#include "../mrubyc_src/profiler_config.h"


extern const uint8_t bench_arithmetic[];
extern const uint8_t bench_control[];
extern const uint8_t bench_method[];
extern const uint8_t bench_yield[];
extern const uint8_t bench_preempt[];

#if MRBC_ENABLE_OPCODE_COUNTING
extern volatile uint32_t mrbc_opcode_fetch_count[256];
#endif

volatile uint32_t benchmark_cycles = 0;
volatile int benchmark_status = 0;

// opcode_reporter
extern void opcode_report(uint32_t total_cycles);

/* mruby/c プログラムが使うワークメモリの確保 */
#define MRBC_MEMORY_SIZE (1024*30)
static uint8_t memory_pool[MRBC_MEMORY_SIZE];

/*! mruby/c プログラムの実行開始
*/
void start_mrubyc( void )
{
  mrbc_init(memory_pool, MRBC_MEMORY_SIZE);

  // ユーザ定義メソッドの登録
  //mrbc_define_method(0, 0, "led_write", c_led_write);
#if MRBC_ENABLE_TASK_PROFILING
  mrbc_task_profiler_init();
#endif

  // Register two tasks with different workloads.
  mrbc_tcb *task0 = mrbc_create_task(bench_arithmetic, NULL);
  mrbc_tcb *task1 = mrbc_create_task(bench_control, NULL);
  mrbc_tcb *task2 = mrbc_create_task(bench_method, NULL);
  mrbc_tcb *task3 = mrbc_create_task(bench_yield, NULL);
  mrbc_tcb *task4 = mrbc_create_task(bench_preempt, NULL);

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

  opcode_report(benchmark_cycles);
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
}
