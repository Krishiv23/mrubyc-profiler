/* Native only. Use the existing serializer and simulator, then read Ruby globals
 * after the scheduler window, reconciliation and emission have all closed. */
#define main stage2_fixture_main
#include "../stage2/test_report.c"
#undef main
#include "global.h"

static long result(const char *name)
{
    mrbc_value *v = mrbc_get_global(mrbc_str_to_symid(name));
    CHECK(v && mrbc_type(*v) == MRBC_TT_INTEGER);
    return (long)mrbc_integer(*v);
}

int main(void)
{
    CHECK(fread(plan, 1, 38, stdin) == 38 && fgetc(stdin) == EOF);
    CHECK(!memcmp(plan + 32, "007fB\n", 6));
    index_file = fopen("index.txt", "wx");
    CHECK(index_file);
    open_raw("application");
    step = 1;
    start_mrubyc();
    CHECK(saw_end && profile.phase == PROFILE_FREE && !profile.data.memory.errors);
    CHECK(!fclose(raw) && !fclose(index_file));
    FILE *out = fopen("results.txt", "wx");
    CHECK(out);
    CHECK(fprintf(out, "RESULTS/1 %.32s", plan) > 0);
    const char *names[] = {"$arith_result", "$branch_result", "$score_result",
                           "$yield_result", "$priority_result"};
    for (size_t i = 0; i < sizeof(names)/sizeof(*names); i++) {
        CHECK(fprintf(out, " %ld", result(names[i])) > 0);
    }
    CHECK(fputc('\n', out) != EOF && !fclose(out));
    return 0;
}
