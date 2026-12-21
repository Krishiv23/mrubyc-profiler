# Normal firmware builds use reviewed bytecode. Never regenerate based on mtime.
NAMES := bench_arithmetic bench_control bench_method bench_preempt bench_yield
INPUTS := $(addsuffix .rb,$(NAMES)) $(addsuffix .c,$(NAMES)) ../mrubyc_src/mrblib.c

.PHONY: all verify regenerate
all: verify

verify: $(INPUTS) workloads.sha256
	@sha256sum $(INPUTS) | cmp - workloads.sha256 || { echo "Workload digest mismatch. Review Ruby and generated C inputs." >&2; exit 1; }
	@echo "Verified reviewed workload inputs"

# Explicit generation always writes to a new user-selected directory.
regenerate:
	@set -eu; \
	case "$(MRBC)" in /*) ;; *) echo "Set MRBC to an absolute executable path" >&2; exit 1;; esac; \
	test -n "$(MRBC)" && test -x "$(MRBC)" && test -f "$(MRBC)" || { echo "Set MRBC to the mrbc executable path" >&2; exit 1; }; \
	test -n "$(MRBC_SHA256)" && test "$$(sha256sum "$(MRBC)" | cut -d' ' -f1)" = "$(MRBC_SHA256)" || { echo "Missing or incorrect MRBC_SHA256" >&2; exit 1; }; \
	test -n "$(OUT)" || { echo "Set OUT to a new directory" >&2; exit 1; }; \
	mkdir -- "$(OUT)"; \
	sha256sum "$(MRBC)"; "$(MRBC)" --version; \
	for name in $(NAMES); do \
	  "$(MRBC)" -B"$$name" -o"$(OUT)/$$name.c" "$$name.rb"; \
	done
