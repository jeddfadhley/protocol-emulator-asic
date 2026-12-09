# Power workloads (power_test.py) on the routed netlist with one corner's
# delays (SDF), each writing a VCD of the whole chip over its measurement
# window, for OpenSTA's report_power (.github/workflows/power.yaml,
# docs/power.md). Same simulation as sdf.mk, with tb_power.v as the bench.
#
#   make -f power.mk NETLIST=... SDF=... CELLS=... UDP=... VCD=<out.vcd> \
#        COCOTB_TEST_FILTER=<one power_test test>

SIM ?= icarus
TOPLEVEL_LANG ?= verilog
SIM_BUILD = sim_build/power
TOPLEVEL = tb
COCOTB_TEST_MODULES = power_test
CLK_NS ?= 20

export PYTHONPATH := $(PWD)/../sw:$(PYTHONPATH)
export PEMU_CLK_NS := $(CLK_NS)

TIMED_CELLS = $(PWD)/sim_build/sg13cmos5l_stdcell_timed.v
# v5: the SRAM macros run as their behavioural model (no timing)
MACRO = $(PWD)/../macro
VERILOG_SOURCES = $(TIMED_CELLS) $(UDP) $(NETLIST) $(PWD)/tb_power.v $(PWD)/sdf_annotate.v \
    $(MACRO)/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_512x16_c2_bm_bist.v \
    $(MACRO)/RM_IHPSG13_1P_1024x16_c2_bm_bist/RM_IHPSG13_1P_1024x16_c2_bm_bist.v \
    $(MACRO)/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_core_behavioral_bm_bist.v
COMPILE_ARGS += -gspecify -s sdf_annotate -DSDF_FILE=\"$(SDF)\" -DGL_TEST -DNO_DUMP -DFUNCTIONAL -DVCD_FILE=\"$(VCD)\"
export COCOTB_RESULTS_FILE ?= $(SIM_BUILD)/results.xml

include $(shell cocotb-config --makefiles)/Makefile.sim

$(SIM_BUILD)/sim.vvp: $(TIMED_CELLS)

$(TIMED_CELLS): $(CELLS)
	mkdir -p $(dir $@)
	perl -0pe 's/^\s*\$$(setuphold|recrem|setup|hold|width|period|removal|recovery)\b[^;]*;\s*$$//gm; s/\bdelayed_(\w+)/$$1/g' $< > $@
