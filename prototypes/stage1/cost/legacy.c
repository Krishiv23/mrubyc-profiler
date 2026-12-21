/* Native-only observation of legacy statistics. Substitute a host clock for DWT. */
#include <stdint.h>
#include <time.h>
#include <stdlib.h>
#include "profiler_config.h"
#if MRBC_ENABLE_TASK_PROFILING
struct counter { uint32_t CYCCNT; };
static struct counter *host_dwt(void) {
    static struct counter substitute;
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts)) abort();
    substitute.CYCCNT = (uint32_t)((uint64_t)ts.tv_sec * 1000000000u + ts.tv_nsec);
    return &substitute;
}
#define DWT (host_dwt())
/* Single translation unit so the observer can read internal counters after stop. */
#include "task_profiler.c"

unsigned legacy_result(unsigned *done) {
    *done = 0;
    if (registered_task_count != 5 || total_dispatches != wrapper_matches) abort();
    for (unsigned i=0;i<5;i++) *done += task_stats[i].normal_stop_count;
    return total_dispatches;
}
#endif
