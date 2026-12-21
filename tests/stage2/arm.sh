#!/bin/bash
source tests/stage2/common.sh
set -x
out=$1
shift
mkdir "$out"
arm=(/opt/st/stm32cubeide_*/plugins/*/tools/bin/arm-none-eabi-gcc)
test "${#arm[@]}" -eq 1
bin=$(dirname "$arm")
sha256sum "$arm"
for file; do
 name=$out/$(basename "$file" .c)
 "$arm" -std=gnu11 -Os -fstack-usage -mcpu=cortex-m4 -mfpu=fpv4-sp-d16 -mfloat-abi=hard -mthumb \
    -DUSE_HAL_DRIVER -DSTM32F401xE -Ifirmware/Core/Inc -Ifirmware/Drivers/STM32F4xx_HAL_Driver/Inc \
    -Ifirmware/Drivers/CMSIS/Device/ST/STM32F4xx/Include -Ifirmware/Drivers/CMSIS/Include \
    -Wall -Werror -DNDEBUG -DMRBC_RUNTIME_DEBUG=0 "${summary[@]}" ${PROFILE_TEST_FLAGS:-} -c "$file" -o "$name.o"
 "$bin/arm-none-eabi-objdump" -dr "$name.o" >"$name.asm"
 cat "$name.su"
done
"$bin/arm-none-eabi-size" "$out"/*.o
