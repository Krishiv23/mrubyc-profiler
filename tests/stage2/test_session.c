#include "port.h"
#include <string.h>

static profile_handle start(enum profile_service service)
{
    static char token[33];
    static unsigned n = 5;
    CHECK(snprintf(token, sizeof token, "%032x", ++n) == 32);
    profile_handle h = profile_prepare(token, 3, service);
    CHECK(h && !profile_prepare(TOKEN, 3, service));
    CHECK(!profile_finish(h,0) && !profile_begin(h+1));
    return h;
}
static void close_session(profile_handle h, enum tb_status expected)
{
    CHECK(!profile_release(h) && !profile_begin(h) && !profile_finish(h+1,0));
    CHECK(!profile_snapshot(h));
    CHECK(profile_finish(h,2));
    const struct profile_data *d = profile_snapshot(h);
    CHECK(d && d->outcome == 2 && d->clock.state == expected);
    CHECK(!profile_finish(h,0) && !profile_snapshot(h-1));
    profile_invalidate(TB_RESET);
    CHECK(d->clock.state == expected && profile_release(h));
    CHECK(!profile_snapshot(h) && !profile_release(h));
}
int main(void)
{
    CHECK(!profile_begin(0) && !profile_release(0) && !profile_snapshot(0));
    CHECK(!profile_prepare(NULL, 3, PROFILE_EXTENDED));
    CHECK(!profile_prepare("", 3, PROFILE_EXTENDED));
    CHECK(!profile_prepare("00000000000000000000000000000000", 3, PROFILE_EXTENDED));
    CHECK(!profile_prepare("0000000000000000000000000000000g", 3, PROFILE_EXTENDED));
    CHECK(!profile_prepare(TOKEN, 11, PROFILE_EXTENDED));
    CHECK(!profile_prepare(TOKEN, 128, PROFILE_EXTENDED));
    CHECK(!profile_prepare(TOKEN, 3, (enum profile_service)-1));
    CHECK(profile_release(profile_prepare(TOKEN, 3, PROFILE_BOUNDED)));
    CHECK(!profile_prepare(TOKEN, 3, PROFILE_BOUNDED));
    profile_handle h = start(PROFILE_BOUNDED);
    refused = true;
    CHECK(!profile_begin(h) && !acquisitions && !releases && profile_release(h));
    refused = false;
    h = start(PROFILE_BOUNDED);
    hz--;
    CHECK(!profile_begin(h) && acquisitions == releases && profile_release(h));
    hz++;
    puts("PASS refusal, policy, ownership and stale tokens");
    mask = 1;
    h = start(PROFILE_EXTENDED);
    CHECK(profile_begin(h) && mask);
    for (unsigned i=0;i<500;i++) {
        ticks += PROFILE_EXT_GAP;
        profile_heartbeat();
    }
    CHECK(profile.data.clock.elapsed == 500ULL*PROFILE_EXT_GAP && mask);
    close_session(h, TB_CLOSED);
    CHECK(mask);
    mask = 0;
    h = start(PROFILE_EXTENDED);
    CHECK(profile_begin(h));
    ticks += PROFILE_EXT_GAP+1;
    profile_heartbeat();
    profile_invalidate(TB_RESET);
    close_session(h, TB_GAP);
    h = start(PROFILE_EXTENDED);
    CHECK(profile_begin(h));
    recurse = true;
    profile_heartbeat();
    close_session(h, TB_DISCONTINUITY);
    CHECK(!mask);
    puts("PASS repeated wraps, exact gap, missing heartbeat and reentry");
    h = start(PROFILE_BOUNDED);
    CHECK(profile_begin(h));
    ticks += UINT32_MAX;
    profile_heartbeat();
    CHECK(!profile.data.clock.elapsed);
    close_session(h, TB_CLOSED);
    h = start(PROFILE_BOUNDED);
    CHECK(profile_begin(h));
    ticks += UINT32_MAX;
    CHECK(profile_now() == UINT32_MAX);
    ticks++;
    close_session(h, TB_GAP);
    h = start(PROFILE_UNQUALIFIED);
    CHECK(profile_begin(h));
    close_session(h, TB_DISCONTINUITY);
    for (int r=TB_GAP;r<=TB_OVERFLOW;r++) {
        h = start(PROFILE_EXTENDED);
        CHECK(profile_begin(h));
        profile_invalidate((enum tb_status)r);
        profile_invalidate(TB_GAP);
        close_session(h,(enum tb_status)r);
    }
    CHECK(acquisitions == releases && !mask);
    printf("PASS independent validity, lifecycle and %u balanced leases\n", releases);
}
