/* No CMSIS device access. Exercise the actual injected observer include, a
 * deterministic advancing timer and a scratch array in place of the MSP. */
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#define CHECK(e) do { if (!(e)) {fprintf(stderr,"line %d failed %s\n",__LINE__,#e);exit(1);} } while(0)
#define PROFILE_HZ 84000000u
#define TIM_DIER_CC1IE 2u
#define TIM_SR_CC1IF 2u
#define TIM_EGR_UG 1u
#define TIM_CR1_CEN 1u
#define RCC_APB1ENR_TIM2EN 1u
#define DBGMCU_APB1_FZ_DBG_TIM2_STOP 1u
#define NVIC_PRIORITYGROUP_4 3
#define SysTick_IRQn (-1)
#define TIM2_IRQn 28
#define TB_CONFIG 9
static uint32_t status,bracket;
static bool saved,enabled,blocked;
static unsigned priority;
static struct timer { uint32_t SR,CCR1,CNT,CR1,DIER,SMCR,CCMR1,CCER,EGR,PSC,ARR; } t;
static struct { uint32_t APB1ENR; } r;
static struct { uint32_t APB1FZ; } f;
static struct { uint32_t LOAD; } s={83999};
static struct { uint32_t CYCCNT; } d;
static uint32_t scratch[256];
static uintptr_t floor_mark,ceiling;
static const uint32_t paint=0xa5b63c29;
#define _estack scratch[255]
#define __get_MSP() ((uintptr_t)&scratch[160])
static bool mark_stack(void)
{
    floor_mark=(uintptr_t)scratch;
    ceiling=(uintptr_t)&scratch[200];
    for (unsigned i=0;i<200;++i) scratch[i]=paint;
    return true;
}
static void step(unsigned n)
{
    d.CYCCNT+=n;
    if (t.CR1) {
        if (t.CNT<t.CCR1 && t.CCR1<=t.CNT+n) t.SR|=TIM_SR_CC1IF;
        t.CNT+=n;
    }
}
void TIM2_IRQHandler(void);
static void pending(void)
{
    if (t.DIER && t.SR && enabled && !saved && !blocked) {
        step(17);
        TIM2_IRQHandler();
    }
}
static struct timer *read_timer(void) { step(1); return &t; }
static uint32_t tb_lock(void) { CHECK(!saved); saved=true; return 0; }
static void tb_unlock(uint32_t key) { CHECK(saved && !key); saved=false; pending(); }
#define TIM2 read_timer()
#define DWT (step(1), &d)
#define RCC (&r)
#define DBGMCU (&f)
#define SysTick (&s)
#define __NOP() do {step(3);pending();} while(0)
#define __DSB() ((void)0)
#define __get_BASEPRI() 0
#define __get_PRIMASK() saved
#define __get_FAULTMASK() 0
#define __get_IPSR() 0
#define NVIC_EnableIRQ(x) (enabled=true)
#define NVIC_DisableIRQ(x) (enabled=false)
#define NVIC_GetEnableIRQ(x) enabled
#define NVIC_GetPendingIRQ(x) 0
#define NVIC_GetActive(x) 0
#define NVIC_GetPriorityGrouping() 3
#define NVIC_GetPriority(x) ((x)==SysTick_IRQn ? 0 : priority)
#define NVIC_SetPriority(x,p) (priority=(p))
#define NVIC_ClearPendingIRQ(x) ((void)0)
#define __HAL_RCC_TIM2_CLK_ENABLE() (r.APB1ENR=1)
#define __HAL_RCC_TIM2_CLK_DISABLE() (r.APB1ENR=0)
static int mrbc_run(void);
static bool result_line(const char *name,const char *id,uint32_t a,uint32_t b,uint32_t c)
{
    CHECK(!enabled && !r.APB1ENR && !saved);
    printf("%s %s %08x %08x %08x\n",name,id,a,b,c);
    return true;
}
#include "profile_latency.inc"

static enum {NORMAL, LATE, DIVERGE} scenario;
static int mrbc_run(void)
{
    CHECK(enabled && !saved && priority==1 && r.APB1ENR && t.DIER);
    scratch[152]=0;
    for (unsigned i=0;i<10;++i) {
        step(i==2 && scenario==LATE ? 300000 : 84000);
        latency_tick();
        pending();
    }
    if (scenario==DIVERGE) d.CYCCNT+=500;
    return 0;
}
static void reset_fixture(void)
{
    memset(&edge,0,sizeof edge);
    memset(&t,0,sizeof t);
    status=1;
    blocked=false;
    priority=3;
}
static void released(void)
{
    CHECK(!enabled && !saved && !r.APB1ENR && !t.DIER && !t.CR1 && priority==3);
}
int main(void)
{
    const char *token="00000000000000000000000000000001";
    reset_fixture();
    d.CYCCNT=UINT32_MAX-50000;
    CHECK(!observe_run() && !edge.errors);
    released();
    CHECK(edge.count==8 && edge.ticks==10 && edge.stack==412 && edge.deepest==380);
    CHECK(edge.ordinary<edge.hold && edge.hold>=HOLD_AFTER && edge.delayed>=edge.hold);
    CHECK(bracket<=edge.inner && edge.inner<=edge.timer_span && edge.timer_span<=edge.outer);
    CHECK(result_line("PAIR",token,bracket,0,status));
    observe_result(token);
    fprintf(stderr,"PASS periodic cadence, natural low-word crossing, mask control, stack arithmetic, telemetry\n");
    reset_fixture();
    r.APB1ENR=1;
    CHECK(observe_run()==-1 && r.APB1ENR && !enabled && edge.errors==4);
    r.APB1ENR=0;
    reset_fixture();
    blocked=true;
    CHECK(observe_run()==-1 && edge.errors==4);
    released();
    fprintf(stderr,"PASS occupied timer and absent interrupt fail closed\n");
    reset_fixture();
    scenario=LATE;
    CHECK(!observe_run() && (edge.errors & 2) && (edge.errors & 8));
    released();
    reset_fixture();
    scenario=DIVERGE;
    CHECK(!observe_run() && (edge.errors & 8));
    released();
    fprintf(stderr,"PASS late rearm and inconsistent timer ratio flagged\n");
}
