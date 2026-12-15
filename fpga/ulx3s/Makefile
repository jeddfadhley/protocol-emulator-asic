# Open-source bitstream build for the ULX3S (Lattice ECP5): Yosys,
# nextpnr-ecp5 and ecppack. Built in CI; not yet tested on a real board.
#
#   make                    ULX3S 85F (LFE5U-85F); DEVICE=12k, 25k or 45k for the others
#   make PLL50=1            PEMU at 50 MHz from the PLL (fails timing: see pemu_ulx3s.v)
#   openFPGALoader -b ulx3s pemu_ulx3s.bit
#
# The tools come from the OSS CAD Suite (any OS), a Linux distribution, or
# pip (YoWASP, pure Python wheels that run anywhere):
#   pip install yowasp-yosys yowasp-nextpnr-ecp5
#   make YOSYS=yowasp-yosys NEXTPNR=yowasp-nextpnr-ecp5 ECPPACK=yowasp-ecppack
#
# PEMU runs at 25 MHz, straight from the oscillator (the ECP5 reaches about
# 31-33 MHz with this design, not 50). nextpnr fails the build if its timing
# estimate misses the clock.

PROJECT  := pemu_ulx3s
DEVICE   ?= 85k
PACKAGE  ?= CABGA381
SPEED    ?= 6

YOSYS    ?= yosys
NEXTPNR  ?= nextpnr-ecp5
ECPPACK  ?= ecppack
SEED     ?= 1
PNR_FLAGS ?=
PLL50    ?=
DEFINES  := -DPEMU_LUTRAM $(if $(PLL50),-DPEMU_ULX3S_PLL50)

SRC_DIR := ../../src
RTL_DIR := ../rtl
SOURCES := $(PROJECT).v \
           $(RTL_DIR)/pemu_fpga_top.v $(RTL_DIR)/uart_spi_bridge.v \
           $(addprefix $(SRC_DIR)/,project.v pe_spi.v pe_core.v pe_engine.v pe_fifo.v pe_dma.v pe_mac.v pe_line.v pe_sram.v)
LPF     := ulx3s.lpf

.DELETE_ON_ERROR:
.PHONY: all clean
all: $(PROJECT).bit

$(PROJECT).json: $(SOURCES)
	$(YOSYS) -q -l yosys.log -p "read_verilog $(DEFINES) $(SOURCES); synth_ecp5 -top $(PROJECT) -json $@"

$(PROJECT).config: $(PROJECT).json $(LPF)
	$(NEXTPNR) --$(DEVICE) --package $(PACKAGE) --speed $(SPEED) --json $< --lpf $(LPF) \
	    --textcfg $@ --seed $(SEED) --log nextpnr.log $(PNR_FLAGS)

$(PROJECT).bit: $(PROJECT).config
	$(ECPPACK) --compress $< $@

clean:
	rm -f $(PROJECT).json $(PROJECT).config $(PROJECT).bit *.log
