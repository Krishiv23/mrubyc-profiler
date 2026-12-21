/* Counterfactual for native link layout. One binary, one instrumentation toggle. */
#define __wrap_mrbc_vm_run profile_dispatch
#include "../legacy.c"
#undef __wrap_mrbc_vm_run

#define CHECK(x) do { if (!(x)) { fprintf(stderr,"bad observation at %d\n",__LINE__); exit(3); } } while (0)
static int measuring,enabled;
static unsigned outer_calls;
static mrbc_tcb *tasks[5];
static char order[32];
int __wrap_mrbc_vm_run(mrbc_vm *vm) {
    if (!measuring) return __real_mrbc_vm_run(vm);
    unsigned index=0;
    while (index<5 && vm!=&tasks[index]->vm) index++;
    CHECK(index<5 && outer_calls < sizeof(order)-1);
    order[outer_calls++]=(char)('A'+index);
    return enabled ? profile_dispatch(vm) : __real_mrbc_vm_run(vm);
}
static uint64_t now(void) {
    struct timespec t;
    CHECK(!clock_gettime(CLOCK_THREAD_CPUTIME_ID,&t));
    return 1000000000ULL*t.tv_sec+t.tv_nsec;
}
void Error_Handler(void) { abort(); }
extern const uint8_t bench_arithmetic[],bench_control[],bench_method[],bench_yield[],bench_preempt[];
static _Alignas(8) uint8_t pool[30720];
int main(int argc,char **argv) {
    CHECK(argc==2 && (!strcmp(argv[1],"0") || !strcmp(argv[1],"1")));
    enabled=argv[1][0]-'0';
    const uint8_t *code[]={bench_arithmetic,bench_control,bench_method,bench_yield,bench_preempt};
    const char *names[]={"arithmetic","control","method","yield_test","preempt_test"};
    unsigned reg[]={4,3,0,1,2};
    mrbc_init(pool,sizeof(pool));
    for (unsigned i=0;i<5;i++) {
        tasks[i]=mrbc_create_task(code[i],NULL);
        CHECK(tasks[i]);
        mrbc_set_task_name(tasks[i],names[i]);
    }
    mrbc_task_profiler_init();
    for (unsigned i=0;i<5;i++) CHECK(mrbc_task_profiler_register(tasks[reg[i]])==(int)i);
    unsigned start=mrbc_alloc_calculate_live_usable_bytes();
    measuring=1;
    uint64_t t=now();
    int result=mrbc_run();
    uint64_t dt=now()-t;
    measuring=0;
    unsigned done=0,entries=legacy_result(&done);
    CHECK(!result && outer_calls==20 && entries==(enabled ? 20u:0u) && done==(enabled ? 5u:0u));
    for (unsigned i=0;i<5;i++) CHECK(tasks[i]->state==TASKSTATE_DORMANT);
    printf("%llu %u %u %s %u %u\n",(unsigned long long)dt,start,
           mrbc_alloc_calculate_live_usable_bytes(),order,entries,done);
    return 0;
}
