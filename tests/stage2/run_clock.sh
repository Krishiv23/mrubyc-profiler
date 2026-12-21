#!/bin/bash
source tests/stage2/common.sh
set -x
out=$1
mkdir "$out"
# The same vectors, linked to the production object, without mutating the oracle.
sed 's/#include "timebase.h"/#include "profile_clock.h"/' prototypes/stage1/test_timebase.c >"$out/vectors.c"
for mode in assertions ndebug; do
    flags=()
    if [[ $mode == ndebug ]]; then flags+=(-DNDEBUG); fi
    cc "${native[@]}" "${flags[@]}" "${summary[@]}" -Werror -Wno-error=unused-parameter "$app/profile_clock.c" "$out/vectors.c" -o "$out/counter-$mode"
    "$out/counter-$mode"
    cc "${native[@]}" "${flags[@]}" "${summary[@]}" -Werror -Wno-error=unused-parameter "$app/profile_clock.c" "$app/profile_session.c" "$app/profile_memory.c" "$app/profile_tasks.c" "$testdir/inventory.c" \
       "$testdir/port.c" "$testdir/test_session.c" -o "$out/session-$mode"
    "$out/session-$mode"
done
cc -I"$testdir/registers" "${native[@]}" -UMRBC_PROFILE_HOST "${summary[@]}" -Werror -Wno-error=unused-parameter \
   "$app/profile_stm32.c" "$testdir/test_registers.c" -o "$out/registers"
"$out/registers"
