# swap3 checker: XIAO RP2040 firmware (pico-sdk 2.x). Build:
#   cmake -S pico/swap3_checker -B build -DPICO_SDK_PATH=... -DPICO_BOARD=seeed_xiao_rp2040
#   make -C build swap3_checker        -> build/swap3_checker.uf2
cmake_minimum_required(VERSION 3.13)
include(${PICO_SDK_PATH}/external/pico_sdk_import.cmake)
project(swap3_checker C CXX ASM)
pico_sdk_init()

add_executable(swap3_checker main.c)
pico_generate_pio_header(swap3_checker ${CMAKE_CURRENT_LIST_DIR}/swap3.pio)
target_include_directories(swap3_checker PRIVATE ${CMAKE_CURRENT_LIST_DIR})
target_link_libraries(swap3_checker pico_stdlib pico_multicore pico_i2c_slave
                      hardware_pio hardware_dma hardware_i2c hardware_clocks hardware_vreg)
# Runs from RAM: nothing is fetched from flash at 200 MHz.
pico_set_binary_type(swap3_checker copy_to_ram)
target_compile_options(swap3_checker PRIVATE -Wall -Wextra -Wno-unused-parameter)
# A 1200-baud open of the USB serial port reboots into the UF2 bootloader.
target_compile_definitions(swap3_checker PRIVATE PICO_STDIO_USB_ENABLE_RESET_VIA_BAUD_RATE=1)
pico_enable_stdio_usb(swap3_checker 1)
pico_enable_stdio_uart(swap3_checker 0)
pico_add_extra_outputs(swap3_checker)
