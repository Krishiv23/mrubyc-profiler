################################################################################
# Automatically-generated file. Do not edit!
# Toolchain: GNU Tools for STM32 (14.3.rel1)
################################################################################

# Add inputs and outputs from these tool invocations to the build variables 
C_SRCS += \
../Core/mrubyc/start_mrubyc.c 

OBJS += \
./Core/mrubyc/start_mrubyc.o 

C_DEPS += \
./Core/mrubyc/start_mrubyc.d 


# Each subdirectory must supply rules for building sources it contributes
Core/mrubyc/%.o Core/mrubyc/%.su Core/mrubyc/%.cyclo: ../Core/mrubyc/%.c Core/mrubyc/subdir.mk
	arm-none-eabi-gcc "$<" -mcpu=cortex-m4 -std=gnu11 -g3 -DDEBUG -DUSE_HAL_DRIVER -DSTM32F401xE -c -I../Core/Inc -I../Drivers/STM32F4xx_HAL_Driver/Inc -I../Drivers/STM32F4xx_HAL_Driver/Inc/Legacy -I../Drivers/CMSIS/Device/ST/STM32F4xx/Include -I../Drivers/CMSIS/Include -O0 -ffunction-sections -fdata-sections -Wall -fstack-usage -fcyclomatic-complexity -MMD -MP -MF"$(@:%.o=%.d)" -MT"$@" --specs=nano.specs -mfpu=fpv4-sp-d16 -mfloat-abi=hard -mthumb -o "$@"

clean: clean-Core-2f-mrubyc

clean-Core-2f-mrubyc:
	-$(RM) ./Core/mrubyc/start_mrubyc.cyclo ./Core/mrubyc/start_mrubyc.d ./Core/mrubyc/start_mrubyc.o ./Core/mrubyc/start_mrubyc.su

.PHONY: clean-Core-2f-mrubyc

