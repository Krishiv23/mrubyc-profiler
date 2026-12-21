#include "port.h"
#include "profile_hooks.h"
#include "mrubyc.h"

static int one, two;
static void move(uint32_t at, int state)
{
    ticks=at;
    profile_transition(&one,state,0,PROF_MOVE,0,0);
}
int main(void)
{
    profile_handle h = profile_prepare(TOKEN,31,PROFILE_BOUNDED);
    CHECK(h && profile_begin(h));
    profile_register(&one,TASKSTATE_READY,0);
    struct task_record *t = &profile.data.task[0];
    profile_request(&one,PROF_SLICE); /* head, no VM active */
    move(3,TASKSTATE_RUNNING);
    ticks=4;
    profile_enter(&one);
    ticks=5; profile_request(&one,PROF_YIELD);
    ticks=6; profile_request(&one,PROF_YIELD);
    ticks=7; profile_request(&one,PROF_PREEMPT);
    ticks=8;
    profile_transition(&one,TASKSTATE_WAITING,TASKREASON_SLEEP,PROF_SLEEP,UINT32_MAX-2,1);
    ticks=10; profile_leave(&one,0);
    profile_idle(true);
    ticks=13;
    profile_transition(&one,TASKSTATE_READY,0,PROF_TIMER,2,1);
    ticks=14; profile_idle(false);
    move(15,TASKSTATE_RUNNING);
    profile_enter(&one);
    ticks=20; profile_leave(&one,1);
    move(20,TASKSTATE_DORMANT);
    ticks=25;
    CHECK(profile_finish(h,0));
    CHECK(profile.data.vm.idle==4 && !profile.data.vm.changes && !profile.data.vm.errors);
    CHECK(t->calls==2 && t->cycles==11 && t->completed==1 && !t->errors);
    CHECK(t->residence[0]==5 && t->residence[1]==10 && t->residence[2]==5 &&
          !t->residence[3] && t->residence[4]==5);
    CHECK(t->yields==2 && t->preempt==1 && t->slice==1);
    CHECK(t->response_n==1 && t->response_max==5);
    CHECK(t->ready_n==2 && t->ready_max==3 && !t->censored);
    CHECK(t->wake_n==1 && t->wake_max==2 && t->late_ticks==1);
    CHECK(profile_release(h));
    puts("PASS partition, overlapping invocation, idle, wrapped deadline and first request");
    h = profile_prepare("00000000000000000000000000000002",31,PROFILE_EXTENDED);
    CHECK(h && profile_begin(h));
    profile_register(&one,TASKSTATE_READY,0);
    move(25,TASKSTATE_RUNNING);
    profile_enter(&one);
    profile_leave(&one,0);
    move(26,TASKSTATE_READY);
    move(27,TASKSTATE_SUSPENDED);
    move(29,TASKSTATE_READY);
    t->yields = UINT32_MAX;
    profile_request(&one,PROF_YIELD);
    profile_register(&two,TASKSTATE_WAITING,TASKREASON_SLEEP);
    profile_transition(&two,TASKSTATE_READY,0,PROF_TIMER,5,5);
    CHECK(profile.data.task[1].errors==BAD_LATE);
    profile_invalidate(TB_SLEEP);
    ticks=30;
    CHECK(profile_finish(h,0));
    CHECK(t->errors==BAD_YIELDS && t->yields==UINT32_MAX);
    CHECK(t->censored==2 && t->ready_n==1 && !t->ready_max && t->residence[3]==2);
    CHECK(profile.data.clock.state==TB_SLEEP && profile_release(h));
    puts("PASS immediate selection, censoring, invalid timer evidence, saturation and interrupted clock");
}
