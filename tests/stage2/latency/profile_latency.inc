/* Only copied into a separate pair of observer builds. The strong TIM2 vector
 * replaces the weak startup default there. No pin, DMA or low-power setup.
 * Both the host double and actual image use these arithmetic and IRQ paths. */
enum { EDGE_STEP=99733, TEST_AT=2048, HOLD_AFTER=1024, EMPTY_CALLS=16 };
enum edge_phase { QUIET, ONE, PERIODIC };
static struct {
    volatile enum edge_phase phase;
    volatile uint32_t errors, seen, first, count, shortest, longest, body;
    volatile uint32_t ticks, previous, gap, deepest;
    uint32_t saved_priority, ordinary, delayed, hold, end, inner, outer;
    uint32_t stack, empty_min, empty_max, timer_span;
} edge;

static void tick_limit(uint32_t now)
{
    uint32_t dt = now - edge.previous;
    if (dt > edge.gap) edge.gap = dt;
    edge.previous = now;
}

/* A separate timestamp at the entry of the existing SysTick in both copies.
 * Measures opportunities to service. It cannot prove an absence of aliasing. */
void latency_tick(void)
{
    if (edge.phase == PERIODIC) {
        tick_limit(TIM2->CNT);
        ++edge.ticks;
    }
}

void TIM2_IRQHandler(void)
{
    uint32_t now = TIM2->CNT;
    uint32_t due = TIM2->CCR1;
    uint32_t delay = now - due;
    uint32_t flags = TIM2->SR;
    TIM2->SR = 0;
    if (!(flags & TIM_SR_CC1IF) || edge.phase == QUIET) {
        TIM2->DIER = 0;
        edge.errors |= 1u;
    } else if (edge.phase == ONE) {
        TIM2->DIER = 0;
        edge.first = delay;
        ++edge.seen;
    } else {
        /* Retain the original schedule. Never silently move the deadline
         * forward by the latency. A late rearm disqualifies this trial. */
        TIM2->CCR1 = due + EDGE_STEP;
        if (TIM2->CNT - due >= EDGE_STEP) {
            TIM2->DIER = 0;
            edge.errors |= 2u;
        }
        if (!edge.count || delay < edge.shortest) edge.shortest = delay;
        if (delay > edge.longest) edge.longest = delay;
        ++edge.count;
        uint32_t depth = (uint32_t)(uintptr_t)&_estack - __get_MSP();
        if (depth > edge.deepest) edge.deepest = depth;
        uint32_t body = TIM2->CNT - now;
        if (body > edge.body) edge.body = body;
    }
    __DSB();
}

static void edge_start(uint32_t at, enum edge_phase phase)
{
    TIM2->CR1 = 0;
    TIM2->DIER = 0;
    TIM2->CCR1 = at;
    TIM2->EGR = TIM_EGR_UG;
    TIM2->CNT = 0;
    TIM2->SR = 0;
    NVIC_ClearPendingIRQ(TIM2_IRQn);
    edge.phase = phase;
    TIM2->DIER = TIM_DIER_CC1IE;
    TIM2->CR1 = TIM_CR1_CEN;
}

static bool one_shot(bool hold, uint32_t *observed)
{
    uint32_t saved = tb_lock();
    edge.seen = 0;
    edge_start(TEST_AT, ONE);
    if (hold) {
        /* Hard iteration cap even if the timer fails. No dependence on SysTick. */
        for (unsigned i=0; i<4096 && TIM2->CNT<TEST_AT+HOLD_AFTER; ++i) __NOP();
        edge.hold = TIM2->CNT - TEST_AT;
    }
    tb_unlock(saved);
    for (unsigned i=0; i<20000 && !edge.seen; ++i) __NOP();
    saved = tb_lock();
    TIM2->CR1 = 0;
    TIM2->DIER = 0;
    edge.phase = QUIET;
    *observed = edge.first;
    bool ok = !edge.errors && edge.seen == 1 && edge.first < EDGE_STEP &&
        (!hold || (edge.hold >= HOLD_AFTER && edge.hold <= edge.first));
    tb_unlock(saved);
    return ok;
}

static void edge_release(void)
{
    TIM2->DIER = 0;
    TIM2->CR1 = 0;
    TIM2->SR = 0;
    edge.phase = QUIET;
    NVIC_DisableIRQ(TIM2_IRQn);
    NVIC_ClearPendingIRQ(TIM2_IRQn);
    NVIC_SetPriority(TIM2_IRQn,edge.saved_priority);
    __HAL_RCC_TIM2_CLK_DISABLE();
}

