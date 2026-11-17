################################################################################
# Automatically-generated file. Do not edit!
# Toolchain: GNU Tools for STM32 (14.3.rel1)
################################################################################

# Add inputs and outputs from these tool invocations to the build variables 
C_SRCS += \
../Core/mrubyc_src/alloc.c \
../Core/mrubyc_src/c_array.c \
../Core/mrubyc_src/c_hash.c \
../Core/mrubyc_src/c_math.c \
../Core/mrubyc_src/c_numeric.c \
../Core/mrubyc_src/c_object.c \
../Core/mrubyc_src/c_proc.c \
../Core/mrubyc_src/c_range.c \
../Core/mrubyc_src/c_string.c \
../Core/mrubyc_src/class.c \
../Core/mrubyc_src/console.c \
../Core/mrubyc_src/error.c \
../Core/mrubyc_src/global.c \
../Core/mrubyc_src/keyvalue.c \
../Core/mrubyc_src/load.c \
../Core/mrubyc_src/mrblib.c \
../Core/mrubyc_src/rrt0.c \
../Core/mrubyc_src/symbol.c \
../Core/mrubyc_src/value.c \
../Core/mrubyc_src/vm.c 

OBJS += \
./Core/mrubyc_src/alloc.o \
./Core/mrubyc_src/c_array.o \
./Core/mrubyc_src/c_hash.o \
./Core/mrubyc_src/c_math.o \
./Core/mrubyc_src/c_numeric.o \
./Core/mrubyc_src/c_object.o \
./Core/mrubyc_src/c_proc.o \
./Core/mrubyc_src/c_range.o \
./Core/mrubyc_src/c_string.o \
./Core/mrubyc_src/class.o \
./Core/mrubyc_src/console.o \
./Core/mrubyc_src/error.o \
./Core/mrubyc_src/global.o \
./Core/mrubyc_src/keyvalue.o \
./Core/mrubyc_src/load.o \
./Core/mrubyc_src/mrblib.o \
./Core/mrubyc_src/rrt0.o \
./Core/mrubyc_src/symbol.o \
./Core/mrubyc_src/value.o \
./Core/mrubyc_src/vm.o 

C_DEPS += \
./Core/mrubyc_src/alloc.d \
./Core/mrubyc_src/c_array.d \
./Core/mrubyc_src/c_hash.d \
./Core/mrubyc_src/c_math.d \
./Core/mrubyc_src/c_numeric.d \
./Core/mrubyc_src/c_object.d \
./Core/mrubyc_src/c_proc.d \
./Core/mrubyc_src/c_range.d \
./Core/mrubyc_src/c_string.d \
./Core/mrubyc_src/class.d \
./Core/mrubyc_src/console.d \
./Core/mrubyc_src/error.d \
./Core/mrubyc_src/global.d \
./Core/mrubyc_src/keyvalue.d \
./Core/mrubyc_src/load.d \
./Core/mrubyc_src/mrblib.d \
./Core/mrubyc_src/rrt0.d \
./Core/mrubyc_src/symbol.d \
./Core/mrubyc_src/value.d \
./Core/mrubyc_src/vm.d 


# Each subdirectory must supply rules for building sources it contributes
Core/mrubyc_src/%.o Core/mrubyc_src/%.su Core/mrubyc_src/%.cyclo: ../Core/mrubyc_src/%.c Core/mrubyc_src/subdir.mk
	arm-none-eabi-gcc "$<" -mcpu=cortex-m4 -std=gnu11 -g3 -DDEBUG -DUSE_HAL_DRIVER -DSTM32F401xE -c -I../Core/Inc -I../Drivers/STM32F4xx_HAL_Driver/Inc -I../Drivers/STM32F4xx_HAL_Driver/Inc/Legacy -I../Drivers/CMSIS/Device/ST/STM32F4xx/Include -I../Drivers/CMSIS/Include -O0 -ffunction-sections -fdata-sections -Wall -fstack-usage -fcyclomatic-complexity -MMD -MP -MF"$(@:%.o=%.d)" -MT"$@" --specs=nano.specs -mfpu=fpv4-sp-d16 -mfloat-abi=hard -mthumb -o "$@"

