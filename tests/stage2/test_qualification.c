/* Synthetic registers. The linker/MSP check must refuse native addresses.
 * Never access any hardware or paint the process stack. */
#include "profile_experiment.c"
#include "port.h"
uint32_t SystemCoreClock = PROFILE_HZ, mock_mask;
static struct mock_dwt counter;
struct mock_rcc mock_rcc = {16 + (336u<<6) + (1u<<16), 8 + (4<<10)};
struct mock_debug mock_debug;
struct mock_systick mock_systick={83999,83990};
char _estack, _Min_Stack_Size;
static int ids[5];
static unsigned sent, tick;
UART_HandleTypeDef huart2;
struct mock_dwt *dwt_read(void)
{
    if (counter.CTRL&1) ++counter.CYCCNT;
    return &counter;
}

uint32_t HAL_GetTick(void)
{
    counter.CYCCNT+=84000;
    CHECK(!mock_mask);
    experiment_tick();
    return ++tick;
}
int HAL_UART_Transmit(UART_HandleTypeDef *p, const uint8_t *s, uint16_t n, uint32_t timeout)
{
    const char *expected="BOUNDARY " TOKEN " 00000008 00000001 00000002\n";
    CHECK(p==&huart2 && n==strlen(expected) && !memcmp(s,expected,n));
    CHECK(timeout==100 && !mock_mask);
    ++sent;
    return HAL_OK;
}
uint32_t profile_tick_epoch(void) { return tick; }
bool profile_inventory(void)
{
    for (unsigned i=0;i<5;++i) if (!profile_seed(ids+i,0,0)) return false;
    return true;
}
bool profile_geometry(struct pool_record *m)
{
    m->pool=30720; m->arena=30376; m->header=4;
    return true;
}
bool profile_walk(struct pool_snapshot *out) { (void)out; return false; }

int main(void)
{
    counter.CYCCNT=123;
    CHECK(!experiment_setup() && !trial.armed);
    CHECK(trial.clock.state==TB_CLOSED && trial.clock.elapsed>UINT32_MAX &&
          trial.wraps==1 && trial.services>51000 && trial.services<52000);
    CHECK(!mock_mask && !counter.CTRL && !mock_debug.DEMCR);
    printf("PASS simulated rollover, services=%u, max_delta=%u, native paint refused\n",
           trial.services,trial.max_gap);
    trial.armed=true;
    profile_handle h=profile_prepare("00000000000000000000000000000004",3,PROFILE_BOUNDED);
    CHECK(profile_begin(h) && trial.mask_max==0);
    uint32_t k=tb_lock();
    counter.CYCCNT+=30;
    tb_unlock(k);
    experiment_tick();
    EXPERIMENT_PROBE(SITE_ENTER, profile_enter(ids));
    EXPERIMENT_PROBE(SITE_RETURN, profile_leave(ids,1));
    CHECK(trial.ticks==1 && trial.phase_max==9 && trial.mask_max>=30 &&
          trial.sample[SITE_ENTER].count==1 && trial.sample[SITE_RETURN].min>0);
    CHECK(profile_finish(h,0));
    experiment_disarm();
    CHECK(!trial.armed && trial.report_lease && counter.CTRL && mock_debug.DEMCR);
    unsigned attempts=0;
    CHECK(!profile_emit(h,refuse,&attempts) && attempts==2 && profile_release(h));
    experiment_report(NULL);
    CHECK(!trial.report_lease && !counter.CTRL && !mock_debug.DEMCR && !sent);
    puts("PASS failed diagnostic emission releases the separate reporting lease silently");
    CHECK(self_check(TOKEN) && sent==1 && profile.phase==PROFILE_FREE);
    puts("PASS hook min/max, mask edges, pressure, reset latch and private sink refusal");
}