static bool edge_admit(void)
{
    /* One run after boot. Require exclusive, previously idle hardware. */
    if (__get_PRIMASK() || __get_BASEPRI() || __get_FAULTMASK() || __get_IPSR() ||
        (RCC->APB1ENR & RCC_APB1ENR_TIM2EN) || NVIC_GetEnableIRQ(TIM2_IRQn) ||
        NVIC_GetPendingIRQ(TIM2_IRQn) || NVIC_GetActive(TIM2_IRQn) ||
        (DBGMCU->APB1FZ & DBGMCU_APB1_FZ_DBG_TIM2_STOP) ||
        NVIC_GetPriorityGrouping()!=NVIC_PRIORITYGROUP_4 || NVIC_GetPriority(SysTick_IRQn) ||
        SysTick->LOAD != PROFILE_HZ/1000-1 || !mark_stack()) return false;
    uint32_t saved = tb_lock();
    edge.saved_priority = NVIC_GetPriority(TIM2_IRQn);
    __HAL_RCC_TIM2_CLK_ENABLE();
    if (TIM2->CR1 || TIM2->SMCR || TIM2->DIER || TIM2->CCMR1 || TIM2->CCER) {
        __HAL_RCC_TIM2_CLK_DISABLE();
        tb_unlock(saved);
        return false;
    }
    TIM2->PSC = 0;
    TIM2->ARR = UINT32_MAX;
    NVIC_SetPriority(TIM2_IRQn,1);
    NVIC_EnableIRQ(TIM2_IRQn);
    bool ok = NVIC_GetPriority(TIM2_IRQn)==1 && TIM2->ARR==UINT32_MAX && !TIM2->PSC;
    tb_unlock(saved);
    if (ok && one_shot(false,&edge.ordinary) && one_shot(true,&edge.delayed)) return true;
    saved=tb_lock();
    edge_release();
    tb_unlock(saved);
    return false;
}

static int empty_call(void) { return 0; }

/* The same indirect call is used for all empty observations and the work.
 * This helper is exclusive to the IRQ experiment, never a replacement for
 * either plain image or the direct-call paired workload controls. */
__attribute__((noinline,noclone)) static int edge_call(int (*fn)(void))
{
    uint32_t first = DWT->CYCCNT;
    int result = fn();
    bracket = DWT->CYCCNT - first;
    return result;
}

static int observe_run(void)
{
    if (!edge_admit()) {
        edge.errors |= 4u;
        status = TB_CONFIG;
        return -1;
    }
    for (unsigned i=0; i<EMPTY_CALLS; ++i) {
        (void)edge_call(empty_call);
        if (!i || bracket < edge.empty_min) edge.empty_min = bracket;
        if (bracket > edge.empty_max) edge.empty_max = bracket;
    }
    uint32_t saved=tb_lock();
    edge_start(EDGE_STEP,PERIODIC);
    uint32_t before=DWT->CYCCNT;
    uint32_t first=TIM2->CNT;
    uint32_t after=DWT->CYCCNT;
    tb_unlock(saved);
    int rc=edge_call(mrbc_run);
    saved=tb_lock();
    uint32_t inside=DWT->CYCCNT;
    edge.end=TIM2->CNT;
    uint32_t outside=DWT->CYCCNT;
    tick_limit(edge.end);
    edge_release();
    tb_unlock(saved);
    edge.inner=inside-after;
    edge.outer=outside-before;
    if (edge.end < first || edge.end-first < edge.inner || edge.end-first > edge.outer ||
        edge.inner < bracket || edge.count != edge.end/EDGE_STEP || !edge.count ||
        !edge.ticks || edge.gap > PROFILE_HZ) edge.errors |= 8u;
    /* Send the total aligned timer interval as well as the last absolute
     * count used to check the number of delivered compare events. */
    edge.timer_span = edge.end-first;
    uintptr_t p=floor_mark;
    while (p<ceiling && *(volatile uint32_t *)p==paint) p+=4;
    edge.stack=(uintptr_t)&_estack-p;
    return rc;
}

static void observe_result(const char *id)
{
    if (!result_line("IRQCFG",id,EDGE_STEP,edge.end,edge.errors) ||
        !result_line("IRQTEST",id,edge.ordinary,edge.delayed,edge.hold) ||
        !result_line("IRQ",id,edge.count,edge.shortest,edge.longest) ||
        !result_line("IRQBODY",id,edge.body,edge.ticks,edge.gap) ||
        !result_line("CLOCK",id,edge.inner,edge.timer_span,edge.outer) ||
        !result_line("EMPTY",id,EMPTY_CALLS,edge.empty_min,edge.empty_max)) return;
    (void)result_line("MSP",id,edge.stack,edge.deepest,
                      (uint32_t)((uintptr_t)&_estack-ceiling));
}
