# Source from the project root. Keep production instrumentation under test.
set -euo pipefail
app=firmware/Core/mrubyc
src=firmware/Core/mrubyc_src
testdir=tests/stage2
off=(-DMRBC_ENABLE_OPCODE_COUNTING=0 -DMRBC_ENABLE_OPCODE_CYCLE_PROFILING=0
     -DMRBC_ENABLE_TASK_PROFILING=0 -DMRBC_ENABLE_SCHEDULER_PROFILING=0
     -DMRBC_ENABLE_ALLOC_EVENT_PROFILING=0 -DMRBC_ENABLE_MEMORY_REPORT=0
     -DMRBC_ENABLE_MEMORY_VALIDATION=0)
summary=("${off[@]}" -DMRBC_PROFILE_MODE=1 -DMRBC_PROFILE_MASK=127
         -DMRBC_PROFILE_TAG=p1111111111111111111111111111111111111111111111111111111111111111)
native=(-std=c11 -D_POSIX_C_SOURCE=200809L -DMRBC_PROFILE_HOST=1 -Itests/stage0/host -I"$app" -I"$src"
        -ffunction-sections -fdata-sections -fno-pie -no-pie -Wl,--gc-sections
        -O1 -g -fsanitize=address,undefined -fno-sanitize-recover=all -Wall -Wextra)
