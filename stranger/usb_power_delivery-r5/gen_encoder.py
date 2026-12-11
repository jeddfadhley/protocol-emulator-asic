"""Generates encoder.pasm (engine 0). Run: python3 gen_encoder.py > encoder.pasm
Not used at run time; handin.py loads the generated encoder.pasm."""

# 4b5b codes, written b4..b0 (TASK.md / USB PD Table 5-1); b0 is sent first
CODES = ["11110", "01001", "10100", "10101", "01010", "01011", "01110", "01111",
         "10010", "10011", "10110", "10111", "11010", "11011", "11100", "11101"]
SYNC1, SYNC2, EOP = "11000", "10001", "01101"


def bits(code):
    return [int(c) for c in reversed(code)]       # b0 first


def emit(code, out, ind="    "):
    for b in bits(code):
        out.append(f"{ind}set flag, {b}            ; bit {b}")
        out.append(f"{ind}wait 1 flag 3            ; until the line engine has taken it")


L = []
L += """; USB PD BMC transmitter, engine 0: the encoder.
; Hands the line engine (engine 1, bmc.pasm) one bit at a time:
;   flag 0 = "send a 0", flag 1 = "send a 1", flag 2 then flag 0 = "end of frame";
;   engine 1 answers each with flag 3 (taken).
; Config: OUT_RIGHT, IN_RIGHT, PULL_THRESH 16, CRC_OUT, CRC32, CRC_FCS,
;   CRCPOLY 0x04C1 / CRCPOLY_X 0x1DB7. No pins.
; Host pushes: header, then each data object as low 16 bits, high 16 bits.
; Registers: X = 16-bit data words left, Y = return address (page 0) of a
;   4b5b symbol routine, ISR = nibble, OSR = data, CRC = CRC-32.
.program pd_encoder
.define RD @RD@
.define R1 @R1@
.define R2 @R2@
; ---------------- page 0: frame control, all return points ----------------
    jmp start                  ; restart lands here
dnib:                          ; one nibble of header/data, fed to the CRC bit by bit
    mov isr, null
    out y, 1
    in y, 1
    out y, 1
    in y, 1
    out y, 1
    in y, 1
    out y, 1
    in y, 1
    in null, 12                ; ISR = nibble
    set y, RD
    page 1
    mov pc, isr                ; -> symbol table
rd:
    jmp !osre, dnib
    jmp !x, crc
    jmp x--, pw
pw:
    pull block                 ; next 16 bits of a data object
    jmp dnib
crc:
    mov osr, crc               ; CRC bits 15..0 (FCS view: bitrev16(~V))
c1:
    out isr, 4                 ; (n > 1: CRC not fed while it is sent)
    set y, R1
    page 1
    mov pc, isr
r1:
    jmp !osre, c1
    mov crc, crc swap
    mov osr, crc               ; CRC bits 31..16
c2:
    out isr, 4
    set y, R2
    page 1
    mov pc, isr
r2:
    jmp !osre, c2
    ljmp eop
start:
    pull block                 ; header (waits here between frames)
    mov y, osr
    out null, 12               ; (n > 1: does not feed the CRC)
    out x, 3                   ; X = Number of Data Objects (bits 14..12)
    mov osr, y                 ; header back in OSR, 16 bits to send
    mov x, x + x               ; X = 16-bit words of data objects
    mov crc, ~null             ; CRC preset 0xFFFFFFFF
    mov crc, crc swap
    mov crc, ~null
    ljmp preamble              ; preamble + SOP, comes back to dnib
""".splitlines()
n0 = sum(1 for s in L if s.startswith("    ")) + sum(1 for s in L if s.strip().startswith("ljmp"))
pad = 64 - n0
assert pad >= 0, n0
L += ["    nop"] * pad
L += ["; ---------------- page 1: symbol table (index = nibble) ----------------"]
L += [f"    jmp t{i:x}" for i in range(16)]
for i in range(16):
    L += [f"t{i:x}:", f"    ljmp sym{i:x}"]
L += ["    nop"] * (64 - 16 - 32)
L += ["; ---------------- page 2: preamble and SOP ----------------",
      "preamble:",
      "    set y, 31                  ; 32 x (0, 1) = 64 bits",
      "pre:"]
emit("0", L)
emit("1", L)
L += ["    jmp y--, pre"]
L += ["    ; SOP: Sync-1 x3, Sync-2"]
for c in (SYNC1, SYNC1, SYNC1, SYNC2):
    emit(c, L)
L += ["    ljmp dnib"]
L += ["eop:"]
emit(EOP, L)
L += ["    set flag, 2                ; end of frame: trailing edge, then idle",
      "    set flag, 0",
      "    wait 1 flag 3              ; taken after the inter-frame gap",
      "    ljmp start"]
L += ["; ---------------- symbol routines: 5 bits, return to Y in page 0 ----------------"]
for i, c in enumerate(CODES):
    L += [f"sym{i:x}:                       ; {i:X} = {c}"]
    emit(c, L)
    L += ["    page 0", "    mov pc, y"]
text = "\n".join(L)
import os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "sw"))
from pemu import assemble
lab = assemble(re.sub(r"@\w+@", "0", text)).labels
for k in ("rd", "r1", "r2"):
    assert lab[k] < 32                 # `set y` takes 0-31
    text = text.replace(f"@{k.upper()}@", str(lab[k]))
print(text)
