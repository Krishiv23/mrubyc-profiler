#include "main.h"
#include "port.h"
uint32_t SystemCoreClock = PROFILE_HZ, mock_mask;
struct mock_dwt block;
struct mock_rcc mock_rcc = {16 + (336u<<6) + (1u<<16), 8 + (4<<10)};
struct mock_debug mock_debug;
static bool pulse;
struct mock_dwt *dwt_read(void)
{
    if (pulse && (block.CTRL & 1)) block.CYCCNT++;
    return &block;
}

int main(void)
{
    uint32_t k = tb_lock(), nested = tb_lock();
    CHECK(k == 0 && nested == 1);
    tb_unlock(nested);
    CHECK(mock_mask);
    block.CYCCNT = 481;
    CHECK(!profile_port_acquire() && !block.CTRL && !mock_debug.DEMCR);
    block.CTRL = DWT_CTRL_NOCYCCNT_Msk;
    CHECK(!profile_port_acquire() && !mock_debug.DEMCR);
    block.CTRL = 1;
    CHECK(!profile_port_acquire() && block.CTRL == 1 && !mock_debug.DEMCR);
    block.CTRL = 0x20;
    pulse = true;
    mock_debug.DHCSR = 1;
    CHECK(!profile_port_acquire());
    mock_debug.DHCSR = 0;
    CHECK(profile_port_acquire() && block.CYCCNT > 481);
    CHECK(!profile_port_acquire() && tb_observe().assurance == TB_OK);
    mock_rcc.CFGR ^= 16;
    CHECK(tb_observe().assurance == TB_CLOCK);
    mock_rcc.CFGR ^= 16;
    mock_rcc.PLLCFGR ^= 1;
    CHECK(tb_observe().assurance == TB_CLOCK);
    mock_rcc.PLLCFGR ^= 1;
    mock_debug.DHCSR = 1;
    CHECK(tb_observe().assurance == TB_HALT);
    mock_debug.DHCSR = 0;
    block.CTRL = 0x20;
    CHECK(tb_observe().assurance == TB_DISCONTINUITY);
    profile_port_release();
    CHECK(block.CTRL == 0x20 && !mock_debug.DEMCR);
    mock_debug.DEMCR = CoreDebug_DEMCR_TRCENA_Msk | 4;
    CHECK(profile_port_acquire());
    profile_port_release();
    CHECK(mock_debug.DEMCR == (CoreDebug_DEMCR_TRCENA_Msk | 4));
    tb_unlock(k);
    CHECK(!mock_mask);
    puts("PASS port admission, progress refusal, mask nesting, ownership, clock and halt flags");
}
