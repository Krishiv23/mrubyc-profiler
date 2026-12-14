/*
 * memory_report.c
 *
 *  Created on: Nov 20, 2026
 *      Author: zuflucht
 */


#include <stdio.h>
#include "../mrubyc_src/alloc.h"
#include "memory_report.h"

static struct MRBC_ALLOC_STATISTICS before;
static struct MRBC_ALLOC_STATISTICS after;
static struct MRBC_ALLOC_EVENT_STATS events_before;
static struct MRBC_ALLOC_EVENT_STATS events_after;

//mod
static unsigned int walked_before;
static unsigned int walked_after;


void mrbc_memory_report_start(void)
{
	mrbc_alloc_statistics(&before);

	mrbc_alloc_event_profile_sync_live();
	mrbc_alloc_event_profile_get(&events_before);

	walked_before = mrbc_alloc_calculate_live_usable_bytes();
}


void mrbc_memory_report_finish(void)
{
	//mod
	walked_after = mrbc_alloc_calculate_live_usable_bytes();
	//--

    mrbc_alloc_statistics(&after);

    mrbc_alloc_event_profile_get(&events_after);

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

    printf("Fragmentation: %u -> %u\r\n",
           before.fragmentation, after.fragmentation);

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

    //mod
    printf("Block-walk usable:     %u -> %u bytes\r\n",
           walked_before, walked_after);

    printf("---------------------------------\r\n");
}
