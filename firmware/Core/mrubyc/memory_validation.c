#include "../mrubyc_src/profiler_config.h"

#if MRBC_ENABLE_MEMORY_VALIDATION

#include <stdint.h>
#include <stdio.h>
#include <string.h>

#include "../mrubyc_src/alloc.h"
#include "memory_validation.h"

static unsigned int validation_failures;
static unsigned int baseline_live;

static void validation_expect(const char *name, int condition)
{
    printf("[MEMTEST] %-30s %s\r\n",
           name, condition ? "PASS" : "FAIL");

    if (!condition) {
        validation_failures++;
    }
}

static void validation_check_live(const char *stage)
{
    struct MRBC_ALLOC_EVENT_STATS stats;

    mrbc_alloc_event_profile_get(&stats);

    unsigned int walked =
        mrbc_alloc_calculate_live_usable_bytes();

    int live_matches =
        stats.live_usable_bytes == walked;

    int errors_unchanged =
        stats.accounting_errors == 0;

    int ok = live_matches && errors_unchanged;

    printf("[MEMTEST] %-30s event=%u walk=%u %s\r\n",
           stage,
           stats.live_usable_bytes,
           walked,
           ok ? "PASS" : "FAIL");

    if (!ok) {
        validation_failures++;
    }
}

static void fill_pattern(uint8_t *ptr, unsigned int length,
                         uint8_t seed)
{
    for (unsigned int i = 0; i < length; i++) {
        ptr[i] = (uint8_t)(seed + i);
    }
}

static int verify_pattern(const uint8_t *ptr,
                          unsigned int length,
                          uint8_t seed)
{
    for (unsigned int i = 0; i < length; i++) {
        if (ptr[i] != (uint8_t)(seed + i)) {
            return 0;
        }
    }

    return 1;
}

