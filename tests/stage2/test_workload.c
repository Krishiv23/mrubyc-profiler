/* Independent test-only observation of calls made by the real application. */
#include "port.h"
#include "mrubyc.h"
#include <string.h>
void start_mrubyc(void);
void Error_Handler(void) { abort(); }
int __real_mrbc_vm_run(mrbc_vm *);
static unsigned startup, entries, returns, counts[5], completions, changes;
static char order[64];
static bool hello;

bool profile_port_send(void *argument, const char *p, unsigned n)
{
    CHECK(!argument && !mask && profile.phase != PROFILE_ACTIVE);
    if (profile.phase==PROFILE_EMITTING) return n<=160 && p[n-1]=='\n';
    CHECK(!hello && n==72 && !memcmp(p,"BUILD p",7) && p[71]=='\n');
    hello = true;
    return true;
}
bool profile_port_receive(char *data, unsigned n)
{
    CHECK(hello && n==38 && profile.phase==PROFILE_FREE);
    memcpy(data,TOKEN "001fB\n",38);
    return true;
}
int __wrap_mrbc_vm_run(mrbc_vm *vm)
{
    if (profile.phase != PROFILE_ACTIVE) {
        ++startup;
        return __real_mrbc_vm_run(vm);
    }
    unsigned i=0;
    while (i<5 && vm!=&((const mrbc_tcb *)profile.workload[i])->vm) i++;
    CHECK(i<5 && entries<sizeof(order)-1 && !mask);
    char owner = (char)('A'+i);
    if (entries && order[entries-1]!=owner) ++changes;
    order[entries++] = owner;
    counts[i]++;
    ticks += 10+i;
    int code = __real_mrbc_vm_run(vm);
    if (code==1) completions++;
    returns++;
    return code;
}
int main(void)
{
    start_mrubyc();
    const struct profile_data *d = &profile.data;
    CHECK(!mask && d->outcome==0 && d->clock.state==TB_CLOSED && !d->loss);
    CHECK(entries==returns && entries==d->vm.dispatches && d->vm.changes==changes);
    CHECK(!d->vm.unmatched && !d->vm.errors && d->count==5 && completions==5 && startup>0);
    uint64_t sum = 0;
    for (unsigned i=0;i<5;++i) {
        const struct task_record *t = &d->task[i];
        CHECK(t->tcb==profile.workload[i] && t->key==i+1 && t->calls==counts[i]);
        CHECK(t->completed==1 && !t->exceptions && t->cycles==(10+i)*counts[i]);
        CHECK(((mrbc_tcb *)t->tcb)->state==TASKSTATE_DORMANT && !t->errors);
        uint64_t span=0;
        for (int j=0;j<5;j++) span+=t->residence[j];
        CHECK(span==d->clock.elapsed && t->ready_n+1==t->calls && t->censored==1);
        CHECK(t->response_n==t->yields+t->preempt && t->state==TASKSTATE_DORMANT);
        sum += t->cycles;
    }
    CHECK(d->task[3].yields==10 && d->task[4].preempt==5);
    CHECK(sum==d->clock.elapsed && acquisitions==1 && releases==1);
    printf("PASS native no hardware tick outside=%u dispatch=%u return=%u changes=%u complete=%u order=%s\n",
           startup,entries,returns,changes,completions,order);
}
