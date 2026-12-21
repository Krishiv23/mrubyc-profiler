#!/bin/bash
set -euo pipefail
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=.:prototypes/stage1:studio/src
out=$1
mkdir "$out"
set -x
python3 -B -m unittest discover -s tests/stage0 -p 'test_*.py' -v
python3 -B -m unittest discover -s prototypes/stage1 -p 'test_*.py' -v
bash stage1_results/s1_contract01/s1.1/test.sh "$out/oracle"
python3 -B tests/stage2/test_config.py -v
python3 -B tests/stage0/check_build_isolation.py /home/zuflucht/mruby/mruby-compiler/bin/mrbc ae589e7889863f1ae74268a0354e0f661675b00fa69d54f3afce3c4d0b018028
python3 -B run_profiler_build_matrix.py --dry-run --configs 0000000,1111110 --save-elf --report "$out/dry-run.txt"
