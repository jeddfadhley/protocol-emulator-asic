#!/bin/sh
# Rated mode-0 host, read strobes, and each MISO bit of an unbounded burst.
set -eu
cd "$(dirname "$0")/.."
mkdir -p build
model() {
    yosys -qp "read_verilog ../src/pe_spi.v; hierarchy -top pe_spi; proc; expose pe_spi/data_phase pe_spi/rw pe_spi/bitcnt pe_spi/shift_out pe_spi/shift_in; read_verilog -formal $2 deep/spi_readback.v; prep -top spi_readback -flatten; clk2fflogic; write_smt2 -wires build/$1.smt2"
}
model spi_readback ""
yosys-smtbmc -s "${SOLVER:-yices}" --presat --noprogress -t "${DEPTH:-1024}" --dump-vcd build/spi_readback.base.vcd build/spi_readback.smt2
yosys-smtbmc -s "${SOLVER:-yices}" --presat --noprogress -i -t "${K:-192}" --dump-vcd build/spi_readback.ind.vcd build/spi_readback.smt2
model spi_readback_words -DSPI_READ_COVER
yosys-smtbmc -s "${SOLVER:-yices}" --presat --noprogress -c -t 900:930 --dump-vcd build/spi_readback.words.vcd build/spi_readback_words.smt2

model spi_readback_variable -DSPI_VARIABLE_RATE
yosys-smtbmc -s "${SOLVER:-yices}" --presat --noprogress -t "${VARIABLE_DEPTH:-320}" --dump-vcd build/spi_readback_variable.base.vcd build/spi_readback_variable.smt2
yosys-smtbmc -s "${SOLVER:-yices}" --presat --noprogress -i -t "${VARIABLE_K:-32}" --dump-vcd build/spi_readback_variable.ind.vcd build/spi_readback_variable.smt2
model spi_readback_words_variable "-DSPI_VARIABLE_RATE -DSPI_READ_COVER"
yosys-smtbmc -s "${SOLVER:-yices}" --presat --noprogress -c -t 913:930 --dump-vcd 'build/spi_readback.variable%.vcd' build/spi_readback_words_variable.smt2
