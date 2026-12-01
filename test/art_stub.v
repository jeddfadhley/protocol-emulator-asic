// test/art_stub.v - empty definitions so the gate-level netlist (which keeps
// the art instances but not their modules) compiles in Icarus.
// In test/Makefile, GATES branch:  VERILOG_SOURCES += $(PWD)/art_stub.v
// (project.v already defines them for RTL sim, so add it only for GATES=yes.)
module pemu_art_0 (); endmodule
module pemu_art_1 (); endmodule
module pemu_art_2 (); endmodule
module pemu_art_3 (); endmodule
