/*
 * memory_report.c
 *
 * Created on: Nov 20, 2026
 * Author: zuflucht
 */

#include <stdio.h>

#include "../mrubyc_src/profiler_config.h"
#include "../mrubyc_src/alloc.h"
#include "memory_report.h"

#if MRBC_ENABLE_MEMORY_REPORT

/* Ordinary memory statistics */
static struct MRBC_ALLOC_STATISTICS before;
static struct MRBC_ALLOC_STATISTICS after;

/* Block-walk validation */
static unsigned int walked_before;
static unsigned int walked_after;

/* Allocation event statistics */
#if MRBC_ENABLE_ALLOC_EVENT_PROFILING

static struct MRBC_ALLOC_EVENT_STATS events_before;
static struct MRBC_ALLOC_EVENT_STATS events_after;

#endif


void mrbc_memory_report_start(void)
{
    /* Capture initial memory state. */
    mrbc_alloc_statistics(&before);

    /* Capture allocation-event baseline. */
#if MRBC_ENABLE_ALLOC_EVENT_PROFILING

    mrbc_alloc_event_profile_sync_live();
    mrbc_alloc_event_profile_get(&events_before);

#endif

    /* Independent block-walk measurement. */
    walked_before = mrbc_alloc_calculate_live_usable_bytes();
}


void mrbc_memory_report_finish(void)
{
    /* Capture final block-walk measurement. */
    walked_after = mrbc_alloc_calculate_live_usable_bytes();

    /* Capture final memory state. */
    mrbc_alloc_statistics(&after);

#if MRBC_ENABLE_ALLOC_EVENT_PROFILING

    mrbc_alloc_event_profile_get(&events_after);

#endif

    /* -------------------------------------------------
     * General memory report
     * ------------------------------------------------- */

    printf("\r\n--- MEMORY PROFILE ---\r\n");

    printf("Total memory : %u -> %u bytes\r\n",
           before.total, after.total);

    printf("Used memory  : %u -> %u bytes\r\n",
           before.used, after.used);

    printf("Free memory  : %u -> %u bytes\r\n",
           before.free, after.free);

    printf("Used delta   : %ld bytes\r\n",
           (long)after.used - (long)before.used);

    printf("Free delta   : %ld bytes\r\n",
           (long)after.free - (long)before.free);

    printf("Used/Free block transitions: %u -> %u\r\n",
           before.fragmentation, after.fragmentation);


    /* -------------------------------------------------
     * Allocation event report
     * ------------------------------------------------- */

#if MRBC_ENABLE_ALLOC_EVENT_PROFILING

    printf("\r\n--- ALLOCATION EVENT PROFILE ---\r\n");

    printf("Successful allocations: %u\r\n",
           events_after.allocations - events_before.allocations);

    printf("Free operations:        %u\r\n",
           events_after.frees - events_before.frees);

    printf("Reallocation calls:     %u\r\n",
           events_after.reallocations - events_before.reallocations);

    printf("Allocation failures:    %u\r\n",
           events_after.failures - events_before.failures);

    printf("Successful request bytes: %u\r\n",
           events_after.successful_requested_bytes -
           events_before.successful_requested_bytes);

    printf("Live usable bytes:      %u -> %u\r\n",
           events_before.live_usable_bytes,
           events_after.live_usable_bytes);

    printf("Peak live usable bytes: %u\r\n",
           events_after.peak_usable_bytes);

    printf("Accounting errors:     %u\r\n",
           events_after.accounting_errors -
           events_before.accounting_errors);

    printf("Live accounting check: %s\r\n",
           events_after.live_usable_bytes == walked_after
           ? "PASS"
           : "MISMATCH");

#endif /* MRBC_ENABLE_ALLOC_EVENT_PROFILING */


    /* -------------------------------------------------
     * Independent block-walk report
     * ------------------------------------------------- */

    printf("Block-walk usable:     %u -> %u bytes\r\n",
           walked_before, walked_after);

    printf("---------------------------------\r\n");
}

#endif /* MRBC_ENABLE_MEMORY_REPORT */
