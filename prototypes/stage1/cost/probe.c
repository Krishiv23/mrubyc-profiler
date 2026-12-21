/* Host only. No tick source, no device register I/O, no access to firmware images. */
#include <stdio.h>
#include <time.h>
#include <stdlib.h>
#include <stdint.h>
#include "mrubyc.h"
#include "task_profiler.h"
#include "timebase.h"

#define CHECK(x) do { if (!(x)) { fprintf(stderr, "unexpected result at %d\n",__LINE__); exit(2); } } while (0)
extern unsigned legacy_result(unsigned *);
void Error_Handler(void) { abort(); }

static uint64_t ns(clockid_t clock) {
    struct timespec t;
    CHECK(!clock_gettime(clock,&t));
    return 1000000000ULL * t.tv_sec + t.tv_nsec;
}

#if MICRO
/* A dummy callee in a separate TU provides the same external call in both cases. */
extern unsigned calls;
static volatile uint32_t masked;
uint32_t tb_lock(void) { uint32_t old = masked; masked=1; return old; }
void tb_unlock(uint32_t saved) { masked=saved; }
observation tb_observe(void) {
    return (observation){ (uint32_t)ns(CLOCK_MONOTONIC), 1000000000u, TB_OK };
}
int main(int argc,char **argv) {
    const unsigned count=100000;
    CHECK(argc == 2);
    int which=atoi(argv[1]);
    mrbc_tcb *tasks[5];
#if MRBC_ENABLE_TASK_PROFILING
    mrbc_task_profiler_init();
#endif
    for (unsigned i=0;i<5;i++) {
        tasks[i] = calloc(1,sizeof(mrbc_tcb));
        CHECK(tasks[i]);
        tasks[i]->state=TASKSTATE_RUNNING;
#if MRBC_ENABLE_TASK_PROFILING
        CHECK(mrbc_task_profiler_register(tasks[i]) == (int)i);
#endif
    }
    timebase session={0};
    if (which==2) CHECK(tb_begin(&session,1000000000u,1000000000u)==TB_OK);
    uint64_t t0 = ns(CLOCK_THREAD_CPUTIME_ID), out=0;
    if (which==0) {
        for (unsigned i=0;i<count;i++) CHECK(mrbc_vm_run(&tasks[i%5]->vm)==0);
    } else if (which==1) {
        for (unsigned i=0;i<count;i++) out=tb_observe().low;
    } else {
        CHECK(which==2);
        for (unsigned i=0;i<count;i++) CHECK(tb_read(&session,&out)==TB_OK);
    }
    uint64_t dt=ns(CLOCK_THREAD_CPUTIME_ID)-t0;
    CHECK(calls == (which==0 ? count : 0));
    if (which==2) CHECK(out && out<1000000000 && !masked);
#if MRBC_ENABLE_TASK_PROFILING
    unsigned done;
    CHECK(legacy_result(&done)==calls && !done);
#endif
    printf("%llu %u\n", (unsigned long long)dt,count);
    for (unsigned i=0;i<5;i++) free(tasks[i]);
    return 0;
}
#else
extern const uint8_t bench_arithmetic[], bench_control[], bench_method[], bench_yield[], bench_preempt[];
static _Alignas(8) uint8_t pool[30720];
int main(void) {
    const uint8_t *code[]={bench_arithmetic,bench_control,bench_method,bench_yield,bench_preempt};
    const char *names[]={"arithmetic","control","method","yield_test","preempt_test"};
    mrbc_tcb *tasks[5];
    mrbc_init(pool,sizeof(pool));
    for (unsigned i=0;i<5;i++) {
        tasks[i]=mrbc_create_task(code[i],NULL);
        CHECK(tasks[i]);
        mrbc_set_task_name(tasks[i],names[i]);
    }
#if MRBC_ENABLE_TASK_PROFILING
    mrbc_task_profiler_init();
    const unsigned order[]={4,3,0,1,2};
    for (unsigned i=0;i<5;i++) CHECK(mrbc_task_profiler_register(tasks[order[i]])==(int)i);
#endif
    unsigned initial=mrbc_alloc_calculate_live_usable_bytes();
    uint64_t t0=ns(CLOCK_THREAD_CPUTIME_ID);
    int status=mrbc_run();
    uint64_t dt=ns(CLOCK_THREAD_CPUTIME_ID)-t0;
    CHECK(status==0);
    for (unsigned i=0;i<5;i++) CHECK(tasks[i]->state==TASKSTATE_DORMANT);
    unsigned done=0, dispatches=0;
#if MRBC_ENABLE_TASK_PROFILING
    dispatches=legacy_result(&done);
    CHECK(done==5 && dispatches>=done);
#endif
    printf("%llu %u %u %u %u\n",(unsigned long long)dt,initial,
           mrbc_alloc_calculate_live_usable_bytes(),dispatches,done);
    return 0;
}
#endif
