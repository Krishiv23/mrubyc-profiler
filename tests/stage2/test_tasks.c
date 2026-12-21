#include "port.h"
#include "profile_hooks.h"
#include "mrubyc.h"

extern uint32_t interrupts;
static unsigned id, tasks[10];
static profile_handle begin(void)
{
    char token[33];
    snprintf(token,sizeof token,"%032x",++id);
    profile_handle h = profile_prepare(token,3,PROFILE_BOUNDED);
    CHECK(h && profile_begin(h));
    ticks += 3;
    return h;
}
static void call(unsigned n, unsigned duration, int outcome)
{
    profile_enter(tasks+n);
    ticks += duration;
    profile_leave(tasks+n,outcome);
}
int main(void)
{
    struct profile_data *d = &profile.data;
    struct vm_record *vm = &d->vm;
    interrupts=2;
    profile_handle h = begin();
    CHECK(!interrupts);
    profile_register(tasks,TASKSTATE_READY,0);
    profile_register(tasks+1,TASKSTATE_READY,0);
    call(0,4,0);
    call(0,8,1);
    call(1,0,2);
    call(9,3,0);
    call(0,5,1);
    CHECK(vm->dispatches==5 && vm->unmatched==1 && vm->pairs==2 && vm->changes==1);
    CHECK(d->task[0].calls==3 && d->task[0].cycles==17 && d->task[0].completed==2);
    CHECK(d->task[1].exceptions==1 && d->task[1].cycles==0);
    profile_retire(tasks);
    profile_register(tasks,TASKSTATE_DORMANT,0);
    call(0,2,7);
    CHECK(d->count==3 && !d->task[0].tcb && d->task[2].calls==1 && vm->changes==2);
    CHECK(d->task[2].errors==BAD_OUTCOME);
    CHECK(profile_finish(h,2) && !vm->errors && !d->loss && profile_release(h));
    puts("PASS repeated, changed, unmatched, reused, zero and exceptional calls");
    h = begin();
    for (unsigned n=0;n<10;n++) profile_register(tasks+n,TASKSTATE_READY,0);
    CHECK(d->loss==2 && d->count==8 && d->task[0].tcb==tasks && d->task[7].tcb==tasks+7);
    call(8,3,1);
    profile_enter(tasks);
    ticks+=8;
    CHECK(profile_finish(h,0));
    CHECK(vm->unmatched==1 && vm->dispatches==2 && d->loss==3 && d->task[0].cycles==8 &&
          d->task[0].errors==CUT_CALL && d->task[0].completed==0);
    profile_register(tasks,TASKSTATE_READY,0);
    CHECK(d->loss==3 && profile_release(h));
    puts("PASS capacity and clipped call");
    h = begin();
    profile_register(tasks,0,0);
    profile_register(tasks,0,0);
    CHECK(d->loss==1 && d->count==1 && vm->errors==BAD_ORDER);
    profile_enter(tasks);
    profile_enter(tasks+1);
    profile_leave(tasks+1,1);
    CHECK(d->loss==3);
    CHECK(profile_finish(h,0) && profile_release(h));
    h = begin();
    mask=1;
    profile_register(tasks,0,0);
    d->task[0].calls = vm->dispatches = d->loss = UINT32_MAX;
    d->task[0].cycles = UINT64_MAX-2;
    call(0,3,1);
    CHECK(mask && vm->errors==BAD_DISPATCHES && d->task[0].cycles==UINT64_MAX);
    CHECK(d->task[0].errors==(BAD_CYCLES|BAD_CALLS) && d->task[0].calls==UINT32_MAX);
    profile_lost();
    CHECK(d->loss_overflow && d->loss==UINT32_MAX);
    profile_invalidate(TB_GAP);
    call(0,5,1);
    CHECK(d->task[0].completed==2 && profile_finish(h,0) && d->clock.state==TB_GAP);
    CHECK(profile_release(h) && mask);
    puts("PASS order loss, saturation, mask and independent counts");
}
