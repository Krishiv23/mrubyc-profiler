#include "main.h"
#include "profile_experiment.h"
#include "port.h"
#include <string.h>

static struct mock_dwt counter;
static bool leased;
static uint32_t saved, entered, banner, result;
static const char *request;

struct mock_dwt *dwt_read(void) { return &counter; }
uint32_t tb_lock(void) { CHECK(!saved); return saved++; }
void tb_unlock(uint32_t old) { CHECK(!old && saved); saved=old; }
bool profile_port_acquire(void) { CHECK(!leased && saved); return leased=true; }
void profile_port_release(void) { CHECK(leased && saved); leased=false; }

observation tb_observe(void)
{
    CHECK(leased);
    return (observation){counter.CYCCNT,84000000,TB_OK};
}

int mrbc_run(void)
{
    CHECK(leased && !saved);
    ++entered;
    counter.CYCCNT+=12000000;
    return 0;
}

bool profile_port_send(void *arg,const char *data,unsigned len)
{
    CHECK(!leased && !saved && !arg);
    if (len==72) {
        CHECK(!memcmp(data,"BUILD p",7) && data[71]=='\n');
        ++banner;
    } else {
        const char *want="PAIR " TOKEN " 00b71b00 00000000 00000001\n";
        CHECK(len==strlen(want) && !memcmp(want,data,len));
        ++result;
    }
    return true;
}

bool profile_port_receive(char *data,unsigned n)
{
    CHECK(n==38 && !leased && !saved && banner);
    if (!request) return false;
    memcpy(data,request,n);
    return true;
}

int main(void)
{
    counter.CYCCNT=UINT32_MAX-42;
#if !PROFILE_ENABLED
    experiment_off();
    request=TOKEN "0003B\n";
    experiment_off();
    request=TOKEN "0000E\n";
    experiment_off();
    request="00000000000000000000000000000000" "0000B\n";
    experiment_off();
    request=TOKEN "0000B\n";
    experiment_off();
    CHECK(banner==5);
#else
    char plan[38];
    request=TOKEN "007fB\n";
    CHECK(experiment_plan(plan) && !memcmp(plan,request,38));
    leased=true;
    int rc=experiment_run();
    leased=false;
    experiment_result(plan,rc);
    CHECK(banner==1);
#endif
    CHECK(!leased && !saved && result==1 && entered==1);
    puts("PASS paired arm request, rollover bracket and telemetry");
}
