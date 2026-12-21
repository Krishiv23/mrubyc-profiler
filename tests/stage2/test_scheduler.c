#include "port.h"
#include "mrubyc.h"
#include "profile_hooks.h"
extern const uint8_t bench_arithmetic[], bench_control[], bench_method[];
extern void mrbc_wakeup_task(mrbc_tcb *t);
void Error_Handler(void) { abort(); }
static _Alignas(8) uint8_t pool[30720];
static struct task_record *record(const mrbc_tcb *t)
{
    for (unsigned i=0;i<profile.data.count;i++)
        if (profile.data.task[i].tcb==t) return &profile.data.task[i];
    abort();
}
static unsigned idle_edges;
static mrbc_tcb *joiner;
void test_idle_irq(void)
{
    static bool pending;
    if (pending) return;
    pending = true;
    ++idle_edges;
    if (idle_edges==1) {
        mrbc_tick();
    } else {
        CHECK(idle_edges==2 && joiner->state==TASKSTATE_SUSPENDED);
        CHECK(!joiner->reason && record(joiner)->state==TASKSTATE_SUSPENDED && !record(joiner)->reason);
        mrbc_resume_task(joiner);
    }
    pending = false;
}

int main(void)
{
    mrbc_init(pool,sizeof pool);
    mrbc_tcb *a=mrbc_create_task(bench_arithmetic,NULL), *b=mrbc_create_task(bench_control,NULL);
    CHECK(a && b);
    mrbc_sleep_ms(a,1);
    profile_handle h=profile_prepare(TOKEN,31,PROFILE_BOUNDED);
    CHECK(h && profile_begin(h) && profile.data.count==2);
    struct task_record *x=record(a), *y=record(b);
    CHECK(x->state==TASKSTATE_WAITING && x->reason==TASKREASON_SLEEP);
    CHECK(y->state==TASKSTATE_READY && y->seeded_ready);
    b->timeslice=1;
    ticks=1; mrbc_tick();
    CHECK(x->state==TASKSTATE_WAITING && y->slice==1 && !y->response_n);
    ticks=2; mrbc_tick();
    CHECK(x->state==TASKSTATE_READY && x->wake && x->errors==BAD_LATE);
    ticks=3; mrbc_change_priority(a,127);
    CHECK(x->since==2);
    ticks=4; mrbc_sleep_ms(b,1);
    ticks=5; mrbc_tick();
    CHECK(y->state==TASKSTATE_WAITING && y->censored==1);
    ticks=6; mrbc_tick();
    CHECK(y->late_ticks==1 && y->wake && !y->errors);
    ticks=7; mrbc_sleep_ms(a,7);
    ticks=8; mrbc_suspend_task(a);
    ticks=9; mrbc_resume_task(a);
    CHECK(x->reason==TASKREASON_SLEEP && x->state==TASKSTATE_WAITING);
    ticks=10; mrbc_wakeup_task(a);
    CHECK(x->wake && x->state==TASKSTATE_READY);
    puts("PASS seeded sleeper, tick equality, head slice, priority, resume-wait and early wake");
    mrbc_mutex m;
    CHECK(mrbc_mutex_init(&m));
    CHECK(!mrbc_mutex_lock(&m,a));
    ticks=12; CHECK(!mrbc_mutex_lock(&m,b));
    CHECK(y->state==TASKSTATE_WAITING && y->reason==TASKREASON_MUTEX);
    ticks=13; mrbc_suspend_task(b);
    ticks=14; CHECK(!mrbc_mutex_unlock(&m,a));
    CHECK(y->state==TASKSTATE_SUSPENDED && !y->reason && !y->wake);
    ticks=15; mrbc_resume_task(b);
    CHECK(y->state==TASKSTATE_READY && !y->wake);
    CHECK(!mrbc_mutex_unlock(&m,b));
    mrbc_tcb *c=mrbc_create_task(bench_method,NULL);
    CHECK(c && profile.data.count==3);
    struct task_record *z=record(c);
    ticks=16; mrbc_join_task(c,a);
    CHECK(z->state==TASKSTATE_WAITING && z->reason==TASKREASON_JOIN);
    ticks=17;
    step=1;
    CHECK(mrbc_run()==0);
    CHECK(z->completed==1 && !z->wake_n && z->ready_n>=1 && !z->errors);
    CHECK(x->wake_n==1 && x->wake_max>0 && !y->wake_n);
    CHECK(y->ready_n>=1 && !y->errors && !profile.data.vm.errors);
    CHECK(mrbc_delete_task(c)==0 && !z->tcb);
    CHECK(profile_finish(h,0));
    for (int i=0;i<2;i++) {
        uint64_t sum=0;
        for (int j=0;j<5;j++) sum+=profile.data.task[i].residence[j];
        CHECK(sum==profile.data.clock.elapsed);
    }
    CHECK(profile_release(h));
    puts("PASS mutex clear during suspension, join release, task creation, completion, deletion and conservation");
    CHECK(!mrbc_delete_task(a) && !mrbc_delete_task(b));
    mrbc_tcb *d=mrbc_create_task(bench_control,NULL);
    joiner=mrbc_create_task(bench_method,NULL);
    CHECK(d && joiner);
    h=profile_prepare("00000000000000000000000000000002",31,PROFILE_EXTENDED);
    CHECK(h && profile_begin(h));
    mrbc_join_task(joiner,d);
    mrbc_suspend_task(joiner);
    mrbc_sleep_ms(d,0);
    CHECK(mrbc_run()==0 && idle_edges==2);
    CHECK(profile_finish(h,0) && profile.data.vm.idle && !profile.data.vm.errors);
    CHECK(record(joiner)->completed==1 && !record(joiner)->wake_n && !record(joiner)->errors);
    CHECK(record(d)->wake_n==1 && record(d)->late_ticks==1 && !record(d)->errors);
    CHECK(profile_release(h));
    puts("PASS idle loop, injected tick on unmask and suspended joiner reason clear");
}
