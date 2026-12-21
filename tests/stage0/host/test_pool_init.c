#include <setjmp.h>
#include <stdio.h>
#include <stdlib.h>
#include "alloc.c"  // Inspect private representation only in this test translation unit.

#define CHECK(x) do { if (!(x)) { fprintf(stderr,"FAIL %d: %s\n",__LINE__,#x); exit(1); } } while (0)
static jmp_buf failure;
static int armed;
static _Alignas(MEMORY_POOL) unsigned char small[256], arena[30736], active[2048];
static unsigned char snapshot[sizeof active];

void Error_Handler(void) {
    if (!armed) abort();
    longjmp(failure, 1);
}

static void reject(void *ptr, unsigned size) {
    MEMORY_POOL *saved = memory_pool;
    memcpy(snapshot, active, sizeof active);
#if MRBC_ENABLE_ALLOC_EVENT_PROFILING
    struct MRBC_ALLOC_EVENT_STATS before = alloc_event_stats;
#endif
    armed = 1;
    if (setjmp(failure) == 0) {
        mrbc_init_alloc(ptr, size);
        CHECK(0);
    }
    armed = 0;
    CHECK(memory_pool == saved && !memcmp(snapshot, active, sizeof active));
    for (unsigned i=0; i<sizeof small; ++i) CHECK(small[i]==0xad);
    for (unsigned i=0; i<sizeof arena; ++i) CHECK(arena[i]==0xad);
#if MRBC_ENABLE_ALLOC_EVENT_PROFILING
    CHECK(!memcmp(&before, &alloc_event_stats, sizeof before));
#endif
    printf("PASS rejected %u\n",size);
}

int main(void) {
    const unsigned sentinel = (sizeof(USED_BLOCK)+3)/4*4;
    const unsigned minimum = sizeof(MEMORY_POOL)+sentinel+MRBC_MIN_MEMORY_BLOCK_SIZE;
    printf("header=%zu free=%zu sentinel=%u alignment=%zu minimum=%u\n",
           sizeof(MEMORY_POOL),sizeof(FREE_BLOCK),sentinel,_Alignof(MEMORY_POOL),minimum);
    memset(small,0xad,sizeof small);
    memset(arena,0xad,sizeof arena);
    reject(small,sizeof small);
    mrbc_init_alloc(active,sizeof active);
    CHECK(mrbc_raw_alloc(1));
    reject(NULL,30720);
    reject(arena,0);
    reject(arena,sizeof(MEMORY_POOL));
    reject(arena,sizeof(MEMORY_POOL)+sentinel);
    reject(arena,minimum-4);
    reject(arena,minimum-1);
    reject(arena+1,minimum);
    if (_Alignof(MEMORY_POOL)>4) reject(arena+4,minimum);
    reject(active,minimum-1);
    mrbc_cleanup_alloc();
    const unsigned sizes[]={minimum,minimum+1,minimum+3,minimum+4,30720,minimum};
    for (unsigned i=0;i<sizeof sizes/sizeof sizes[0];++i) {
        unsigned bytes=sizes[i]&~3u;
        memset(arena,0xad,sizeof arena);
        mrbc_init_alloc(arena,sizes[i]);
        struct MRBC_ALLOC_STATISTICS stats;
        mrbc_alloc_statistics(&stats);
        CHECK(stats.total==bytes && stats.used==sentinel);
        CHECK(stats.free==bytes-sizeof(MEMORY_POOL)-sentinel);
        void *p=mrbc_raw_alloc(1);
        CHECK(p);
        mrbc_raw_free(p);
        mrbc_alloc_statistics(&stats);
        CHECK(stats.used==sentinel);
        mrbc_cleanup_alloc();
        CHECK(!memory_pool);
        for (unsigned j=bytes;j<sizeof arena;++j) CHECK(arena[j]==0xad);
        printf("PASS valid %u\n",sizes[i]);
    }
}
