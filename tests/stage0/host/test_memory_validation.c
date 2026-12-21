#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "alloc.h"
#include "memory_validation.h"

static _Alignas(8) unsigned char pool[30720];
void Error_Handler(void) { abort(); }

int main(int argc, char **argv)
{
    if (argc != 2 || (strcmp(argv[1], "fresh") && strcmp(argv[1], "permanent"))) return 2;
    mrbc_init_alloc(pool, sizeof pool);
    if (!strcmp(argv[1], "permanent")) {
        mrbc_raw_alloc_no_free(64);
        mrbc_raw_alloc_no_free(96);
        mrbc_raw_alloc_no_free(128);
    }
    return mrbc_memory_validation_run() == 0 ? 0 : 1;
}
