#include "port.h"
uint32_t ticks, step, mask, acquisitions, releases;
uint32_t hz = PROFILE_HZ;
enum tb_status assurance = TB_OK;
bool refused, recurse;
static bool owned;

uint32_t tb_lock(void) { uint32_t old = mask; mask = 1; return old; }
void tb_unlock(uint32_t key)
{
    CHECK(mask);
    mask = key;
#ifdef MOCK_IDLE_WAKE
    extern void test_idle_irq(void);
    if (!mask && profile.phase==PROFILE_ACTIVE && profile.data.vm.idling) test_idle_irq();
#endif
}
bool profile_port_acquire(void)
{
    CHECK(mask && !owned);
    if (refused) return false;
    acquisitions++;
    owned = true;
    return true;
}
void profile_port_release(void)
{
    CHECK(mask && owned);
    releases++;
    owned = false;
}
observation tb_observe(void)
{
    CHECK(mask && owned);
    if (recurse) {
        recurse = false;
        uint64_t t = 44;
        CHECK(tb_read(&profile.data.clock, &t) == TB_DISCONTINUITY && t == 44);
    }
    ticks += step;
    return (observation){ticks, hz, assurance};
}
