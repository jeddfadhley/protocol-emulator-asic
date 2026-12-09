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
export PYTHONPATH := $(PWD)/../sw/tests:$(PYTHONPATH)
COCOTB_TEST_MODULES = test_cosim,test_engine_review_rtl,test_pipeline_hazards
SIM_BUILD := $(SIM_BUILD)_core
else
VERILOG_SOURCES += $(PWD)/tb.v
TOPLEVEL = tb
COCOTB_TEST_MODULES = test
endif

# Verilator (make SIM=verilator): a second, much faster simulator for the RTL
# chip tests and the co-simulation, alongside Icarus (the reference). The
# same sources and testbenches; only these flags differ:
#   --timing           the testbenches' #delays and the clock from cocotb
#   -Wno-fatal + -Wno-* lint warnings (widths, unused bits, the latch RAM's
#                      intended latches) are reported by the lint job, not here
#   --x-assign/--x-initial unique: Verilator has no X. Uninitialised bits
#                      start at 0 by default (VERILATOR_RAND=0), or at random
#                      values with VERILATOR_RAND=2 (seed VERILATOR_SEED), so a
#                      hidden dependence on the starting state shows up. Icarus
#                      catches X itself (cocotb cannot read X as an integer).
#                      The default is 0 because the testbench clock is a reg
#                      too: Icarus sees X->1 at time 0 as a rising edge, and
#                      so does Verilator from 0, but not from a random 1,
#                      which shifts the tests by one clock (the lockstep is
#                      still compared every clock, so verilator.yaml runs half
#                      its long-lockstep shards with random starting values).
#   NO_DUMP            no waveform unless WAVES=1 (Verilator needs --trace)
# A separate build directory, so both simulators' builds can coexist.
ifeq ($(SIM),verilator)
SIM_BUILD := $(SIM_BUILD)_vl
COMPILE_ARGS += --timing -Wno-fatal -Wno-WIDTHEXPAND -Wno-WIDTHTRUNC -Wno-UNUSEDSIGNAL \
                -Wno-LATCH -Wno-MULTIDRIVEN -Wno-UNOPTFLAT -Wno-TIMESCALEMOD \
                --x-assign unique --x-initial unique -O3
ifeq ($(WAVES),1)
COMPILE_ARGS += --trace-fst
SIM_ARGS += --trace
else
COMPILE_ARGS += -DNO_DUMP
endif
VERILATOR_RAND ?= 0
VERILATOR_SEED ?= 1
SIM_ARGS += +verilator+seed+$(VERILATOR_SEED) +verilator+rand+reset+$(VERILATOR_RAND)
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
