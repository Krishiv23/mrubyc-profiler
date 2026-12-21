#include "../mrubyc/profile_config.h"
#if MRBC_PROFILE_MODE == PROFILE_LEGACY
#include "main.h"

#include <stdint.h>

#include <stdio.h>

#include "../mrubyc_src/opcode.h"

#include "../mrubyc/opcode_cycle_profiler.h"

// LookUp Table

#if MRBC_ENABLE_OPCODE_COUNTING || MRBC_ENABLE_OPCODE_CYCLE_PROFILING

static const char * const opcode_names[OP_STOP + 1] = {

    [OP_NOP]        = "OP_NOP",

    [OP_MOVE]       = "OP_MOVE",

    [OP_LOADL]      = "OP_LOADL",

    [OP_LOADI8]     = "OP_LOADI8",

    [OP_LOADINEG]   = "OP_LOADINEG",

    [OP_LOADI__1]   = "OP_LOADI__1",

    [OP_LOADI_0]    = "OP_LOADI_0",

    [OP_LOADI_1]    = "OP_LOADI_1",

    [OP_LOADI_2]    = "OP_LOADI_2",

    [OP_LOADI_3]    = "OP_LOADI_3",

    [OP_LOADI_4]    = "OP_LOADI_4",

    [OP_LOADI_5]    = "OP_LOADI_5",

    [OP_LOADI_6]    = "OP_LOADI_6",

    [OP_LOADI_7]    = "OP_LOADI_7",

    [OP_LOADI16]    = "OP_LOADI16",

    [OP_LOADI32]    = "OP_LOADI32",

    [OP_LOADSYM]    = "OP_LOADSYM",

    [OP_LOADNIL]    = "OP_LOADNIL",

    [OP_LOADSELF]   = "OP_LOADSELF",

    [OP_LOADTRUE]   = "OP_LOADTRUE",

    [OP_LOADFALSE]  = "OP_LOADFALSE",

    [OP_GETGV]      = "OP_GETGV",

    [OP_SETGV]      = "OP_SETGV",

    [OP_GETSV]      = "OP_GETSV",

    [OP_SETSV]      = "OP_SETSV",

    [OP_GETIV]      = "OP_GETIV",

    [OP_SETIV]      = "OP_SETIV",

    [OP_GETCV]      = "OP_GETCV",

    [OP_SETCV]      = "OP_SETCV",

    [OP_GETCONST]   = "OP_GETCONST",

    [OP_SETCONST]   = "OP_SETCONST",

    [OP_GETMCNST]   = "OP_GETMCNST",

    [OP_SETMCNST]   = "OP_SETMCNST",

    [OP_GETUPVAR]   = "OP_GETUPVAR",

    [OP_SETUPVAR]   = "OP_SETUPVAR",

    [OP_GETIDX]     = "OP_GETIDX",

    [OP_GETIDX0]    = "OP_GETIDX0",

    [OP_SETIDX]     = "OP_SETIDX",

    [OP_JMP]        = "OP_JMP",

    [OP_JMPIF]      = "OP_JMPIF",

    [OP_JMPNOT]     = "OP_JMPNOT",

    [OP_JMPNIL]     = "OP_JMPNIL",

    [OP_JMPUW]      = "OP_JMPUW",

    [OP_EXCEPT]     = "OP_EXCEPT",

    [OP_RESCUE]     = "OP_RESCUE",

    [OP_RAISEIF]    = "OP_RAISEIF",

    [OP_MATCHERR]   = "OP_MATCHERR",

    [OP_SSEND]      = "OP_SSEND",

    [OP_SSEND0]     = "OP_SSEND0",

    [OP_SSENDB]     = "OP_SSENDB",

    [OP_SEND]       = "OP_SEND",

    [OP_SEND0]      = "OP_SEND0",

    [OP_SENDB]      = "OP_SENDB",

    [OP_CALL]       = "OP_CALL",

    [OP_BLKCALL]    = "OP_BLKCALL",

    [OP_SUPER]      = "OP_SUPER",

    [OP_ARGARY]     = "OP_ARGARY",

    [OP_ENTER]      = "OP_ENTER",

    [OP_KEY_P]      = "OP_KEY_P",

    [OP_KEYEND]     = "OP_KEYEND",

    [OP_KARG]       = "OP_KARG",

    [OP_RETURN]     = "OP_RETURN",

    [OP_RETURN_BLK] = "OP_RETURN_BLK",

    [OP_RETSELF]    = "OP_RETSELF",

    [OP_RETNIL]     = "OP_RETNIL",

    [OP_RETTRUE]    = "OP_RETTRUE",

    [OP_RETFALSE]   = "OP_RETFALSE",

    [OP_BREAK]      = "OP_BREAK",

    [OP_BLKPUSH]    = "OP_BLKPUSH",

    [OP_ADD]        = "OP_ADD",

    [OP_ADDI]       = "OP_ADDI",

    [OP_SUB]        = "OP_SUB",

    [OP_SUBI]       = "OP_SUBI",

    [OP_ADDILV]     = "OP_ADDILV",

    [OP_SUBILV]     = "OP_SUBILV",

    [OP_MUL]        = "OP_MUL",

    [OP_DIV]        = "OP_DIV",

    [OP_EQ]         = "OP_EQ",

    [OP_LT]         = "OP_LT",

    [OP_LE]         = "OP_LE",

    [OP_GT]         = "OP_GT",

    [OP_GE]         = "OP_GE",

    [OP_ARRAY]      = "OP_ARRAY",

    [OP_ARRAY2]     = "OP_ARRAY2",

    [OP_ARYCAT]     = "OP_ARYCAT",

    [OP_ARYPUSH]    = "OP_ARYPUSH",

    [OP_ARYSPLAT]   = "OP_ARYSPLAT",

    [OP_AREF]       = "OP_AREF",

    [OP_ASET]       = "OP_ASET",

    [OP_APOST]      = "OP_APOST",

    [OP_INTERN]     = "OP_INTERN",

    [OP_SYMBOL]     = "OP_SYMBOL",

    [OP_STRING]     = "OP_STRING",

    [OP_STRCAT]     = "OP_STRCAT",

    [OP_HASH]       = "OP_HASH",

    [OP_HASHADD]    = "OP_HASHADD",

    [OP_HASHCAT]    = "OP_HASHCAT",

    [OP_LAMBDA]     = "OP_LAMBDA",

    [OP_BLOCK]      = "OP_BLOCK",

    [OP_METHOD]     = "OP_METHOD",

    [OP_RANGE_INC]  = "OP_RANGE_INC",

    [OP_RANGE_EXC]  = "OP_RANGE_EXC",

    [OP_OCLASS]     = "OP_OCLASS",

    [OP_CLASS]      = "OP_CLASS",

    [OP_MODULE]     = "OP_MODULE",

    [OP_EXEC]       = "OP_EXEC",

    [OP_DEF]        = "OP_DEF",

    [OP_TDEF]       = "OP_TDEF",

    [OP_SDEF]       = "OP_SDEF",

    [OP_ALIAS]      = "OP_ALIAS",

    [OP_UNDEF]      = "OP_UNDEF",

    [OP_SCLASS]     = "OP_SCLASS",

    [OP_TCLASS]     = "OP_TCLASS",

    [OP_DEBUG]      = "OP_DEBUG",

    [OP_ERR]        = "OP_ERR",

    [OP_EXT1]       = "OP_EXT1",

    [OP_EXT2]       = "OP_EXT2",

    [OP_EXT3]       = "OP_EXT3",

    [OP_STOP]       = "OP_STOP"

};

