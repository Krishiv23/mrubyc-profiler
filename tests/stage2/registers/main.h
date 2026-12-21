/* Exercise production port decisions without memory-mapped I/O. */
#include <stdint.h>
extern uint32_t SystemCoreClock, mock_mask;
extern struct mock_rcc { uint32_t PLLCFGR, CFGR; } mock_rcc;
extern struct mock_debug { uint32_t DHCSR, DEMCR; } mock_debug;
struct mock_dwt { uint32_t CTRL, CYCCNT; };
struct mock_dwt *dwt_read(void);
#define RCC (&mock_rcc)
#define CoreDebug (&mock_debug)
#define DWT dwt_read()
#define RCC_PLLCFGR_PLLSRC (1u<<22)
#define RCC_PLLCFGR_PLLM 63u
#define RCC_PLLCFGR_PLLN_Pos 6
#define RCC_PLLCFGR_PLLN (511u<<6)
#define RCC_PLLCFGR_PLLP (3u<<16)
#define RCC_PLLCFGR_PLLP_0 (1u<<16)
#define RCC_CFGR_SWS 12u
#define RCC_CFGR_HPRE 240u
#define RCC_CFGR_PPRE1 (7u<<10)
#define RCC_CFGR_PPRE2 (7u<<13)
#define RCC_CFGR_SWS_PLL 8u
#define RCC_CFGR_PPRE1_DIV2 (4u<<10)
#define CoreDebug_DEMCR_TRCENA_Msk (1u<<24)
#define CoreDebug_DHCSR_C_DEBUGEN_Msk 1u
#define DWT_CTRL_NOCYCCNT_Msk (1u<<25)
#define DWT_CTRL_CYCCNTENA_Msk 1u
#define __get_PRIMASK() mock_mask
#define __disable_irq() ((void)(mock_mask = 1))
#define __set_PRIMASK(x) ((void)(mock_mask = (x)))
#define __DMB() ((void)0)
#define __DSB() ((void)0)
#define __ISB() ((void)0)
typedef int UART_HandleTypeDef;
#define HAL_OK 0
int HAL_UART_Transmit(UART_HandleTypeDef *, const uint8_t *, uint16_t, uint32_t);
int HAL_UART_Receive(UART_HandleTypeDef *, uint8_t *, uint16_t, uint32_t);
#if defined(MRBC_EXPERIMENT_QUALIFICATION)
extern struct mock_systick { uint32_t LOAD, VAL; } mock_systick;
#define SysTick (&mock_systick)
#define __get_MSP() ((uintptr_t)0)
#define __get_CONTROL() 0
uint32_t HAL_GetTick(void);
#endif
