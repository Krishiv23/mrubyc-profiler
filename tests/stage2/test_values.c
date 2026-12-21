/* Known increments through the production hooks and the real allocator.
 * The oracle is independent Python, with no access to firmware structs. */
#include "port.h"
#include "profile_hooks.h"
#include "mrubyc.h"
#include <string.h>

static _Alignas(8) uint8_t pool[30720];
static int a,b;
static const uint32_t origin = UINT32_MAX-8;

static void at(uint32_t n) { ticks=origin+n; }
static void state(int *owner, uint32_t n, uint8_t s)
{
    at(n);
    profile_transition(owner,s,0,PROF_MOVE,0,0);
}
void Error_Handler(void) { abort(); }

static bool emit(void *arg,const char *s,unsigned n)
{
    CHECK(!mask && profile.phase==PROFILE_EMITTING && releases==1);
    return n<=160 && fwrite(s,1,n,arg)==n;
}

int main(void)
{
    mrbc_init_alloc(pool,sizeof pool);
    void *original=mrbc_raw_alloc(120);
    at(0);
    profile_handle h=profile_prepare("eee00000000000000000000000000001",127,PROFILE_BOUNDED);
    CHECK(h && profile_begin(h));
    profile_register(&a,TASKSTATE_READY,0);
    profile_request(&a,PROF_SLICE);  /* no active owner */
    state(&a,3,TASKSTATE_RUNNING);
    at(4); profile_enter(&a);
    at(5); profile_request(&a,PROF_YIELD);
    at(6); profile_request(&a,PROF_YIELD);
    at(7); profile_request(&a,PROF_PREEMPT);
    at(8); profile_transition(&a,TASKSTATE_WAITING,TASKREASON_SLEEP,PROF_SLEEP,UINT32_MAX-2,1);
    at(10); profile_leave(&a,0);
    profile_idle(true);
    at(13); profile_transition(&a,TASKSTATE_READY,0,PROF_TIMER,4,1);
    at(14); profile_idle(false);
    state(&a,15,TASKSTATE_RUNNING);
    at(16); profile_enter(&a);
    at(17); profile_request(&a,PROF_SLICE);
    CHECK(mrbc_raw_realloc(original,160)==original);
    void *guard=mrbc_raw_alloc(96);
    void *moved=mrbc_raw_realloc(original,512);
    CHECK(moved && moved!=original);
    CHECK(mrbc_raw_alloc_no_free(63));
    mrbc_raw_free(guard);
    at(21); profile_leave(&a,1);
    state(&a,22,TASKSTATE_DORMANT);
    state(&a,24,TASKSTATE_READY);
    state(&a,27,TASKSTATE_SUSPENDED);
    state(&a,30,TASKSTATE_READY);
    state(&a,35,TASKSTATE_RUNNING);
    at(36); profile_enter(&a);
    at(40); profile_leave(&a,2);
    state(&a,41,TASKSTATE_DORMANT);
    at(42); profile_register(&b,TASKSTATE_READY,0);
    state(&b,44,TASKSTATE_RUNNING);
    at(45); profile_enter(&b);
    at(49); profile_leave(&b,1);
    state(&b,50,TASKSTATE_DORMANT);
    at(52); profile_retire(&b);
    at(53); CHECK(profile_finish(h,2));
    const struct profile_data before=*profile_snapshot(h);
    FILE *out=fopen("values.raw","wbx");
    CHECK(out && profile_emit(h,emit,out) && !fclose(out));
    CHECK(!memcmp(&before,&profile.data,sizeof before) && profile_release(h));
    puts("PASS closed and serialized real allocator and injected event sequence");
}
