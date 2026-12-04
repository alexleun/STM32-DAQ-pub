cmake_minimum_required(VERSION 3.22)

# The toolchain must be selected before project().
set(CMAKE_TOOLCHAIN_FILE
    "${CMAKE_CURRENT_SOURCE_DIR}/cmake/arm-none-eabi.cmake"
    CACHE FILEPATH "ARM GCC toolchain file")

project(STM32_DAQ LANGUAGES C ASM)

# Export compile_commands.json for clangd/IntelliSense and AI tooling.
set(CMAKE_EXPORT_COMPILE_COMMANDS ON)

set(APP_TARGET      ${PROJECT_NAME})
set(LINKER_SCRIPT   ${CMAKE_CURRENT_SOURCE_DIR}/STM32F746ZGTX_FLASH.ld)
set(STARTUP_SOURCE  ${CMAKE_CURRENT_SOURCE_DIR}/Core/Startup/startup_stm32f746zgtx.s)

# Per-board static IPv4, as a 32-bit integer. Default 192.168.1.50.
# Build a fleet member with: build.cmd -BoardIp 192.168.1.51
set(DAQ_BOARD_IP "0xC0A80132" CACHE STRING "Board static IPv4 as a 32-bit integer")

# Application sources live in App/; CubeMX owns Core/, Drivers/, LWIP/, Middlewares/.
file(GLOB_RECURSE CORE_SOURCES CONFIGURE_DEPENDS Core/Src/*.c)
file(GLOB_RECURSE APP_SOURCES  CONFIGURE_DEPENDS App/Src/*.c)
file(GLOB_RECURSE HAL_SOURCES  CONFIGURE_DEPENDS Drivers/STM32F7xx_HAL_Driver/Src/*.c)
file(GLOB_RECURSE LWIP_SOURCES CONFIGURE_DEPENDS
    Middlewares/Third_Party/LwIP/src/api/*.c
    Middlewares/Third_Party/LwIP/src/core/*.c
    Middlewares/Third_Party/LwIP/src/netif/*.c
)

set(LWIP_APP_SOURCES
    LWIP/App/lwip.c
    LWIP/Target/ethernetif.c
    Drivers/BSP/Components/lan8742/lan8742.c
)

add_executable(${APP_TARGET}
    ${CORE_SOURCES}
    ${APP_SOURCES}
    ${HAL_SOURCES}
    ${LWIP_SOURCES}
    ${LWIP_APP_SOURCES}
    ${STARTUP_SOURCE}
)

target_include_directories(${APP_TARGET} PRIVATE
    ${CMAKE_CURRENT_SOURCE_DIR}/Core/Inc
    ${CMAKE_CURRENT_SOURCE_DIR}/App/Inc
    ${CMAKE_CURRENT_SOURCE_DIR}/Drivers/STM32F7xx_HAL_Driver/Inc
    ${CMAKE_CURRENT_SOURCE_DIR}/Drivers/STM32F7xx_HAL_Driver/Inc/Legacy
    ${CMAKE_CURRENT_SOURCE_DIR}/Drivers/CMSIS/Device/ST/STM32F7xx/Include
    ${CMAKE_CURRENT_SOURCE_DIR}/Drivers/CMSIS/Include
    ${CMAKE_CURRENT_SOURCE_DIR}/LWIP/App
    ${CMAKE_CURRENT_SOURCE_DIR}/LWIP/Target
    ${CMAKE_CURRENT_SOURCE_DIR}/Middlewares/Third_Party/LwIP/src/include
    ${CMAKE_CURRENT_SOURCE_DIR}/Middlewares/Third_Party/LwIP/system
    ${CMAKE_CURRENT_SOURCE_DIR}/Middlewares/Third_Party/LwIP/system/arch
    ${CMAKE_CURRENT_SOURCE_DIR}/Middlewares/Third_Party/LwIP/src/include/netif/ppp
    ${CMAKE_CURRENT_SOURCE_DIR}/Drivers/BSP/Components/lan8742
)

target_compile_definitions(${APP_TARGET} PRIVATE
    USE_HAL_DRIVER
    STM32F746xx
    DAQ_BOARD_IP=${DAQ_BOARD_IP}
)

target_compile_options(${APP_TARGET} PRIVATE
    -Wall
    -Wextra
    -Wno-unused-parameter
    -fdata-sections
    -ffunction-sections
    $<$<COMPILE_LANGUAGE:ASM>:-x assembler-with-cpp>
    $<$<CONFIG:Debug>:-Og;-g3>
    $<$<CONFIG:Release>:-O2;-g0>
)

target_link_options(${APP_TARGET} PRIVATE
    -T${LINKER_SCRIPT}
    -Wl,-Map=${APP_TARGET}.map,--cref
    -Wl,--gc-sections
    -Wl,--print-memory-usage
    -specs=nano.specs
)

set_target_properties(${APP_TARGET} PROPERTIES
    C_STANDARD 11
    C_STANDARD_REQUIRED YES
    SUFFIX ".elf"
)

# Produce .bin (needed for the MBED drag-and-drop programming path) and .hex.
add_custom_command(TARGET ${APP_TARGET} POST_BUILD
    COMMAND ${CMAKE_OBJCOPY} -O binary $<TARGET_FILE:${APP_TARGET}> $<TARGET_FILE_DIR:${APP_TARGET}>/${APP_TARGET}.bin
    COMMAND ${CMAKE_OBJCOPY} -O ihex   $<TARGET_FILE:${APP_TARGET}> $<TARGET_FILE_DIR:${APP_TARGET}>/${APP_TARGET}.hex
    COMMAND ${CMAKE_SIZE} $<TARGET_FILE:${APP_TARGET}>
    COMMENT "Generating ${APP_TARGET}.bin / ${APP_TARGET}.hex"
)

# Keep a root-level compile_commands.json for clangd and editor tooling.
add_custom_command(TARGET ${APP_TARGET} POST_BUILD
    COMMAND ${CMAKE_COMMAND} -E copy_if_different
            ${CMAKE_BINARY_DIR}/compile_commands.json
            ${CMAKE_SOURCE_DIR}/compile_commands.json
)