clean: clean-Core-2f-mrubyc_src

clean-Core-2f-mrubyc_src:
	-$(RM) ./Core/mrubyc_src/alloc.cyclo ./Core/mrubyc_src/alloc.d ./Core/mrubyc_src/alloc.o ./Core/mrubyc_src/alloc.su ./Core/mrubyc_src/c_array.cyclo ./Core/mrubyc_src/c_array.d ./Core/mrubyc_src/c_array.o ./Core/mrubyc_src/c_array.su ./Core/mrubyc_src/c_hash.cyclo ./Core/mrubyc_src/c_hash.d ./Core/mrubyc_src/c_hash.o ./Core/mrubyc_src/c_hash.su ./Core/mrubyc_src/c_math.cyclo ./Core/mrubyc_src/c_math.d ./Core/mrubyc_src/c_math.o ./Core/mrubyc_src/c_math.su ./Core/mrubyc_src/c_numeric.cyclo ./Core/mrubyc_src/c_numeric.d ./Core/mrubyc_src/c_numeric.o ./Core/mrubyc_src/c_numeric.su ./Core/mrubyc_src/c_object.cyclo ./Core/mrubyc_src/c_object.d ./Core/mrubyc_src/c_object.o ./Core/mrubyc_src/c_object.su ./Core/mrubyc_src/c_proc.cyclo ./Core/mrubyc_src/c_proc.d ./Core/mrubyc_src/c_proc.o ./Core/mrubyc_src/c_proc.su ./Core/mrubyc_src/c_range.cyclo ./Core/mrubyc_src/c_range.d ./Core/mrubyc_src/c_range.o ./Core/mrubyc_src/c_range.su ./Core/mrubyc_src/c_string.cyclo ./Core/mrubyc_src/c_string.d ./Core/mrubyc_src/c_string.o ./Core/mrubyc_src/c_string.su ./Core/mrubyc_src/class.cyclo ./Core/mrubyc_src/class.d ./Core/mrubyc_src/class.o ./Core/mrubyc_src/class.su ./Core/mrubyc_src/console.cyclo ./Core/mrubyc_src/console.d ./Core/mrubyc_src/console.o ./Core/mrubyc_src/console.su ./Core/mrubyc_src/error.cyclo ./Core/mrubyc_src/error.d ./Core/mrubyc_src/error.o ./Core/mrubyc_src/error.su ./Core/mrubyc_src/global.cyclo ./Core/mrubyc_src/global.d ./Core/mrubyc_src/global.o ./Core/mrubyc_src/global.su ./Core/mrubyc_src/keyvalue.cyclo ./Core/mrubyc_src/keyvalue.d ./Core/mrubyc_src/keyvalue.o ./Core/mrubyc_src/keyvalue.su ./Core/mrubyc_src/load.cyclo ./Core/mrubyc_src/load.d ./Core/mrubyc_src/load.o ./Core/mrubyc_src/load.su ./Core/mrubyc_src/mrblib.cyclo ./Core/mrubyc_src/mrblib.d ./Core/mrubyc_src/mrblib.o ./Core/mrubyc_src/mrblib.su ./Core/mrubyc_src/rrt0.cyclo ./Core/mrubyc_src/rrt0.d ./Core/mrubyc_src/rrt0.o ./Core/mrubyc_src/rrt0.su ./Core/mrubyc_src/symbol.cyclo ./Core/mrubyc_src/symbol.d ./Core/mrubyc_src/symbol.o ./Core/mrubyc_src/symbol.su ./Core/mrubyc_src/value.cyclo ./Core/mrubyc_src/value.d ./Core/mrubyc_src/value.o ./Core/mrubyc_src/value.su ./Core/mrubyc_src/vm.cyclo ./Core/mrubyc_src/vm.d ./Core/mrubyc_src/vm.o ./Core/mrubyc_src/vm.su

.PHONY: clean-Core-2f-mrubyc_src

