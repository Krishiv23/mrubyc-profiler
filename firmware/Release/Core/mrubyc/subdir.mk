################################################################################
# Automatically-generated file. Do not edit!
# Toolchain: GNU Tools for STM32 (14.3.rel1)
################################################################################

# Add inputs and outputs from these tool invocations to the build variables 
C_SRCS += \
../Core/mrubyc/bench_arithmetic.c \
../Core/mrubyc/bench_control.c \
../Core/mrubyc/bench_method.c \
../Core/mrubyc/bench_preempt.c \
../Core/mrubyc/bench_yield.c \
../Core/mrubyc/memory_report.c \
../Core/mrubyc/opcode_cycle_profiler.c \
../Core/mrubyc/profiler.c \
../Core/mrubyc/start_mrubyc.c \
../Core/mrubyc/task_profiler.c 

OBJS += \
./Core/mrubyc/bench_arithmetic.o \
./Core/mrubyc/bench_control.o \
./Core/mrubyc/bench_method.o \
./Core/mrubyc/bench_preempt.o \
./Core/mrubyc/bench_yield.o \
./Core/mrubyc/memory_report.o \
./Core/mrubyc/opcode_cycle_profiler.o \
./Core/mrubyc/profiler.o \
./Core/mrubyc/start_mrubyc.o \
./Core/mrubyc/task_profiler.o 

C_DEPS += \
./Core/mrubyc/bench_arithmetic.d \
./Core/mrubyc/bench_control.d \
./Core/mrubyc/bench_method.d \
./Core/mrubyc/bench_preempt.d \
./Core/mrubyc/bench_yield.d \
./Core/mrubyc/memory_report.d \
./Core/mrubyc/opcode_cycle_profiler.d \
./Core/mrubyc/profiler.d \
./Core/mrubyc/start_mrubyc.d \
./Core/mrubyc/task_profiler.d 


# Each subdirectory must supply rules for building sources it contributes
Core/mrubyc/%.o Core/mrubyc/%.su Core/mrubyc/%.cyclo: ../Core/mrubyc/%.c Core/mrubyc/subdir.mk
	arm-none-eabi-gcc "$<" -mcpu=cortex-m4 -std=gnu11 -DUSE_HAL_DRIVER -DSTM32F401xE -c -I../Core/Inc -I../Drivers/STM32F4xx_HAL_Driver/Inc -I../Drivers/STM32F4xx_HAL_Driver/Inc/Legacy -I../Drivers/CMSIS/Device/ST/STM32F4xx/Include -I../Drivers/CMSIS/Include -Os -ffunction-sections -fdata-sections -Wall -fstack-usage -fcyclomatic-complexity -MMD -MP -MF"$(@:%.o=%.d)" -MT"$@" --specs=nano.specs -mfpu=fpv4-sp-d16 -mfloat-abi=hard -mthumb -o "$@"

clean: clean-Core-2f-mrubyc

clean-Core-2f-mrubyc:
	-$(RM) ./Core/mrubyc/bench_arithmetic.cyclo ./Core/mrubyc/bench_arithmetic.d ./Core/mrubyc/bench_arithmetic.o ./Core/mrubyc/bench_arithmetic.su ./Core/mrubyc/bench_control.cyclo ./Core/mrubyc/bench_control.d ./Core/mrubyc/bench_control.o ./Core/mrubyc/bench_control.su ./Core/mrubyc/bench_method.cyclo ./Core/mrubyc/bench_method.d ./Core/mrubyc/bench_method.o ./Core/mrubyc/bench_method.su ./Core/mrubyc/bench_preempt.cyclo ./Core/mrubyc/bench_preempt.d ./Core/mrubyc/bench_preempt.o ./Core/mrubyc/bench_preempt.su ./Core/mrubyc/bench_yield.cyclo ./Core/mrubyc/bench_yield.d ./Core/mrubyc/bench_yield.o ./Core/mrubyc/bench_yield.su ./Core/mrubyc/memory_report.cyclo ./Core/mrubyc/memory_report.d ./Core/mrubyc/memory_report.o ./Core/mrubyc/memory_report.su ./Core/mrubyc/opcode_cycle_profiler.cyclo ./Core/mrubyc/opcode_cycle_profiler.d ./Core/mrubyc/opcode_cycle_profiler.o ./Core/mrubyc/opcode_cycle_profiler.su ./Core/mrubyc/profiler.cyclo ./Core/mrubyc/profiler.d ./Core/mrubyc/profiler.o ./Core/mrubyc/profiler.su ./Core/mrubyc/start_mrubyc.cyclo ./Core/mrubyc/start_mrubyc.d ./Core/mrubyc/start_mrubyc.o ./Core/mrubyc/start_mrubyc.su ./Core/mrubyc/task_profiler.cyclo ./Core/mrubyc/task_profiler.d ./Core/mrubyc/task_profiler.o ./Core/mrubyc/task_profiler.su

.PHONY: clean-Core-2f-mrubyc