unsigned int mrbc_memory_validation_run(void)
{
	unsigned int growth_moved = 0;
    struct MRBC_ALLOC_EVENT_STATS before;
    struct MRBC_ALLOC_EVENT_STATS after;

    validation_failures = 0;

    printf("\r\n========== MEMORY VALIDATION ==========\r\n");

    /*
     * Capture the state after benchmark tasks have been created.
     * Do not synchronize here: we want to detect any existing
     * discrepancy rather than silently correct it.
     */
    mrbc_alloc_event_profile_get(&before);

    baseline_live =
        mrbc_alloc_calculate_live_usable_bytes();

    validation_expect("Initial accounting errors == 0",
                      before.accounting_errors == 0);
    validation_expect("Initial allocation failures == 0",
                      before.failures == 0);

    validation_expect(
        "Initial live accounting",
        before.live_usable_bytes == baseline_live
    );

    validation_check_live("Initial baseline");

    /* Do not mutate a pool with an unhealthy accounting baseline. */
    if (validation_failures != 0) goto report_result;

    /*
     * TEST 1: Single allocation and free.
     */
    {
        void *ptr = mrbc_raw_alloc(64);

        validation_expect("Allocate 64 bytes", ptr != NULL);

        if (ptr != NULL) {
            memset(ptr, 0xA5, 64);

            validation_check_live("After single allocation");

            mrbc_raw_free(ptr);

            validation_check_live("After single free");
        }
    }

    /*
     * TEST 2: Multiple simultaneous allocations.
     */
    {
        const unsigned int sizes[3] = {32, 96, 160};
        void *blocks[3] = {NULL, NULL, NULL};

        for (unsigned int i = 0; i < 3; i++) {
            blocks[i] = mrbc_raw_alloc(sizes[i]);

            if (blocks[i] == NULL) {
                validation_expect("Multiple allocation", 0);
                break;
            }

            memset(blocks[i], (int)(0x30 + i), sizes[i]);

            validation_check_live("Multiple allocation");
        }

        for (int i = 2; i >= 0; i--) {
            if (blocks[i] != NULL) {
                mrbc_raw_free(blocks[i]);
                validation_check_live("Multiple free");
            }
        }
    }

    /*
     * TEST 3: realloc(NULL, size), followed by realloc(ptr, 0).
     */
    {
        void *ptr = mrbc_raw_realloc(NULL, 64);

        validation_expect("realloc(NULL, 64)", ptr != NULL);

        if (ptr != NULL) {
            memset(ptr, 0x5A, 64);

            validation_check_live("After realloc NULL");

            void *result = mrbc_raw_realloc(ptr, 0);

            validation_expect("realloc(ptr, 0) returns NULL",
                              result == NULL);

            if (result != NULL) {
                mrbc_raw_free(result);
            }

            validation_check_live("After realloc zero");
        }
    }

    /*
     * TEST 4: In-place growth and shrinking.
     *
     * At this point the previous allocations have been freed.
     * The allocation should be followed by a sufficiently large
     * free block, allowing expansion in place.
     */
    {
        uint8_t *ptr = mrbc_raw_alloc(32);

        validation_expect("Allocate for in-place realloc",
                          ptr != NULL);

        if (ptr != NULL) {
            fill_pattern(ptr, 32, 0x40);

            validation_check_live("Before realloc growth");

            uint8_t *grown = mrbc_raw_realloc(ptr, 512);

            validation_expect("Realloc growth succeeded",
                              grown != NULL);

            if (grown != NULL) {
            	growth_moved = (grown != ptr);

                validation_expect("Growth preserved data",
                                  verify_pattern(grown, 32, 0x40));

                ptr = grown;

                validation_check_live("After realloc growth");

                uint8_t *shrunk = mrbc_raw_realloc(ptr, 48);

                validation_expect("Realloc shrink succeeded",
                                  shrunk != NULL);

                if (shrunk != NULL) {
                    validation_expect("Shrink stayed in place",
                                      shrunk == ptr);

                    validation_expect("Shrink preserved data",
                                      verify_pattern(shrunk, 32, 0x40));

                    ptr = shrunk;

                    validation_check_live("After realloc shrink");

                    mrbc_raw_free(ptr);

                    validation_check_live("After resize cleanup");
                }
            }
        }
    }

    /*
     * TEST 5: Forced moving realloc.
     *
     * Keep the blocker allocated so the first block cannot expand
     * into its adjacent physical block.
     */
    {
        uint8_t *ptr = mrbc_raw_alloc(32);
        void *blocker = mrbc_raw_alloc(32);

        validation_expect("Allocate moving-realloc blocks",
                          ptr != NULL && blocker != NULL);

        if (ptr != NULL && blocker != NULL) {
            fill_pattern(ptr, 32, 0x80);

            validation_check_live("Before moving realloc");

            uint8_t *moved = mrbc_raw_realloc(ptr, 512);

            validation_expect("Moving realloc succeeded",
                              moved != NULL);

            if (moved != NULL) {
                validation_expect("Pointer actually moved",
                                  moved != ptr);

                validation_expect("Moving realloc preserved data",
                                  verify_pattern(moved, 32, 0x80));

                validation_check_live("After moving realloc");

                mrbc_raw_free(blocker);
                validation_check_live("After blocker free");

                mrbc_raw_free(moved);
                validation_check_live("After moved block free");
            } else {
                /*
                 * Do not free ptr here: the allocator's failed
                 * moving-realloc path needs separate safety work.
                 */
                mrbc_raw_free(blocker);
            }
        } else {
            if (ptr != NULL) mrbc_raw_free(ptr);
            if (blocker != NULL) mrbc_raw_free(blocker);
        }
    }

    /*
     * FINAL CHECKS
     */
    mrbc_alloc_event_profile_get(&after);

    unsigned int allocations =
        after.allocations - before.allocations;

    unsigned int frees =
        after.frees - before.frees;

    unsigned int reallocations =
        after.reallocations - before.reallocations;

    unsigned int failures =
        after.failures - before.failures;

    unsigned int requested_bytes =
        after.successful_requested_bytes -
        before.successful_requested_bytes;

    printf("\r\n--- VALIDATION EVENT TOTALS ---\r\n");

    printf("Allocations:       %u\r\n", allocations);
    printf("Frees:             %u\r\n", frees);
    printf("Reallocations:     %u\r\n", reallocations);
    printf("Failures:          %u\r\n", failures);
    printf("Requested bytes:   %u\r\n", requested_bytes);

    unsigned int expected_operations = 9 + growth_moved;

    validation_expect("Allocation count matches",
                      allocations == expected_operations);

    validation_expect("Free count matches",
                      frees == expected_operations);

    validation_expect("Reallocation count == 5",
                      reallocations == 5);

    validation_expect("Allocation failures == 0",
                      failures == 0);

    validation_expect("Requested bytes == 1584",
                      requested_bytes == 1584);

    validation_check_live("Final live accounting");

    unsigned int final_live =
        mrbc_alloc_calculate_live_usable_bytes();

    validation_expect("Live memory restored to baseline",
                      final_live == baseline_live);

report_result:
    printf("\r\n=======================================\r\n");

    printf("MEMORY VALIDATION: %s (%u failures)\r\n",
           validation_failures == 0 ? "PASS" : "FAIL",
           validation_failures);

    printf("=======================================\r\n");
    return validation_failures;
}

#endif /* MRBC_ENABLE_MEMORY_VALIDATION */
