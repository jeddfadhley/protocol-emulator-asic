# Open-source bitstream build for the Sipeed Tang Nano 20K (Gowin GW2AR-18):
# Yosys, nextpnr-himbaechel and Apicula's gowin_pack. Built in CI; not yet
# tested on a real board.
#
#   make                    PEMU at 50.14 MHz from the PLL
#   make NO_PLL=1           PEMU straight from the 27 MHz oscillator
#   openFPGALoader -b tangnano20k pemu_tangnano20k.fs
#
# The tools come from the OSS CAD Suite (any OS), or pip (YoWASP, pure
# Python wheels that run anywhere):
#   pip install yowasp-yosys yowasp-nextpnr-himbaechel-gowin apycula
#   make YOSYS=yowasp-yosys NEXTPNR=yowasp-nextpnr-himbaechel-gowin
#
# v5: the 50.14 MHz build no longer meets timing (nextpnr estimates about
# 48.5 MHz), so CI (fpga-ports.yaml) builds NO_PLL=1, PEMU at 27 MHz. The
# notes below are from v4.
# nextpnr fails the build if its timing estimate misses the PLL's 50.14 MHz.
# The margin is small and depends on the placement seed: locally (Yosys 0.69,
# nextpnr 0.11) seed 2 gave 53.0 MHz, seed 3 51.5 MHz and seed 1 49.3 MHz
# (fail). If a build fails timing, try SEED=3, 4, ... (CI tries several).

PROJECT  := pemu_tangnano20k
DEVICE   ?= GW2AR-LV18QN88C8/I7
FAMILY   ?= GW2A-18C

YOSYS      ?= yosys
NEXTPNR    ?= nextpnr-himbaechel
GOWIN_PACK ?= gowin_pack
SEED       ?= 2
PNR_FLAGS  ?=
NO_PLL     ?=

DEFINES := -DPEMU_LUTRAM $(if $(NO_PLL),-DPEMU_NO_PLL)
FREQ    := $(if $(NO_PLL),27,50.15)

SRC_DIR := ../../src
RTL_DIR := ../rtl
SOURCES := $(PROJECT).v \
           $(RTL_DIR)/pemu_fpga_top.v $(RTL_DIR)/uart_spi_bridge.v \
           $(addprefix $(SRC_DIR)/,project.v pe_spi.v pe_core.v pe_engine.v pe_fifo.v pe_dma.v pe_mac.v pe_line.v pe_sram.v)
CST     := tangnano20k.cst

.DELETE_ON_ERROR:
.PHONY: all clean
all: $(PROJECT).fs

$(PROJECT).json: $(SOURCES)
	$(YOSYS) -q -l yosys.log -p "read_verilog $(DEFINES) $(SOURCES); synth_gowin -top $(PROJECT) -family gw2a -json $@"

$(PROJECT)_pnr.json: $(PROJECT).json $(CST)
	$(NEXTPNR) --device $(DEVICE) --vopt family=$(FAMILY) --vopt cst=$(CST) \
	    --json $< --write $@ --freq $(FREQ) --seed $(SEED) --log nextpnr.log $(PNR_FLAGS)

$(PROJECT).fs: $(PROJECT)_pnr.json
	$(GOWIN_PACK) -d $(FAMILY) -o $@ $<

clean:
	rm -f $(PROJECT).json $(PROJECT)_pnr.json $(PROJECT).fs *.log
