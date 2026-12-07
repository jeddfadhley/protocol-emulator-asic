# Makefile
# See https://docs.cocotb.org/en/stable/quickstart.html for more info

# defaults
SIM ?= icarus
FST ?= -fst # Use more efficient FST format
TOPLEVEL_LANG ?= verilog
SRC_DIR = $(PWD)/../src
PROJECT_SOURCES = project.v pe_spi.v pe_core.v pe_engine.v pe_fifo.v pe_dma.v pe_mac.v pe_line.v pe_sram.v

ifneq ($(GATES),yes)

# RTL simulation:
SIM_BUILD				= sim_build/rtl
VERILOG_SOURCES += $(addprefix $(SRC_DIR)/,$(PROJECT_SOURCES))

else

# Gate level simulation:
SIM_BUILD				= sim_build/gl
COMPILE_ARGS    += -DGL_TEST
COMPILE_ARGS    += -DFUNCTIONAL
COMPILE_ARGS    += -DSIM
VERILOG_SOURCES += $(PDK_ROOT)/ihp-sg13cmos5l/libs.ref/sg13cmos5l_io/verilog/sg13cmos5l_io.v
VERILOG_SOURCES += $(PWD)/sg13cmos5l_stdcell_func.v
VERILOG_SOURCES += $(PDK_ROOT)/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog/sg13cmos5l_udp.v

# this gets copied in by the GDS action workflow
VERILOG_SOURCES += $(PWD)/gate_level_netlist.v
# v5: the SRAM macros' vendored simulation model (FUNCTIONAL above selects
# its behavioural path); rtl_bench.py clears their contents at reset
VERILOG_SOURCES += $(PWD)/../macro/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_512x16_c2_bm_bist.v
VERILOG_SOURCES += $(PWD)/../macro/RM_IHPSG13_1P_1024x16_c2_bm_bist/RM_IHPSG13_1P_1024x16_c2_bm_bist.v
VERILOG_SOURCES += $(PWD)/../macro/RM_IHPSG13_1P_64x16_c2/RM_IHPSG13_1P_64x16_c2.v
VERILOG_SOURCES += $(PWD)/../macro/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_core_behavioral_bm_bist.v

endif

# Allow sharing configuration between design and testbench via `include`:
COMPILE_ARGS 		+= -I$(SRC_DIR)

# The Python tooling (assembler, model, device models) lives in ../sw
export PYTHONPATH := $(PWD)/../sw:$(PYTHONPATH)

# Include the testbench sources. "make" runs the top-level tests through the
# SPI host interface; "make TB=core" runs RTL-vs-model co-simulation.
ifeq ($(TB),core)
VERILOG_SOURCES += $(PWD)/tb_core.v
TOPLEVEL = tb_core
COCOTB_TEST_MODULES = test_cosim
SIM_BUILD := $(SIM_BUILD)_core
else
VERILOG_SOURCES += $(PWD)/tb.v
TOPLEVEL = tb
COCOTB_TEST_MODULES = test
endif

# include cocotb's make rules to take care of the simulator setup
include $(shell cocotb-config --makefiles)/Makefile.sim

# Gate level simulation helper. The PDK's sequential cells take their inputs
# from the delayed_* outputs of $setuphold/$recrem timing checks. Icarus 12
# leaves these undriven (every flop stays X), and Icarus 13 crashes if they are
# just renamed to the cell inputs while the timing checks remain. Generate a functional copy with the specify blocks removed and
# the cells wired to their inputs directly, which works on both.
$(PWD)/sg13cmos5l_stdcell_func.v: $(PDK_ROOT)/ihp-sg13cmos5l/libs.ref/sg13cmos5l_stdcell/verilog/sg13cmos5l_stdcell.v
	perl -0pe 's/\bspecify\b.*?\bendspecify\b//gs; s/\bdelayed_(\w+)/$$1/g' $< > $@
