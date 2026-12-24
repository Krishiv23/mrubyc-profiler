/* Same mock counter and port as Stage 2. One real five-task application per process. */
#define main stage2_fixture_main
#include "../stage2/test_report.c"
#undef main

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
    return 0;
}
