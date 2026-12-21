#include "mrubyc.h"
unsigned calls;
int mrbc_vm_run(mrbc_vm *vm) {
    calls++;
    return vm == NULL;
}
