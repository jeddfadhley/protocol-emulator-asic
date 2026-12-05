#!/bin/sh
# v5 1b: the pad-level miter scaffold (formal/ni_pad.v) must elaborate with
# the abstract SRAMs. The proof itself is ported from main when it lands.
set -e
cd "$(dirname "$0")"
SRC=../src
mkdir -p build
yosys -q -p "read_verilog -formal -DFORMAL $SRC/project.v $SRC/pe_spi.v $SRC/pe_core.v $SRC/pe_engine.v $SRC/pe_fifo.v $SRC/pe_dma.v $SRC/pe_line.v $SRC/pe_sram.v ni_pad.v; prep -top ni_pad; async2sync; dffunmap; write_smt2 -wires build/ni_pad.smt2"
echo "== ni_pad scaffold: elaborates"