#endif

#if MRBC_ENABLE_OPCODE_COUNTING
extern volatile uint32_t mrbc_opcode_fetch_count[256];
#endif

static void print_u64(uint64_t value)
{
    char buffer[21];
    int i = 20;

    buffer[i] = '\0';

    do {
        buffer[--i] = '0' + (value % 10);
        value /= 10;
    } while (value > 0);

    printf("%s", &buffer[i]);
}

#if MRBC_ENABLE_OPCODE_CYCLE_PROFILING
static void print_x100(uint64_t value)
{
    print_u64(value / 100);
    printf(".");
    if ((value % 100) < 10) {
        printf("0");
    }
    print_u64(value % 100);
}
#endif

void opcode_report(uint32_t total_cycles)
{
    uint64_t execution_time_us = 0;

    if (SystemCoreClock != 0) {
        execution_time_us =
            ((uint64_t)total_cycles * 1000000ULL) / SystemCoreClock;
    }

    printf("\r\n========== MRUBY/C PROFILER ==========\r\n");
    printf("System clock:        %lu Hz\r\n",
           (unsigned long)SystemCoreClock);

    printf("Total cycles:        ");
    print_u64(total_cycles);
    printf("\r\n");

    printf("Execution time:      ");
    print_u64(execution_time_us);
    printf(" us\r\n");

#if MRBC_ENABLE_OPCODE_COUNTING
    uint64_t total_fetches = 0;

    for (int i = 0; i < 256; i++) {
        total_fetches += mrbc_opcode_fetch_count[i];
    }

    printf("Total opcode fetches: ");
    print_u64(total_fetches);
    printf("\r\n");

    printf("\r\n---------- OPCODE DISTRIBUTION ----------\r\n");

    for (int i = 0; i < 256; i++) {
        uint32_t count = mrbc_opcode_fetch_count[i];

        if (count != 0) {
            const char *name =
                (i <= OP_STOP && opcode_names[i] != NULL)
                ? opcode_names[i]
                : "UNKNOWN";
            uint64_t percentage_x100 =
                ((uint64_t)count * 10000ULL) / total_fetches;
            uint64_t fraction;

            printf("%-14s | 0x%02X | %lu | ",
                   name,
                   i,
                   (unsigned long)count);

            print_u64(percentage_x100 / 100);
            fraction = percentage_x100 % 100;

            printf(".");
            if (fraction < 10) {
                printf("0");
            }
            print_u64(fraction);
            printf("%%\r\n");
        }
    }
#else
    printf("Opcode counting: DISABLED\r\n");
    printf("Opcode distribution: DISABLED\r\n");
#endif

#if MRBC_ENABLE_OPCODE_CYCLE_PROFILING
    uint64_t total_opcode_cycles = 0;
    uint64_t total_opcode_samples = 0;

    for (int i = 0; i < 256; i++) {
        total_opcode_cycles += mrbc_opcode_cycle_count[i];
        total_opcode_samples += mrbc_opcode_cycle_sample_count[i];
    }

    printf("\r\n---------- OPCODE CYCLE COST ----------\r\n");
    printf("Measurement: dispatch + handler execution\r\n");
    printf("%-14s | %8s | %12s | %12s | %10s\r\n",
           "OPCODE", "EXECUTIONS", "TOTAL CYCLES",
           "AVG CYCLES", "CYCLE SHARE");

    for (int i = 0; i < 256; i++) {
        uint32_t count = mrbc_opcode_cycle_sample_count[i];
        uint32_t cycles = mrbc_opcode_cycle_count[i];

        if (count == 0) {
            continue;
        }

        const char *name =
            (i <= OP_STOP && opcode_names[i] != NULL)
            ? opcode_names[i]
            : "UNKNOWN";

        uint64_t average_x100 =
            ((uint64_t)cycles * 100ULL) / count;
        uint64_t share_x100 = 0;

        if (total_opcode_cycles != 0) {
            share_x100 =
                ((uint64_t)cycles * 10000ULL) / total_opcode_cycles;
        }

        printf("%-14s | %8lu | ",
               name, (unsigned long)count);
        print_u64(cycles);
        printf(" | ");
        print_x100(average_x100);
        printf(" | ");
        print_x100(share_x100);
        printf("%%\r\n");
    }

    printf("---------------------------------------\r\n");

    printf("Total measured opcode cycles: ");
    print_u64(total_opcode_cycles);
    printf("\r\n");

    printf("Total opcode cycle samples: ");
    print_u64(total_opcode_samples);
    printf("\r\n");

    printf("Average measured opcode cycles: ");

    if (total_opcode_samples != 0) {
        uint64_t average_x100 =
            (total_opcode_cycles * 100ULL) / total_opcode_samples;

        print_x100(average_x100);
        printf("\r\n");
    } else {
        printf("N/A\r\n");
    }
#else
    printf("\r\nOpcode cycle profiling: DISABLED\r\n");
#endif

    printf("========================================\r\n");
}
#endif
