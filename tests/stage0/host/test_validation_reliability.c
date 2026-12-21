#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <setjmp.h>
#include "mrubyc.h"
#include "memory_validation.h"
#define CHECK(x) do { if (!(x)) { fprintf(stderr,"FAIL line %d: %s\n",__LINE__,#x); exit(1); } } while (0)
static _Alignas(8) unsigned char pool[30720];
static jmp_buf fatal;
static int expect_fatal;
void Error_Handler(void) { if (expect_fatal) longjmp(fatal,1); abort(); }
void stage0_inject(unsigned live_delta, unsigned errors, unsigned failures);
void start_mrubyc(void);
extern volatile uint32_t benchmark_cycles;
extern volatile int benchmark_status;
int main(int argc, char **argv) {
    CHECK(argc==2);
    if (!strcmp(argv[1],"firmware")) {
        start_mrubyc();
        CHECK(benchmark_cycles==0 && benchmark_status==0);
    } else if (!strcmp(argv[1],"fatal")) {
        mrbc_init_alloc(pool,sizeof pool);
        CHECK(mrbc_raw_alloc(30000));
        expect_fatal=1;
        if (setjmp(fatal)==0) {
            (void)mrbc_memory_validation_run();
            CHECK(0 && "validator returned after exhaustion");
        }
        struct MRBC_ALLOC_EVENT_STATS e;
        mrbc_alloc_event_profile_get(&e); CHECK(e.failures==1);
        puts("PASS: fatal handler reached without validator return");
    } else {
        mrbc_init_alloc(pool,sizeof pool);
        if (!strcmp(argv[1],"mismatch")) stage0_inject(4,0,0);
        else if (!strcmp(argv[1],"prior-error")) stage0_inject(0,1,0);
        else if (!strcmp(argv[1],"prior-oom")) stage0_inject(0,0,1);
        else CHECK(0);
        struct MRBC_ALLOC_EVENT_STATS before,after;
        mrbc_alloc_event_profile_get(&before);
        unsigned n=mrbc_memory_validation_run();
        CHECK(n==(!strcmp(argv[1],"prior-oom")?1:2));
        mrbc_alloc_event_profile_get(&after);
        CHECK(!memcmp(&before,&after,sizeof before));
        CHECK(mrbc_alloc_calculate_live_usable_bytes()==0);
        printf("PASS: negative return=%u; baseline unchanged\n",n);
    }
    return 0;
}
