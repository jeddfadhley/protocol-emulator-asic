#!/bin/sh
# Independent DMA descriptor and host SPI word checks, on the shipping RTL.
set -eu
cd "$(dirname "$0")/.."
mkdir -p build
yosys -qp 'read_verilog ../src/pe_dma.v; read_verilog -formal deep/dma_window.v; prep -top dma_window -flatten; async2sync; dffunmap; write_smt2 -wires build/dma_window.smt2'
yosys -qp 'read_verilog ../src/pe_spi.v; hierarchy -top pe_spi; proc; expose pe_spi/cs_n pe_spi/sck_rise pe_spi/data_phase pe_spi/rw pe_spi/bitcnt; read_verilog -formal deep/spi_words.v; prep -top spi_words -flatten; clk2fflogic; write_smt2 -wires build/spi_words.smt2'
for name in dma_window spi_words; do
  for mode in bmc induction cover; do
    case $mode in
      bmc) set -- -t "${DEPTH:-64}";;
      induction) set -- -i -t "${K:-12}";;
      cover)
        # The rated SPI transaction below supplies all three witnesses.
        if [ "$name" = spi_words ] && [ "${SPI_FREE_COVER:-0}" != 1 ]; then continue; fi
        set -- -c -t "${COVER_DEPTH:-128}";;
    esac
    yosys-smtbmc -s "${SOLVER:-yices}" "$@" --noprogress --presat --dump-vcd "build/$name.$mode%.vcd" "build/$name.smt2"
  done
done

# The same cover goals at the specified external SCK rate.
yosys -qp 'read_verilog ../src/pe_spi.v; hierarchy -top pe_spi; proc; expose pe_spi/cs_n pe_spi/sck_rise pe_spi/data_phase pe_spi/rw pe_spi/bitcnt; read_verilog -formal -DSPI_COVER deep/spi_words.v; prep -top spi_words -flatten; clk2fflogic; write_smt2 -wires build/spi_words_rated.smt2'
yosys-smtbmc -s "${SOLVER:-yices}" -c -t 375:420 --presat --noprogress --dump-vcd "build/spi_words_rated%.vcd" build/spi_words_rated.smt2


# End-to-end host command and payload, with unconstrained SCK, CS and MOSI.
spi_payload_model() {
  yosys -qp "read_verilog ../src/pe_spi.v; hierarchy -top pe_spi; proc; expose pe_spi/cs_n pe_spi/sck_rise pe_spi/data_phase pe_spi/rw pe_spi/bitcnt pe_spi/mosi pe_spi/shift_in; read_verilog -formal -DSPI_PAYLOAD $2 deep/spi_words.v; prep -top spi_words -flatten; clk2fflogic; write_smt2 -wires build/$1.smt2"
}
spi_payload_model spi_payload ""
yosys-smtbmc -s "${SOLVER:-yices}" -t "${DEPTH:-64}" --presat --noprogress build/spi_payload.smt2
yosys-smtbmc -s "${SOLVER:-yices}" -i -t "${K:-12}" --presat --noprogress build/spi_payload.smt2
spi_payload_model spi_burst -DSPI_BURST
yosys-smtbmc -s "${SOLVER:-yices}" -c -t 630:670 --presat --noprogress --dump-vcd "build/spi_burst%.vcd" build/spi_burst.smt2
