#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "alloc.h"

static _Alignas(8) unsigned char pool[30720];
static struct MRBC_ALLOC_STATISTICS baseline;
static unsigned live, peak, allocs, frees, resizes, requested;
static const char *scenario;
void Error_Handler(void) { fprintf(stderr,"Unexpected fatal error: %s\n",scenario); abort(); }
#define CHECK(x) do { if (!(x)) { fprintf(stderr,"FAIL %s:%d: %s\n",scenario,__LINE__,#x); exit(1); } } while (0)
static struct MRBC_ALLOC_STATISTICS physical(void) {
    struct MRBC_ALLOC_STATISTICS s; mrbc_alloc_statistics(&s); return s;
}
static void verify(void) {
    struct MRBC_ALLOC_STATISTICS s=physical();
    CHECK(s.total==sizeof pool);
    CHECK(s.used+s.free==baseline.used+baseline.free);
    CHECK(mrbc_alloc_calculate_live_usable_bytes()==live);
#if MRBC_ENABLE_ALLOC_EVENT_PROFILING
    struct MRBC_ALLOC_EVENT_STATS e; mrbc_alloc_event_profile_get(&e);
    CHECK(e.live_usable_bytes==live); CHECK(e.peak_usable_bytes==peak);
    CHECK(e.allocations==allocs); CHECK(e.frees==frees); CHECK(e.reallocations==resizes);
    CHECK(e.successful_requested_bytes==requested); CHECK(e.failures==0); CHECK(e.accounting_errors==0);
#endif
}
static void add(unsigned n) { live+=n; if(live>peak) peak=live; }
static void reset(void) {
    mrbc_init_alloc(pool,sizeof pool); baseline=physical();
    live=peak=allocs=frees=resizes=requested=0; verify();
}
static void *take(unsigned n, unsigned char pattern) {
    void *p=mrbc_raw_alloc(n); CHECK(p!=NULL); unsigned u=mrbc_alloc_usable_size(p);
    CHECK(u>=n); memset(p,pattern,u); add(u); ++allocs; requested+=n; verify(); return p;
}
static void pattern(void *p,unsigned n,unsigned char v) {
    for(unsigned i=0;i<n;i++) CHECK(((unsigned char*)p)[i]==v);
}
static void drop(void *p) { live-=mrbc_alloc_usable_size(p); ++frees; mrbc_raw_free(p); verify(); }
static void empty(void) {
    struct MRBC_ALLOC_STATISTICS s=physical(); CHECK(live==0); CHECK(s.free==baseline.free);
    CHECK(s.used==baseline.used); CHECK(s.fragmentation==baseline.fragmentation); verify();
}
static void adjacent(void *a,void *b) {
    /* Consecutive fresh-pool blocks: payload gap is one small used header. */
    uintptr_t end=(uintptr_t)a+mrbc_alloc_usable_size(a);
    CHECK((uintptr_t)b>end); CHECK((uintptr_t)b-end<=8);
}
static void permanent(void) {
    unsigned sizes[]={63,96,127}; void *p[3];
    for(unsigned i=0;i<3;i++) {
        unsigned n=sizes[i], rounded=(n+3)&~3u; unsigned before=physical().free;
        p[i]=mrbc_raw_alloc_no_free(n); CHECK(p[i]!=NULL);
        CHECK(before-physical().free==rounded); add(rounded); ++allocs; requested+=n;
        memset(p[i],0x41+i,n); verify();
        for(unsigned j=0;j<=i;j++) pattern(p[j],sizes[j],0x41+j);
    }
    void *q=take(128,0x77); drop(q); CHECK(live==288);
    for(unsigned i=0;i<3;i++) pattern(p[i],sizes[i],0x41+i);
}
static void growth(void) {
    void *a=take(128,0x51), *b=take(512,0x52), *guard=take(128,0x53);
    adjacent(a,b); adjacent(b,guard); unsigned old=mrbc_alloc_usable_size(a);
    drop(b); uintptr_t address=(uintptr_t)a;
    void *p=mrbc_raw_realloc(a,384); CHECK((uintptr_t)p==address);
    unsigned u=mrbc_alloc_usable_size(p); CHECK(u>=384 && u>old);
    add(u-old); ++resizes; requested+=384; verify(); pattern(p,old,0x51); pattern(guard,128,0x53);
    drop(p); drop(guard); empty();
}
static void moving(void) {
    void *a=take(128,0x61), *guard=take(128,0x62); adjacent(a,guard);
    unsigned old=mrbc_alloc_usable_size(a); uintptr_t address=(uintptr_t)a;
    void *p=mrbc_raw_realloc(a,512); CHECK(p && (uintptr_t)p!=address);
    unsigned u=mrbc_alloc_usable_size(p); CHECK(u>=512); add(u); live-=old;
    ++allocs; ++frees; ++resizes; requested+=512; verify();
    pattern(p,old,0x61); pattern(guard,128,0x62); drop(p); drop(guard); empty();
}
static void coalesce(void) {
    void *a=take(128,1), *b=take(128,2), *c=take(128,3), *g=take(128,4);
    adjacent(a,b); adjacent(b,c); adjacent(c,g); uintptr_t address=(uintptr_t)a;
    drop(a); drop(c); unsigned transitions=physical().fragmentation; drop(b);
    CHECK(physical().fragmentation+2==transitions);
    void *p=take(320,5); CHECK((uintptr_t)p==address); pattern(g,128,4);
    drop(p); drop(g); empty();
}
static void fragmented(void) {
    void *p[8]; uintptr_t holes[4]; for(unsigned i=0;i<8;i++) { p[i]=take(256,0x30+i); if(i) adjacent(p[i-1],p[i]); }
    unsigned before=physical().fragmentation;
    for(unsigned i=0;i<8;i+=2) { holes[i/2]=(uintptr_t)p[i]; drop(p[i]); }
    CHECK(physical().fragmentation>before);
    void *q[4]; for(unsigned i=0;i<4;i++) {
        q[i]=take(256,0x70+i); int found=0;
        for(unsigned j=0;j<8;j+=2) if((uintptr_t)q[i]==holes[j/2]) found=1;
        CHECK(found); for(unsigned j=0;j<i;j++) CHECK(q[i]!=q[j]);
        for(unsigned j=1;j<8;j+=2) pattern(p[j],256,0x30+j);
    }
    for(unsigned i=0;i<4;i++) { pattern(q[i],256,0x70+i); drop(q[i]); }
    for(unsigned i=1;i<8;i+=2) drop(p[i]); empty();
}
static void reinitialize(void) {
    permanent(); (void)take(512,0x99); CHECK(live>0 && peak>0);
    struct MRBC_ALLOC_STATISTICS initial=baseline;
    mrbc_cleanup_alloc(); reset(); CHECK(baseline.free==initial.free && baseline.used==initial.used);
    void *p=take(128,0x42); drop(p); empty();
}
int main(void) {
    struct { const char *name; void (*run)(void); } cases[]={
        {"permanent",permanent},{"in-place growth",growth},{"moving realloc",moving},
        {"coalescing",coalesce},{"reinitialization",reinitialize},{"fragmented layout",fragmented}};
    for(unsigned i=0;i<sizeof cases/sizeof cases[0];i++) {
        scenario=cases[i].name; reset(); cases[i].run(); mrbc_cleanup_alloc(); printf("PASS: %s\n",scenario);
    }
    return 0;
}
