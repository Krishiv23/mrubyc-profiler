#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <setjmp.h>
#include "vm_config.h"
#include "alloc.h"

static _Alignas(8) unsigned char pool[4096];
static jmp_buf fatal;
static unsigned char *original;
static unsigned int live_before;
static int armed;
void Error_Handler(void) {
    if (!armed) abort();
    longjmp(fatal, 1);
}
static void check(int ok, const char *msg) {
    if (!ok) { fprintf(stderr, "FAIL: %s\n", msg); exit(1); }
}
int main(int argc, char **argv) {
    int moving = argc > 1 && strcmp(argv[1], "moving") == 0;
    mrbc_init_alloc(pool, sizeof pool);
    original = mrbc_raw_alloc(124);
    check(original != NULL, "initial allocation");
    memset(original, 0x5a, 124);
    check(mrbc_raw_alloc(124) != NULL, "adjacent blocker");
#if MRBC_ENABLE_ALLOC_EVENT_PROFILING
    live_before = mrbc_alloc_calculate_live_usable_bytes();
#endif
    armed = 1;
    if (setjmp(fatal) == 0) {
        if (moving) (void)mrbc_raw_realloc(original, 4092);
        else (void)mrbc_raw_alloc(4092);
        check(0, "allocation failure returned instead of entering fatal handler");
    }
    armed = 0;
    for (unsigned i = 0; i < 124; ++i) check(original[i] == 0x5a, "original payload preserved");
#if MRBC_ENABLE_ALLOC_EVENT_PROFILING
    struct MRBC_ALLOC_EVENT_STATS stats;
    mrbc_alloc_event_profile_get(&stats);
    check(stats.failures == 1, "one allocation failure");
    check(stats.live_usable_bytes == live_before, "live bytes unchanged");
    check(mrbc_alloc_calculate_live_usable_bytes() == live_before, "block walk unchanged");
#endif
    printf("PASS: %s exhaustion enters fatal handler\n", moving ? "moving realloc" : "ordinary allocation");
    return 0;
}
