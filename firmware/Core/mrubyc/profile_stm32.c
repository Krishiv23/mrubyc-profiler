#include "profile_internal.h"
#include "profile_experiment.h"
#if (PROFILE_ENABLED || OBS_ENABLED || defined(MRBC_EXPERIMENT_PAIR)) && !defined(MRBC_PROFILE_HOST)
#include "main.h"

extern UART_HandleTypeDef huart2;

bool profile_port_send(void *unused, const char *bytes, unsigned length)
{
    (void)unused;
    return length <= 160 && HAL_UART_Transmit(&huart2, (const uint8_t *)bytes,
                                               (uint16_t)length, 100) == HAL_OK;
}

bool profile_port_receive(char *bytes, unsigned length)
{
    return length == 38 && HAL_UART_Receive(&huart2, (uint8_t *)bytes, 38, 10000) == HAL_OK;
}

static bool leased, enabled_trace;

uint32_t tb_lock(void)
{
    uint32_t saved = __get_PRIMASK();
    __disable_irq();
    __DMB();
#if defined(MRBC_EXPERIMENT_QUALIFICATION)
    if (!saved) experiment_mask(true);
#endif
    return saved;
}

void tb_unlock(uint32_t saved)
{
    __DMB();
#if defined(MRBC_EXPERIMENT_QUALIFICATION)
    if (!saved) experiment_mask(false);
#endif
    __set_PRIMASK(saved);
}

/* HSI / 16 * 336 / 4, AHB /1, APB1 /2, APB2 /1. Fixed epoch only. */
static bool clock_matches(void)
{
    const uint32_t pll = RCC_PLLCFGR_PLLSRC | RCC_PLLCFGR_PLLM |
                         RCC_PLLCFGR_PLLN | RCC_PLLCFGR_PLLP;
    const uint32_t bus = RCC_CFGR_SWS | RCC_CFGR_HPRE | RCC_CFGR_PPRE1 | RCC_CFGR_PPRE2;
    return SystemCoreClock == PROFILE_HZ &&
        (RCC->PLLCFGR & pll) == (16u | (336u << RCC_PLLCFGR_PLLN_Pos) | RCC_PLLCFGR_PLLP_0) &&
        (RCC->CFGR & bus) == (RCC_CFGR_SWS_PLL | RCC_CFGR_PPRE1_DIV2);
}

observation tb_observe(void)
{
    /* The service guarantee is external. These checks catch persistent faults
     * only. They cannot establish absence of a hidden wrap or past halt. */
    enum tb_status status = TB_OK;
    if (!leased || !(CoreDebug->DEMCR & CoreDebug_DEMCR_TRCENA_Msk) ||
        !(DWT->CTRL & DWT_CTRL_CYCCNTENA_Msk)) status = TB_DISCONTINUITY;
    else if (CoreDebug->DHCSR & CoreDebug_DHCSR_C_DEBUGEN_Msk) status = TB_HALT;
    else if (!clock_matches()) status = TB_CLOCK;
    return (observation){DWT->CYCCNT, SystemCoreClock, status};
}

void profile_port_release(void)
{
    if (!leased) return;
    DWT->CTRL &= ~DWT_CTRL_CYCCNTENA_Msk;
    if (enabled_trace) CoreDebug->DEMCR &= ~CoreDebug_DEMCR_TRCENA_Msk;
    leased = false;
    __DSB();
    __ISB();
}

bool profile_port_acquire(void)
{
    if (leased || !clock_matches() || (CoreDebug->DHCSR & CoreDebug_DHCSR_C_DEBUGEN_Msk))
        return false;
    enabled_trace = !(CoreDebug->DEMCR & CoreDebug_DEMCR_TRCENA_Msk);
    if (enabled_trace) CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
    __DSB();
    __ISB();
    if (DWT->CTRL & (DWT_CTRL_NOCYCCNT_Msk | DWT_CTRL_CYCCNTENA_Msk)) {
        if (enabled_trace) CoreDebug->DEMCR &= ~CoreDebug_DEMCR_TRCENA_Msk;
        return false;
    }
    leased = true;
    DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
    __DSB();
    __ISB();
    uint32_t start = DWT->CYCCNT;
    for (unsigned n = 0; n != 16; ++n) {
        if (DWT->CYCCNT != start) return true;
    }
    profile_port_release();
    return false;
}
#endif
