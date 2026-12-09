#!/bin/sh
# Prove finite firmware scenarios for unbounded time. The base verifies ALL
# original assertions and entry to an idle invariant at the given step.
# The induction job includes the same invariant as a goal in every state.
# The program monitor is unchanged. Read the DUT as normal RTL so the
# independent engine/FIFO theorems have their own solver jobs.
set -eu
cd "$(dirname "$0")/.."
solver=${SOLVER:-yices}
selection=${1:-all}
case $selection in all|ws2812|spi_master|i2c_master|uart_rx) ;; *) exit 2;; esac
mkdir -p build

model() {
    program=$1 output=$2
    shift 2
    yosys -qp "read_verilog ../src/pe_fifo.v ../src/pe_engine.v; read_verilog -formal $* -I build prog/${program}_spec.v; prep -top ${program}_spec -flatten; memory_map; opt -full; async2sync; dffunmap; write_smt2 -wires build/${output}_protocol_flat.smt2"
}

check() {
    name=$1 model=$2 boundary=$3
    invariant=build/${name}_invariant.txt
    cat > "$invariant"
    { echo "state $boundary:*"; cat "$invariant"; } > "build/$name.base.smtc"
    { echo always; cat "$invariant"; } > "build/$name.ind.smtc"
    yosys-smtbmc -s "$solver" --presat --noprogress -t "$((boundary+16))" --smtc "build/$name.base.smtc" --dump-vcd "build/$name.base.vcd" "build/${model}_protocol_flat.smt2"
    yosys-smtbmc -s "$solver" --presat --noprogress -i -t 16 --smtc "build/$name.ind.smtc" --dump-vcd "build/$name.ind.vcd" "build/${model}_protocol_flat.smt2"
}

if [ "$selection" = all ] || [ "$selection" = ws2812 ]; then
    python3 prog/gen.py ws2812 build/ws2812.vh side_base=13 autopull=1 pull_thresh=8
    model ws2812 ws2812_spec
    check ws2812_tail ws2812_spec 280 <<'SMTC'
assert (bvuge [cyc] (_ bv280 9))
assert (and [on] (= [k] (_ bv24 5)) (not [line]))
assert (and (= [fetch_q] (_ bv0 9)) (= [u_eng.pc_out] (_ bv0 9)) (not [u_eng.annul]))
assert (and (= [u_eng.tx_level] #b000) (bvuge [u_eng.osr_cnt] (_ bv8 5)))
assert (and (= [u_eng.prog] #x1400) (= [u_eng.shiftcfg] #x0808) (= [u_eng.pinmap] #x0d00) (= [u_eng.pincfg] #x0081) (= [u_eng.side_mask] #x2000))
SMTC
fi
if [ "$selection" = all ] || [ "$selection" = spi_master ]; then
    python3 prog/gen.py spi_master build/spi_master.vh out_base=1 in_base=2 side_base=0 autopull=1 autopush=1 push_thresh=8 pull_thresh=8
    for divisor in 1 2 3; do
        model spi_master "spi_master_spec$divisor" "-DDIV=$divisor" -DFIXPUSH
        case $divisor in 1) boundary=160;; 2) boundary=230;; 3) boundary=300;; esac
        check spi_tail$divisor spi_master_spec$divisor "$boundary" <<'SMTC'
assert (bvuge [cyc] (_ bv20 8))
assert (and (= [got] #b10) (= [falls] (_ bv16 5)) (= [qn] #b00))
assert (and (not [sck]) (not [sck_p]) (= [mosi] [mosi_p]) (= [nbit] #x0) (= [wait_cnt] #x00) (= [rx_wait] #x00))
assert (and (= [fetch_q] (_ bv0 9)) (= [u_eng.pc_out] (_ bv0 9)) (not [u_eng.annul]))
assert (and (= [u_eng.tx_level] #b000) (= [rx_level] #b000) (bvuge [u_eng.osr_cnt] (_ bv8 5)))
assert (= [u_eng.instr] #x6001)
assert (and (= [u_eng.prog] #x0c00) (= [u_eng.shiftcfg] #x088c) (= [u_eng.pinmap] #x2001) (= [u_eng.pincfg] #x0081) (= [u_eng.side_mask] #x0001))
SMTC
    done
fi

if [ "$selection" = all ] || [ "$selection" = uart_rx ]; then
    python3 prog/gen.py uart_rx build/uart_rx.vh clkdiv=3 in_base=11 jmp_pin=11 in_right=1
    model uart_rx uart_rx_spec
    check uart_rx_tail uart_rx_spec 400 <<'SMTC'
assert (and [chosen] [on] [sync1] [sync2] (bvuge [cyc] (_ bv400 9)) (bvuge [t] (_ bv340 9)))
assert (ite [stop_ok] (= [words] #b01) (and [flagged] (= [words] #b00)))
assert (and (= [fetch_q] (_ bv0 9)) (= [u_eng.pc_out] (_ bv0 9)) (not [u_eng.annul]) (= [u_eng.instr] #x2020))
assert (and (= [rx_level] #b000) (= [u_eng.wake] #b000000) (= [u_eng.prog] #x2800) (= [u_eng.pinmap] #xb000))
SMTC
fi

if [ "$selection" = all ] || [ "$selection" = i2c_master ]; then
    python3 prog/gen.py i2c_master build/i2c_master.vh clkdiv=0 out_base=4 set_base=4 set_count=1 side_base=5 in_base=4 timeout=400
    for variant in spec once; do
        case $variant in
            spec) boundary=195; set -- -DMAXHOLD=3 -DDONE=180;;
            once) boundary=245; set -- -DHOLDONCE -DMAXHOLD=8 -DDONE=230;;
        esac
        model i2c_master "i2c_master_$variant" "$@"
        check "i2c_tail_$variant" "i2c_master_$variant" "$boundary" <<'SMTC'
assert (bvuge [cyc] (_ bv20 8))
assert (and (= [state] #b10) (= [words] #b01) (= [falls] #xa) (= [after] #b111) (= [hold] #x0))
assert (and (not [m_sda]) (not [m_sda_p]) (not [m_scl]) [sda_p] [scl_p])
assert (and (= [fetch_q] (_ bv0 9)) (= [u_eng.pc_out] (_ bv0 9)) (not [u_eng.annul]) (= [u_eng.instr] #x80a0))
assert (and (= [u_eng.tx_level] #b000) (= [rx_level] #b000))
assert (and (= [u_eng.prog] #x6800) (= [u_eng.pinmap] #x4544) (= [u_eng.pincfg] #x0291) (= [u_eng.side_mask] #x0020))
SMTC
    done
fi
