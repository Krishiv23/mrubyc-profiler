#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "mrubyc.h"
#include "memory_validation.h"
static _Alignas(8) unsigned char pool[30720];
#define CHECK(x) do { if (!(x)) { fprintf(stderr,"FAIL line %d: %s\n",__LINE__,#x); exit(1); } } while (0)
void Error_Handler(void) { abort(); }
extern const uint8_t bench_arithmetic[], bench_control[], bench_method[], bench_yield[], bench_preempt[];
static unsigned capacity;
static void checkpoint(const char *name) {
    struct MRBC_ALLOC_EVENT_STATS e;
    struct MRBC_ALLOC_STATISTICS p;
    mrbc_alloc_event_profile_get(&e);
    mrbc_alloc_statistics(&p);
    unsigned walk=mrbc_alloc_calculate_live_usable_bytes();
    printf("%s: event=%u walk=%u peak=%u alloc=%u free=%u errors=%u\n",name,e.live_usable_bytes,walk,e.peak_usable_bytes,e.allocations,e.frees,e.accounting_errors);
    CHECK(e.live_usable_bytes==walk); CHECK(e.peak_usable_bytes>=walk);
    CHECK(e.failures==0 && e.accounting_errors==0);
    CHECK(p.total==sizeof pool && p.used+p.free==capacity && walk<=p.used);
}
int main(int argc,char **argv) {
    CHECK(argc==2);
    mrbc_init_alloc(pool,sizeof pool);
    struct MRBC_ALLOC_STATISTICS p; mrbc_alloc_statistics(&p); capacity=p.used+p.free;
    checkpoint("fresh");
    if (!strcmp(argv[1],"components")) {
        mrbc_init_global(); checkpoint("globals");
        mrbc_init_class(); checkpoint("classes and mrblib");
        unsigned before=mrbc_alloc_calculate_live_usable_bytes();
        mrbc_value sym=mrbc_symbol_new(NULL,"stage0_unique_symbol");
        CHECK(!strcmp(mrbc_symbol_cstr(&sym),"stage0_unique_symbol")); checkpoint("dynamic symbol"); CHECK(mrbc_alloc_calculate_live_usable_bytes()>before);
        before=mrbc_alloc_calculate_live_usable_bytes();
        mrbc_vm *vm=mrbc_vm_open(NULL); CHECK(vm); checkpoint("VM open");
        mrbc_vm_close(vm); checkpoint("VM close"); CHECK(mrbc_alloc_calculate_live_usable_bytes()==before);
    } else {
        CHECK(!strcmp(argv[1],"runtime"));
        mrbc_init(pool,sizeof pool); checkpoint("mrbc_init");
        const uint8_t *codes[]={bench_arithmetic,bench_control,bench_method,bench_yield,bench_preempt};
        const char *names[]={"arithmetic","control","method","yield","preempt"};
        for(unsigned i=0;i<5;i++) { CHECK(mrbc_create_task(codes[i],NULL)); checkpoint(names[i]); }
        CHECK(mrbc_memory_validation_run()==0); checkpoint("after validator");
    }
    puts("PASS: runtime accounting"); return 0;
}
