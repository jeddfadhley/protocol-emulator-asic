# XIAO RP2040 firmware: pico_eth (PIO 10BASE-T) + lwIP, answering ARP and ping.
# Built by .github/workflows/eth-pico.yaml with PICO_SDK_PATH and PICO_ETH_PATH
# pointing at pinned checkouts and PICO_BOARD=seeed_xiao_rp2040.
cmake_minimum_required(VERSION 3.13)
include($ENV{PICO_SDK_PATH}/external/pico_sdk_import.cmake)
project(eth_pico C CXX ASM)
pico_sdk_init()

add_subdirectory(${PICO_ETH_PATH} pico_eth)

add_executable(eth_pico main.c)
target_link_libraries(eth_pico pico_stdlib pico_lwip pico_eth hardware_pio hardware_dma)
# A 1200-baud open of the USB serial port reboots into the UF2 bootloader.
target_compile_definitions(eth_pico PRIVATE PICO_STDIO_USB_ENABLE_RESET_VIA_BAUD_RATE=1)
pico_enable_stdio_usb(eth_pico 1)
pico_enable_stdio_uart(eth_pico 0)
pico_add_extra_outputs(eth_pico)
