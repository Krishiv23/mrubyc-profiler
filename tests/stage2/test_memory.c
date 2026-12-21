#include "port.h"
#include "profile_hooks.h"
#include <setjmp.h>
#include <string.h>
/* Same allocator object code. Private geometry is visible only in this fixture. */
#include "alloc.c"
static _Alignas(8) unsigned char pool[4096], other[4096];
static jmp_buf fault;
static bool armed;
void Error_Handler(void)
{
    if (!armed) abort();
    longjmp(fault,1);
}
static struct pool_record *const m = &profile.data.memory;
static unsigned sequence;
static profile_handle h;

static void begin(void)
{
    char token[33];
    snprintf(token,sizeof token,"%032x",++sequence);
    h=profile_prepare(token,99,PROFILE_BOUNDED);
    CHECK(h && profile_begin(h));
}
static void init(void) { mrbc_init_alloc(pool,sizeof pool); begin(); }
static void done(void)
{
    CHECK(profile_finish(h,0) && m->close_valid && !m->errors && !m->overflow);
    CHECK(m->close.live==m->live && profile_release(h));
}
static void check_walk(void)
{
    struct pool_snapshot s;
    struct MRBC_ALLOC_STATISTICS stats;
    mrbc_alloc_statistics(&stats);
    CHECK(profile_walk(&s));
    CHECK(stats.used==s.occupied && stats.free==s.free_bytes+s.holes*m->header);
    CHECK(s.occupied + stats.free == m->arena && stats.fragmentation==s.edges);
    CHECK(s.live==mrbc_alloc_calculate_live_usable_bytes() && m->live==s.live);
    CHECK(m->peak>=s.live && !m->errors && !mask);
}

static void resizing(void)
{
    mrbc_init_alloc(pool,sizeof pool);
    void *p = mrbc_raw_alloc(120);
    begin();
    CHECK(m->open.live==mrbc_alloc_usable_size(p) && m->peak==m->open.live && !m->created);
    CHECK(mrbc_raw_realloc(p,384)==p && m->requested==384);
    CHECK(mrbc_raw_realloc(p,64)==p);
    CHECK(mrbc_raw_realloc(p,63)==p);
    check_walk();
    void *guard=mrbc_raw_calloc(3,40);
    unsigned before=m->live;
    void *moved=mrbc_raw_realloc(p,512);
    CHECK(moved!=p && m->peak==before+mrbc_alloc_usable_size(moved));
    CHECK(m->created==2 && m->freed==1 && m->resizes==4);
    CHECK(m->requested==384+64+63+120+512);
    mrbc_raw_free(NULL);
    mrbc_raw_free(guard);
    CHECK(!mrbc_raw_realloc(moved,0));
    CHECK(!m->live && m->freed==3 && m->resizes==5);
    void *q=mrbc_raw_realloc(NULL,80);
    CHECK(q && m->resizes==6 && m->created==3);
    check_walk();
    done();
    begin();
    CHECK(!m->created && !m->requested && m->peak==mrbc_alloc_usable_size(q));
    mrbc_raw_free(q);
    done();
    puts("PASS preexisting live, in-place growth, shrink, unchanged, moving peak, null/zero, repeated reset");
}

static void topology(void)
{
    init();
    CHECK(m->open.holes==1 && m->open.edges==1 && m->open.largest==m->open.free_bytes);
    CHECK(mrbc_raw_alloc_no_free(63) && mrbc_raw_alloc_no_free(23));
    CHECK(m->created==2 && m->requested==86 && m->live==88);
    void *a=mrbc_raw_alloc(80), *b=mrbc_raw_alloc(120), *c=mrbc_raw_alloc(108);
    mrbc_raw_free(b);
    /* A, hole B, C, free remainder, permanent used tail. */
    struct pool_snapshot s;
    CHECK(profile_walk(&s));
    printf("holes=%u transitions=%u free=%u largest=%u\n",s.holes,s.edges,s.free_bytes,s.largest);
    CHECK(profile_walk(&s) && s.holes==2 && s.edges==4 && s.largest==s.free_bytes-120);
    check_walk();
    mrbc_raw_free(a);
    mrbc_raw_free(c);
    CHECK(m->live==88);
    check_walk();
    done();
    init();
    a=mrbc_raw_alloc(120);
    CHECK(profile_walk(&s) && mrbc_raw_alloc(s.largest));
    mrbc_raw_free(a);
    CHECK(mrbc_raw_alloc_no_free(48));
    CHECK(m->created==3 && m->requested==120+s.largest+48);
    check_walk();
    done();
    puts("PASS permanent extension and fallback, holes, transitions, coalescing and payload totals");
}

static void terminal(bool moving)
{
    init();
    unsigned exact = m->open.largest;
    void *original = mrbc_raw_alloc(exact);
    memset(original,0x5a,exact);
    CHECK(!m->failures && m->created==1 && m->live==exact);
    check_walk();
    done();
    CHECK(!m->close.free_bytes && !m->close.holes && !m->close.edges && !m->close.largest);
    init();
    if (moving) {
        original = mrbc_raw_alloc(120);
        memset(original,0x5a,120);
        CHECK(mrbc_raw_alloc(120));
    }
    unsigned before=m->live;
    armed=true;
    if (!setjmp(fault)) {
        if (moving) (void)mrbc_raw_realloc(original,exact);
        else (void)mrbc_raw_alloc(exact+1);
        CHECK(0);
    }
    armed=false;
    CHECK(m->failures==1 && m->live==before && m->resizes==(unsigned)moving);
    if (moving) CHECK(((unsigned char *)original)[119]==0x5a);
    check_walk();
    /* Only the substituted host fatal handler can resume for inspection. */
    done();
    printf("PASS exact fit %u, %s fatal and preserved accounting\n",exact,moving?"moving":"plus-one");
}

static void invalid(void)
{
    init();
    mrbc_init_alloc(other,sizeof other);
    CHECK(profile_finish(h,0) && m->changed && !m->close_valid && m->errors==1);
    CHECK(profile_release(h));
    init();
    profile_commit(PROF_FREE,0,8,0);
    CHECK(m->errors==1 && !m->live);
    m->requested=UINT64_MAX-1;
    m->created=UINT32_MAX;
    CHECK(mrbc_raw_alloc(20));
    CHECK(m->requested==UINT64_MAX && m->overflow==(BAD_TRAFFIC|BAD_CREATED));
    CHECK(profile_finish(h,0) && m->close_valid && profile_release(h));
    init();
    m->live++;
    CHECK(profile_finish(h,0) && m->errors==1 && m->close_valid && profile_release(h));
    init();
    struct pool_snapshot s;
    USED_BLOCK *first=BPOOL_TOP(memory_pool);
    unsigned extent=first->size;
    first->size=2;
    CHECK(!profile_walk(&s));
    first->size=sizeof pool | 2u;
    CHECK(!profile_walk(&s));
    first->size=extent;
    memory_pool->size+=16;
    CHECK(!profile_walk(&s));
    CHECK(profile_finish(h,0) && !m->close_valid && m->errors==1 && profile_release(h));
    puts("PASS pool replacement, saturation, underflow, reconciliation and malformed geometry");
}

int main(void)
{
    resizing();
    topology();
    terminal(false);
    terminal(true);
    invalid();
}
