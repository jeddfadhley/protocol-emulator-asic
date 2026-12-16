// The taint rule of Theorem T, one instruction word at a time.
// Included inside module ni_taint (formal/oblivious-all/ni_taint.v).
//
// Semantics from docs/isa.md section 3 (encoding), 2.3 (CRC), 2.4 (FIFOs and
// shift registers), 2.5 (conditions, skip, wake), section 1 (pins, DIFF).
// The rule is written from the manual, not from sw/pemu/oblivious.py: in
// particular the IN source is field [7:5] (docs/isa.md, "Sources (IN [7:5]
// and MOV [2:0])"). CORRESPONDENCE.md maps every line to oblivious.py.
//
// Inputs from the enclosing module:
//   instr          the word being evaluated
//   tx ty tcrc tisr  the taint set T (free constants): 1 = may hold data
//   envmask        pins the environment drives the same in both runs (free constant)
//   fbmask         pins whose pad loops back into the input (free constant)
//   r_sc r_pm r_pcf  SHIFT, PINMAP and PINCFG (equal in both copies, asserted)
// Output: rule_ok. Every line that can clear it ends in a tag [R:NAME]; the
// negative controls (controls.sh) delete one tagged line each.
//
// Data is always: the TX FIFO words (so OSR), the input pins, TIME and MAC
// results. A register outside T must never be written from data or from a
// register in T (closure); no decision may read data (decisions); waits may
// read only environment pins, and no data may be written to an environment pin
// that loops back (pin feedback).

  wire [2:0] r_op  = instr[15:13];
  wire [2:0] r_f   = instr[7:5];        // JMP cond, IN source, OUT/MOV/SET destination
  wire [2:0] r_s   = instr[2:0];        // MOV source
  wire [3:0] r_idx = instr[3:0];        // bit count n (0 = 16), WAIT index, condition code
  wire       r_jmp = (r_op == 3'd0) || (r_op == 3'd6);
  wire       r_n1  = (r_idx == 4'd1);   // n = 1: the only width that feeds the CRC
  wire       r_crc_in  = r_sc[12];
  wire       r_crc_out = r_sc[13];
  wire [3:0] r_out_base = r_pm[3:0];
  wire [3:0] r_in_base  = r_pm[15:12];
  wire       r_diff     = r_pcf[10];

  // Is MOV/IN source s data or in T? (docs/isa.md, "Sources")
  function tsrc(input [2:0] s);
    case (s)
      3'd0: tsrc = 1'b1;   // PINS: data
      3'd1: tsrc = tx;     // X
      3'd2: tsrc = ty;     // Y
      3'd3: tsrc = 1'b0;   // NULL
      3'd4: tsrc = tcrc;   // CRC (V, or its FCS view: a function of V)
      3'd5: tsrc = 1'b1;   // TIME: counted as data, as the checker does (it is
                           // in fact equal in both runs; this only narrows the class)
      3'd6: tsrc = tisr;   // ISR
      default: tsrc = 1'b1; // OSR: always data
    endcase
  endfunction

  // Does SKIP/WAKE condition code c (bits 3:0; bit 4 only negates) read data
  // or a register in T? (docs/isa.md 2.5, "Conditions")
  function tcc(input [3:0] c);
    case (c)
      4'd0, 4'd1: tcc = tx || ty;   // x<y, x==y
      4'd2, 4'd3: tcc = tx;         // xneg, xodd
      4'd6:       tcc = 1'b1;       // pin (JMP_PIN): data
      default:    tcc = 1'b0;       // txdata, rxfull, osre: FIFO levels and the
                                    // OSR count; 8-15: event flags
    endcase
  endfunction

  function [15:0] r_nmask(input [4:0] n);   // the low n bits, n = 0..16
    reg [16:0] t;
    begin
      t = (17'd1 << n) - 17'd1;
      r_nmask = t[15:0];
    end
  endfunction

  function [15:0] r_rotl(input [15:0] v, input [3:0] k);
    reg [31:0] t;
    begin
      t = {v, v} << k;
      r_rotl = t[31:16];
    end
  endfunction

  // envmask rotated by IN_BASE: r_env_in[i] = envmask[(IN_BASE + i) mod 16]
  wire [31:0] r_env2   = {envmask, envmask} >> r_in_base;
  wire [15:0] r_env_in = r_env2[15:0];

  // The pins this word writes with data (value or direction), section 1 and 3:
  // OUT PINS/PINDIRS writes n bits of OSR at OUT_BASE; MOV PINS/PINDIRS writes
  // OUT_COUNT bits at OUT_BASE, data when its source is. With DIFF the write to
  // OUT_BASE is mirrored onto OUT_BASE + 1.
  wire [4:0]  r_out_n   = (r_idx == 4'd0) ? 5'd16 : {1'b0, r_idx};
  wire [4:0]  r_out_cnt = (r_pcf[3:0] == 4'd0) ? 5'd16 : {1'b0, r_pcf[3:0]};
  wire        r_out_pins = (r_op == 3'd3) && (r_f == 3'd0 || r_f == 3'd4);
  wire        r_mov_pins = (r_op == 3'd5) && (r_f == 3'd0 || r_f == 3'd4) && tsrc(r_s);
  wire [15:0] r_dout = r_out_pins ? r_rotl(r_nmask(r_out_n),   r_out_base) : 16'h0000;
  wire [15:0] r_dmov = r_mov_pins ? r_rotl(r_nmask(r_out_cnt), r_out_base) : 16'h0000;
  wire [15:0] r_mirror = (r_diff && (r_out_pins || r_mov_pins)) ? r_rotl(16'h0002, r_out_base) : 16'h0000;

  reg rule_ok;
  always @(*) begin
    rule_ok = 1'b1;
    // ---- Decisions: no jump, skip, wake or computed jump reads data or T
    if (r_jmp && (r_f == 3'd1 || r_f == 3'd2) && tx)             rule_ok = 1'b0; // [R:JMP-X]    !x, x--
    if (r_jmp && (r_f == 3'd3 || r_f == 3'd4) && ty)             rule_ok = 1'b0; // [R:JMP-Y]    !y, y--
    if (r_jmp && r_f == 3'd5 && (tx || ty))                      rule_ok = 1'b0; // [R:JMP-XY]   x!=y
    if (r_jmp && r_f == 3'd6)                                    rule_ok = 1'b0; // [R:JMP-PIN]  jmp pin
    if (r_op == 3'd7 && r_f == 3'd6 && tcc(r_idx))               rule_ok = 1'b0; // [R:SKIP]
    if (r_op == 3'd7 && r_f == 3'd5 && tcc(r_idx))               rule_ok = 1'b0; // [R:WAKE]
    if (r_op == 3'd3 && r_f == 3'd5)                             rule_ok = 1'b0; // [R:OUT-PC]   out pc (OSR)
    if (r_op == 3'd5 && r_f == 3'd5 && tsrc(r_s))                rule_ok = 1'b0; // [R:MOV-PC]
    // ---- Waits read only environment pins (flag waits read the shared flags)
    if (r_op == 3'd1 && instr[6:5] == 2'd0 && !envmask[r_idx])   rule_ok = 1'b0; // [R:WAIT-GPIO] absolute pin
    if (r_op == 3'd1 && instr[6:5] == 2'd1 && !r_env_in[r_idx])  rule_ok = 1'b0; // [R:WAIT-PIN]  IN_BASE + index
    if (r_op == 3'd1 && instr[6:5] == 2'd3 && !r_env_in[{1'b0, r_idx[2:0]}]) rule_ok = 1'b0; // [R:WAIT-EDGE]
    // ---- Pin feedback: no data reaches an environment pin that loops back
    if ((r_dout & envmask & fbmask) != 16'h0000)                 rule_ok = 1'b0; // [R:FB-OUT]
    if ((r_dmov & envmask & fbmask) != 16'h0000)                 rule_ok = 1'b0; // [R:FB-MOV]
    if ((r_mirror & envmask & fbmask) != 16'h0000)               rule_ok = 1'b0; // [R:FB-DIFF]
    // ---- The MAC is outside the proved class (mput/mget)
    if (r_op == 3'd4 && instr[4])                                rule_ok = 1'b0; // [R:MAC]
    // ---- Closure: no register outside T is written from data or from T
    if (r_op == 3'd2 && tsrc(r_f) && !tisr)                      rule_ok = 1'b0; // [R:IN-ISR]
    if (r_op == 3'd2 && tsrc(r_f) && r_crc_in && r_n1 && !tcrc)  rule_ok = 1'b0; // [R:IN-CRC]
    if (r_op == 3'd3 && r_f == 3'd1 && !tx)                      rule_ok = 1'b0; // [R:OUT-X]
    if (r_op == 3'd3 && r_f == 3'd2 && !ty)                      rule_ok = 1'b0; // [R:OUT-Y]
    if (r_op == 3'd3 && r_f == 3'd6 && !tisr)                    rule_ok = 1'b0; // [R:OUT-ISR]
    if (r_op == 3'd3 && r_crc_out && r_n1 && !tcrc)              rule_ok = 1'b0; // [R:OUT-CRC]  any destination
    if (r_op == 3'd5 && r_f == 3'd1 && tsrc(r_s) && !tx)         rule_ok = 1'b0; // [R:MOV-X]    also x + src
    if (r_op == 3'd5 && r_f == 3'd2 && tsrc(r_s) && !ty)         rule_ok = 1'b0; // [R:MOV-Y]    also y + src
    if (r_op == 3'd5 && r_f == 3'd3 && instr[4:3] != 2'd3 && tsrc(r_s) && !tcrc) rule_ok = 1'b0; // [R:MOV-CRC] (op 3 = swap V, H)
    if (r_op == 3'd5 && r_f == 3'd6 && tsrc(r_s) && !tisr)       rule_ok = 1'b0; // [R:MOV-ISR]
  end
