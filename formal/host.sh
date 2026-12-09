#!/bin/sh
# Host-touch clocks of one engine (formal/host_check.v, spec formal/isa_spec.v
# plus the host rules of docs/isa.md): BMC from reset, k-induction, covers,
# then spec and RTL mutations that must fail.
# Usage: formal/host.sh [solver]   HO_ONLY="prove cover neg" selects parts.
set -e
cd "$(dirname "$0")"
SOLVER=${1:-yices}
DEPTH=${HO_DEPTH:-2}
NEGDEPTH=${HO_NEGDEPTH:-8}
ONLY=${HO_ONLY:-"prove cover neg"}
B=build/host
mkdir -p $B

EXP="x y isr osr crc crc_x time_cnt to_cnt prog pinmap pincfg shiftcfg timeout crcpoly
     crcpoly_x clkdiv trap isr_cnt osr_cnt delay edge_sel pc page wake annul stalled
     timed_out rx_ovf armed edge_lvl tick divcnt tx_ovf pop_armed rx_push tx_pop rx_data tx_head tx_count rx_count"

build() {
  yosys -q -p "read_verilog -formal -DFORMAL $2/pe_fifo.v $2/pe_engine.v
    hierarchy -top pe_engine; proc; cd pe_engine; expose $(echo $EXP); cd ..
    read_verilog -formal $3 isa_spec.v host_check.v
    prep -top host_check; async2sync; dffunmap; write_smt2 -wires $1"
}

t0=$(date +%s)
if echo "$ONLY" | grep -q prove; then
  build $B/host.smt2 ../src ""
  echo "== host-touch clocks: BMC depth $DEPTH from reset"
  yosys-smtbmc -s "$SOLVER" -t "$DEPTH" --presat $B/host.smt2 > $B/bmc.log || { grep -v "Value for" $B/bmc.log | tail -20; exit 1; }
  tail -1 $B/bmc.log
  echo "== host-touch clocks: k-induction depth $DEPTH"
  yosys-smtbmc -s "$SOLVER" -i -t "$DEPTH" --presat $B/host.smt2 > $B/ind.log || { grep -v "Value for" $B/ind.log | tail -20; exit 1; }
  tail -1 $B/ind.log
  echo "   ($(( $(date +%s) - t0 )) s)"
fi

if echo "$ONLY" | grep -q cover; then
  build $B/cover.smt2 ../src "-DHOST_COVER"
  echo "== covers (each must be reached)"
  yosys-smtbmc -s "$SOLVER" -c -t 10 $B/cover.smt2 > $B/cover.log || { grep -v "Value for" $B/cover.log | tail -30; exit 1; }
  grep "Reached cover" $B/cover.log | sed "s/.*host_check.v:/   reached host_check.v:/"; tail -1 $B/cover.log
fi

if echo "$ONLY" | grep -q neg; then
  fail=0
  # spec mutations: each is a wrong reading of docs/isa.md
  for m in STICKY DROP COMMIT HOSTX; do
    build $B/neg_$m.smt2 ../src "-DSPEC_MUT_$m"
    if yosys-smtbmc -s "$SOLVER" -t "$NEGDEPTH" $B/neg_$m.smt2 > $B/neg_$m.log 2>&1; then
      echo "!! spec mutation $m was NOT caught"; fail=1
    else echo "ok spec mutation $m caught: $(grep -m1 'Assert failed' $B/neg_$m.log | sed 's/.*Assert failed in //')"; fi
  done
  # RTL mutations, on a copy of src (src itself is never edited)
  while IFS='@' read -r name from to; do
    [ -z "$name" ] && continue
    d=$B/rtl_$name; mkdir -p $d; cp ../src/pe_fifo.v $d/
    sed "s/$from/$to/" ../src/pe_engine.v > $d/pe_engine.v
    if cmp -s $d/pe_engine.v ../src/pe_engine.v; then echo "!! RTL mutation $name did not apply"; fail=1; continue; fi
    build $d/m.smt2 $d ""
    if yosys-smtbmc -s "$SOLVER" -t "$NEGDEPTH" $d/m.smt2 > $d/m.log 2>&1; then
      echo "!! RTL mutation $name was NOT caught"; fail=1
    else echo "ok RTL mutation $name caught: $(grep -m1 'Assert failed' $d/m.log | sed 's/.*Assert failed in //')"; fi
  done <<'MUTS'
sticky_race@timed_out <= (timed_out & ~(hw\[R_STATUS\] && wdata\[12\])) | ev_timed_out;@timed_out <= (timed_out | ev_timed_out) \& ~(hw[R_STATUS] \&\& wdata[12]);
engine_wins_x@if (hw\[R_X\])       x <= wdata;@if (hw[R_X] \&\& !tick) x <= wdata;
flush_keeps_snapshot@if (dma_pop || flush) pop_armed <= 1'b0;@if (dma_pop) pop_armed <= 1'b0;
dma_no_drop@if (host_push && (tx_count == 3'd4 || dma_push)) tx_ovf <= 1'b1;@if (host_push \&\& tx_count == 3'd4) tx_ovf <= 1'b1;
trap_bit15@R_TRAP:    rdata = {1'b0, trap};@R_TRAP:    rdata = {1'b1, trap};
MUTS
  [ $fail = 0 ] || { echo "a check that must fail passed"; exit 1; }
fi
echo "host-touch clocks: done ($(( $(date +%s) - t0 )) s)"
