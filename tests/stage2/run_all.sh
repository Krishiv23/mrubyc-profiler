#!/bin/bash
# Run from the repository root with a fresh evidence directory.
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1
out=$1
mkdir "$out"
run_group() {
    local tag="$1" rc=0
    shift
    printf '%s ' "$tag"
    printf '%q ' "$@"
    "$@" > "$out/$tag.log" 2>&1 || rc=$?
    echo "exit=$rc"
    if [[ $rc != 0 ]]; then tail -35 "$out/$tag.log"; exit "$rc"; fi
    grep '^PASS' "$out/$tag.log" || true
    if grep -nE 'runtime error:|ERROR: (AddressSanitizer|LeakSanitizer)|SUMMARY: (AddressSanitizer|UndefinedBehaviorSanitizer)' "$out/$tag.log"; then exit 1; fi
}
for suite in pair clock tasks memory; do
    run_group "$suite" bash "tests/stage2/run_$suite.sh" "$out/$suite"
done
run_group emitter python3 -B tests/stage2/build_reports.py "$out/generated"
run_group decode python3 -B tests/stage2/check_reports.py "$out/generated" "$out/decoded"
