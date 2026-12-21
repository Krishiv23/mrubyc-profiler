#!/bin/bash
# New captures only. No original project import, sealed image builds or reuse.
set -euo pipefail
export GIT_OPTIONAL_LOCKS=0 PYTHONDONTWRITEBYTECODE=1
out=$1
mkdir "$out"
failures=0
capture() {
    local label="$1" rc=0
    shift
    local cmd=(python3 -B firmware_provenance.py capture "$out/$label" "$@")
    {
        printf '%q ' "${cmd[@]}"; echo
        date -u +%FT%TZ
        "${cmd[@]}" || rc=$?
        echo "exit=$rc"
        date -u +%FT%TZ
    } > "$out/$label.log" 2>&1
    echo "$label"
    tail -4 "$out/$label.log"
    if ((rc)); then
        failures=$((failures+1))
        # A detected original input change is a stop condition.
        if grep -q "working firmware changed" "$out/$label.log"; then exit 1; fi
    fi
}
capture qualification --profile SUMMARY --experiment qualification
capture off --profile OFF
capture summary --profile SUMMARY
capture pair-off --profile OFF --experiment pair
capture pair-summary --profile SUMMARY --experiment pair
capture minimal --profile SUMMARY --profile-mask 3
for mode in Release Debug; do
    capture "$mode-C-off" --mode "$mode" --profile OFF --runtime-policy C
    capture "$mode-C-summary" --mode "$mode" --profile SUMMARY --runtime-policy C
    capture "$mode-legacy" --mode "$mode"
done
capture validation --features 0000101
capture repeat-summary --profile SUMMARY
capture repeat-off --profile OFF
echo "failures=$failures"
test "$failures" = 0
