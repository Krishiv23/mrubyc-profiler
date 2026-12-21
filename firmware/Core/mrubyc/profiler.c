#include "../mrubyc/profile_config.h"
#if MRBC_PROFILE_MODE == PROFILE_LEGACY
/*
 * profiler.c
 *
 *  Created on: Nov 18, 2026
 *      Author: zuflucht
 */

#include "main.h"
#include "profiler.h"

void mrbc_profiler_init(void)
{
    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;

    DWT->CYCCNT = 0;
    DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
}

void mrbc_profiler_start(void)
{
    DWT->CYCCNT = 0;
}

uint32_t mrbc_profiler_stop(void)
{
    return DWT->CYCCNT;
}
#endif
