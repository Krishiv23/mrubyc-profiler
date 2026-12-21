/* Code generation probe only. No initialization or ownership of device state.
 * A future port must establish and maintain the service guarantee explicitly. */
#include "timebase.h"
#include "stm32f401xe.h"

timebase example_clock;
volatile enum tb_status service_assurance;  /* zero initialization fails closed */

uint32_t tb_lock(void) {
  uint32_t saved = __get_PRIMASK();
  __disable_irq();
  __asm volatile ("" ::: "memory");
  return saved;
}

void tb_unlock(uint32_t saved) {
  __asm volatile ("" ::: "memory");
  __set_PRIMASK(saved);
}

observation tb_observe(void) {
  enum tb_status assurance = service_assurance;
  if (!(DWT->CTRL & DWT_CTRL_CYCCNTENA_Msk) ||
      !(CoreDebug->DEMCR & CoreDebug_DEMCR_TRCENA_Msk))
    assurance = TB_DISCONTINUITY;
  return (observation){DWT->CYCCNT, SystemCoreClock, assurance};
}
