# Data microscope (docs/data-microscope.md): two copies of the routed
# gate-level netlist, zero delay, one pair per run.
#
#   make NETLIST=<final/nl/*.nl.v> CELLS=<sg13cmos5l_stdcell.v> UDP=<sg13cmos5l_udp.v> \
#        MON=<dir with pair_mon.vh from tools/microscope.py gen> \
#        PAIR_PROGRAM=uart_tx PAIR_SEED=1 PAIR_CLOCKS=40000 PAIR_OUT=<json>
SIM ?= icarus
TOPLEVEL_LANG ?= verilog
SIM_BUILD = sim_build
TOPLEVEL = tb_pair
COCOTB_TEST_MODULES = pair

export PYTHONPATH := $(PWD)/../../sw:$(PWD):$(PYTHONPATH)
export PAIR_PROGRAM PAIR_SEED PAIR_CLOCKS PAIR_OUT

FUNC_CELLS = $(PWD)/sim_build/sg13cmos5l_stdcell_func.v
MACRO = $(PWD)/../../macro
VERILOG_SOURCES = $(FUNC_CELLS) $(UDP) $(NETLIST) $(PWD)/tb_pair.v \
    $(MACRO)/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_512x16_c2_bm_bist.v \
    $(MACRO)/RM_IHPSG13_1P_1024x16_c2_bm_bist/RM_IHPSG13_1P_1024x16_c2_bm_bist.v \
    $(MACRO)/RM_IHPSG13_1P_512x16_c2_bm_bist/RM_IHPSG13_1P_core_behavioral_bm_bist.v
COMPILE_ARGS += -DGL_TEST -DFUNCTIONAL -DSIM -I$(MON)

include $(shell cocotb-config --makefiles)/Makefile.sim

$(SIM_BUILD)/sim.vvp: $(FUNC_CELLS)

# The functional cell models, as test/Makefile makes them: no specify blocks,
# cells wired to their inputs (Icarus leaves the delayed_* nets undriven).
$(FUNC_CELLS): $(CELLS)
	mkdir -p $(dir $@)
	perl -0pe 's/\bspecify\b.*?\bendspecify\b//gs; s/\bdelayed_(\w+)/$$1/g' $< > $@
