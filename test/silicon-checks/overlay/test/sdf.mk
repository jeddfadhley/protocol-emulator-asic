# Gate-level simulation with the routed delays (SDF) of one corner.
# Gate-level run: tests that probe internal RTL signals skip themselves when
# GATES=yes, unless COCOTB_TEST_FILTER names them (cocotb then runs them anyway).
export GATES ?= yes
#
# The CI gate-level test runs the netlist with zero delays. This runs it with
# every cell's delay at one process corner, so races that zero-delay
# simulation hides (for example the latch memories closing while their data
# changes) would show up as wrong results. Get the files from a GDS run's
# GDS_logs artifact (runs/wokwi/final/...) and the IHP PDK:
#
#   make -f sdf.mk NETLIST=<final/nl/*.nl.v> SDF=<final/sdf/<corner>/*.sdf> \
#        CELLS=<sg13cmos5l_stdcell.v> UDP=<sg13cmos5l_udp.v> \
#        [CLK_NS=20] [COCOTB_TEST_FILTER=<regex>]
#
# Icarus applies the cells' path delays (IOPATH) and skips wire delays
# (INTERCONNECT), and it does not run setup/hold checks: those come from the
# layout flow's timing analysis. The cells' timing checks are removed here
# because Icarus 12 leaves their delayed_* nets undriven (see Makefile).
#
# WIRES=yes (opt-in; needs an Icarus built from git master, which has SDF
# INTERCONNECT and timing-check support that 12.0 lacks): also applies the
# SDF's wire delays (INTERCONNECT, -ginterconnect) and keeps the cells'
# $setuphold/$recrem/$width checks with the SDF's SETUP/HOLD/RECOVERY/REMOVAL/
# WIDTH limits. A violation prints "Timing violation: ..." in the log and
# drives the flop's notifier, so the flop goes to X as on a real violation.
# The default (WIRES=no) is unchanged.

SIM ?= icarus
TOPLEVEL_LANG ?= verilog
SIM_BUILD = sim_build/sdf
TOPLEVEL = tb
COCOTB_TEST_MODULES = test
CLK_NS ?= 20

export PYTHONPATH := $(PWD)/../sw:$(PYTHONPATH)
export PEMU_CLK_NS := $(CLK_NS)

TIMED_CELLS = $(PWD)/sim_build/sg13cmos5l_stdcell_timed.v
WIRES ?= no
ifeq ($(WIRES),yes)
SIM_CELLS = $(CELLS)
COMPILE_ARGS += -ginterconnect
else
SIM_CELLS = $(TIMED_CELLS)
endif
# The SDF without the SRAM macros' entries. Icarus cannot parse their bus-bit
# IOPATHs (A_CLK A_DOUT[0]): it stops reading the file there, which left the
# 1,551 cells after them (long-wire buffers) with no delays. The macro models
# take no SDF timing anyway (above).
CELL_SDF = $(PWD)/sim_build/cells.sdf
# v5: the SRAM macros run as their behavioural model (no timing)
MACRO = $(PWD)/../macro
# SRAM_TIMED=<dir> (opt-in): the macros run as the timed shells that
# test/sram_timed.py wrote to <dir> from this corner's SDF (clock-to-DOUT and
# input wire delays, setup/hold/width checks). Pass NETLIST=<dir>/netlist_sram_timed.v
# and SDF=<dir>/cells_sram_timed.sdf with it.
SRAM_TIMED ?=
ifeq ($(SRAM_TIMED),)
MACRO_V = $(MACRO)/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_512x16_c2_bm_bist.v \
    $(MACRO)/RM_IHPSG13_1P_1024x16_c2_bm_bist/RM_IHPSG13_1P_1024x16_c2_bm_bist.v
else
MACRO_V = $(SRAM_TIMED)/sram_timed.v
endif
VERILOG_SOURCES = $(SIM_CELLS) $(UDP) $(NETLIST) $(PWD)/tb.v $(PWD)/sdf_annotate.v $(MACRO_V) \
    $(MACRO)/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_core_behavioral_bm_bist.v
COMPILE_ARGS += -gspecify -s sdf_annotate -DSDF_FILE=\"$(CELL_SDF)\" -DGL_TEST -DNO_DUMP -DFUNCTIONAL
export COCOTB_RESULTS_FILE ?= $(SIM_BUILD)/results.xml

include $(shell cocotb-config --makefiles)/Makefile.sim

$(SIM_BUILD)/sim.vvp: $(SIM_CELLS) $(CELL_SDF)

$(TIMED_CELLS): $(CELLS)
	mkdir -p $(dir $@)
	perl -0pe 's/^\s*\$$(setuphold|recrem|setup|hold|width|period|removal|recovery)\b[^;]*;\s*$$//gm; s/\bdelayed_(\w+)/$$1/g' $< > $@

$(CELL_SDF): $(SDF)
	mkdir -p $(dir $@)
	perl -0pe 's/\n \(CELL\n  \(CELLTYPE "RM_IHPSG13[^"]*"\).*?\n \)(?=\n)//gs' $< > $@
