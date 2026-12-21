; TALLYHOP asker, engine 0, CLKDIV 0 (1 tick = 1 sample). Owns the MAC.
; Line = pin 0, open drain: PIN_OUT stays 0, "pindirs 1" pulls low.
; Flags: 0 = line high for 3000, 1 = line high for 10000 (both from gap.pasm)
;        2 = the last try got no valid reply, 3 = the reply being read has a YES's run count
; Packet RAM (all of it written by this program):
;   0 C sent   1 S own sum   2 address just after the data digits
;   8..31  edge times of a reply     20..29 its digits (once read)
;   32..68 run counts to send, 0 ends
;   80..   request digits + 1 (80 = try + 1), 0 ends
; CRC holds the constant 1 throughout.
; The nops between pages are padding, never run.
.program ask
.trap burst_end
.define AC 0
.define AS 1
.define AEND 2
.define T0 8
.define DR 20
    set x, 1
    mov crc, x
main:                       ; ---- take a message, store its digits + 1, sum it
    pull                    ; tag:4 n:4 byte0:8, then two bytes a word
    set x, 1
    mput mac.mula, x        ; A = 1: MACC adds up the bytes
    mov x, null
    mput mac.mul, x         ; ACC = 0
    set y, 20
    mov y, y + y
    mov y, y + y            ; 80
    mput mac.pw, y
    mov y, crc
    mput mac.wr, y          ; try + 1 = 1
    out x, 2
    mov x, x + y
    mput mac.wr, x
    out x, 2
    mov x, x + y
    mput mac.wr, x
    out y, 4                ; n
bytes:
    pull ifempty
    jmp y--, b1             ; always taken: Y = bytes left after this one
b1: mov isr, null
    out x, 2
    in x, 2
    mov x, x + crc
    mput mac.wr, x
    out x, 2
    in x, 2
    mov x, x + crc
    mput mac.wr, x
    out x, 2
    in x, 2
    mov x, x + crc
    mput mac.wr, x
    out x, 2
    in x, 2
    mov x, x + crc
    mput mac.wr, x
    mput mac.macc, isr
    jmp !y, loaded
    jmp bytes
loaded:
    mov x, null
    mput mac.wr, x          ; end of digits
    set x, AS
    mput mac.pw, x
    mget y, mac.acc0
    mput mac.wr, y
    ljmp try
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
; ==== page 1
try:                        ; ---- C over the digits before it
    mov isr, null
    set x, 1
    in x, 5
    set x, 5
    in x, 5
    mput mac.mula, isr      ; A = 37
    mov isr, crc            ; c = 1
    set y, 20
    mov y, y + y
    mov y, y + y            ; 80
cl: mput mac.rd, y
    mget x, mac.rdq         ; d + 1
    jmp !x, cend
    mput mac.mul, isr
    mget isr, mac.acc0
    mov x, x + isr          ; v = 37 c + d + 1 < 65536
    mov osr, x              ; v = 1024 a + b  is congruent to  3 a + b (mod 1021)
    out x, 6
    mov isr, x
    mov x, x + isr
    mov x, x + isr
    out isr, 10
    mov x, x + isr
    mov isr, x              ; c, not fully reduced (at most 1212)
    mov y, y + crc
    jmp cl
cend:                       ; reduce: c >= 1021 exactly when c + 3 >= 1024
    set x, 3
    mov x, x + isr
    mov osr, x
    out x, 6
    jmp !x, cok
    out isr, 10
cok:
    set x, AC
    mput mac.pw, x
    mput mac.wr, isr
    set x, AEND
    mput mac.pw, x
    mput mac.wr, y
    mput mac.pw, y          ; the five digits of C, + 1
    mov osr, isr
    out null, 6
    set y, 4
cd: out x, 2
    mov x, x + crc
    mput mac.wr, x
    jmp y--, cd
    mov x, null
    mput mac.wr, x          ; end
    ljmp runs
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
; ==== page 2
runs:                       ; ---- digits to run counts: 60 (k + 1) for class k
    set x, 30
    mov x, x + x
    mput mac.mula, x        ; A = 60
    set y, 31
    mov y, y + crc
    mput mac.pw, y          ; 32
    set y, 20
    mov y, y + y
    mov y, y + y            ; 80
    mov isr, null           ; k_prev = 0
rl: mput mac.rd, y
    mget x, mac.rdq
    jmp !x, rend
    mov osr, y
    mov x, x + isr          ; k_prev + digit + 1 = 1..8
    set y, 4
    mov y, ~y
    mov x, x + y            ; - 5
    set y, 5
    skip !xneg
    mov x, x + y            ; + 5 if that went negative
    mov isr, x
    mov x, x + crc
    mput mac.mul, x
    mget x, mac.acc0
    mput mac.wr, x
    mov y, osr
    mov y, y + crc
    jmp rl
rend:
    mput mac.wr, x          ; 0 ends the runs

gap:                        ; ---- the gap, timed by engine 1 from the last rise
    skip !flag 2
    jmp glong
    wait 1 flag 0
    jmp gok
glong:
    wait 1 flag 1
gok:
    set y, 31
    mov y, y + crc          ; 32: the runs
    skip pin
    jmp gap                 ; low after all: engine 1 starts the gap anew
                            ; ---- send: mark 500 low
    set pindirs, 1
    set x, 14               ; 1 + 1 + 15 * 32 + 18 = 500
    nop [17]
mk: jmp x--, mk [31]
hi: set pindirs, 0          ; a high run (or the release): 1+1+3+1+1+32+(v+1) = v + 40
    mput mac.rd, y
    mget x, mac.rdq         ; two stalls
    jmp !x, sent
    mov y, y + crc
    nop [31]
hw: jmp x--, hw
    set pindirs, 1          ; a low run: 1+1+3+1+32+(v+1)+1 = v + 40
    mput mac.rd, y
    mget x, mac.rdq
    mov y, y + crc
    nop [31]
lw: jmp x--, lw
    jmp hi
sent:
    ljmp listen
    nop
    nop
    nop
    nop
    nop
; ==== page 3
listen:                     ; ---- E is the rise on the wire, not our release
    set y, T0
    mput mac.pw, y
rise:
    wait 1 pin 0
    mov isr, null
    set x, 9
    in x, 5
    set x, 7
    in x, 5
    mov x, isr              ; 295: high for 600, or the ASK has not ended
w1: jmp pin, w1b
    jmp rise
w1b: jmp x--, w1
    mov isr, null
    set x, 5
    in x, 5
    set x, 18
    in x, 5
    mov x, isr              ; 178: to 970 after E, a fall is too early
w2: jmp pin, w2b
    jmp early
w2b: jmp x--, w2
    mov isr, null
    set x, 2
    in x, 5
    set x, 2
    in x, 5
    set x, 0
    in x, 5
    mov x, isr              ; 2112: to 5200 after E
w3: jmp pin, w3b
    jmp intime
w3b: jmp x--, w3
    ljmp bad                ; no reply

early:
    set x, 0                ; no room to count: can not come out as a YES or NO
    jmp fall
intime:
    set x, 12
fall:                       ; ---- write down the time of every edge
    mput mac.wr, time
    wait 1 pin 0 [1]
    mput mac.wr, time
    jmp x--, more
    set x, 0                ; too many runs: overwrite, X stays 0
    mput mac.pw, y
more:
    wait 0 pin 0 timeout    ; high for 600: burst_end
    jmp fall

burst_end:                  ; 6 low runs: YES?  3: NO?
    clr flag, 3
    set y, 9
    jmp x!=y, notno
    ljmp read
notno:
    set y, 6
    jmp x!=y, bad1
    set flag, 3
    ljmp read
bad1:
    ljmp bad
    nop
    nop
    nop
    nop
    nop
    nop
    nop
; ==== page 4
read:                       ; ---- mark: 700 or 900, +-65
    mov isr, null
    set x, 26
    skip !flag 3
    set x, 19
    in x, 5
    set x, 1
    skip !flag 3
    set x, 25
    in x, 5                 ; 833 or 633
    mov y, ~isr
    set x, T0
    mput mac.rd, x
    mget x, mac.rdq
    mov x, ~x
    mov x, x + y
    set y, 9
    mput mac.rd, y
    mget y, mac.rdq
    mov x, x + y            ; length - 835 or - 635
    mov isr, null
    set y, 4
    in y, 5
    set y, 3
    in y, 5
    mov y, isr              ; 131
    skip x<y
    jmp bad2
                            ; ---- data runs to digits
    mov isr, null
    set x, 1
    in x, 5
    set x, 2
    in x, 5
    set x, 5
    in x, 5
    mput mac.mula, isr      ; 1093: (n * 1093) >> 16 = n / 60 for n < 300
    set x, DR
    mput mac.pw, x
    set x, 9
    mov osr, x              ; first data run starts at T0 + 1
    mov isr, null           ; k_prev
    ljmp dl
bad2:
    ljmp bad
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
; ==== page 5
dl: mov y, osr
    mput mac.rd, y
    mget x, mac.rdq
    mov x, ~x
    mov y, y + crc
    mov osr, y
    mput mac.rd, y
    mget y, mac.rdq
    mov x, x + y            ; length - 1
    set y, 17
    mov y, y + y
    mov y, y + y
    mov y, ~y               ; -69
    mov x, x + y            ; length - 70
    mput mac.mul, x
    mget x, mac.acc1        ; class
    set y, 5
    skip x<y
    jmp bad3                ; in no class
    mov y, ~isr
    mov isr, x
    mov x, x + y            ; k - k_prev - 1
    set y, 5
    skip !xneg
    mov x, x + y
    set y, 4
    jmp x!=y, dok
    jmp bad3                ; the class repeats
dok:
    mput mac.wr, x
    mov x, osr
    set y, 13
    skip !flag 3
    set y, 19
    jmp x!=y, dl
    skip !flag 3
    jmp isyes
                            ; ---- NO: the digits must be 3 1 2 0
    mov isr, null
    set y, DR
nl: mput mac.rd, y
    mget x, mac.rdq
    in x, 2
    mov y, y + crc
    set x, 24
    jmp x!=y, nl
    mov y, isr
    mov isr, null
    set x, 6
    in x, 5
    set x, 24
    in x, 5
    mov x, isr              ; 0b11011000
    jmp x!=y, bad3
    clr flag, 2             ; a valid NO
    ljmp failed
isyes:
    ljmp yes
bad3:
    ljmp bad
    nop
    nop
    nop
    nop
    nop
; ==== page 6
yes:                        ; ---- YES: total against S, then R
    mov isr, null
    set y, DR
tl: mput mac.rd, y
    mget x, mac.rdq
    in x, 2
    mov y, y + crc
    set x, 26
    jmp x!=y, tl
    mov x, isr
    set y, AS
    mput mac.rd, y
    mget y, mac.rdq
    jmp x!=y, bad4
    mov isr, null
    set x, 1
    in x, 5
    set x, 5
    in x, 5
    mput mac.mula, isr      ; A = 37
    set y, AC
    mput mac.rd, y
    mget isr, mac.rdq       ; r = C as sent
    set y, DR
ql: mput mac.rd, y
    mget x, mac.rdq
    mov x, x + crc
    mput mac.mul, isr
    mget isr, mac.acc0
    mov x, x + isr          ; v = 256 a + b  is congruent to  5 a + b (mod 251)
    mov osr, x
    out x, 8
    mov isr, x
    mov x, x + x
    mov x, x + x
    mov x, x + isr
    out isr, 8
    mov x, x + isr
    mov isr, x              ; at most 1530
    mov y, y + crc
    set x, 26
    jmp x!=y, ql
    mov osr, isr
    mov isr, null
    set x, 7
    in x, 5
    set x, 26
    in x, 5                 ; 250
    mov y, ~isr             ; -251
    mov x, osr
ml: mov x, x + y
    skip xneg
    jmp ml
    mov x, x + isr
    mov x, x + crc          ; R
    mov osr, x
    mov isr, null
    ljmp rcheck
bad4:
    ljmp bad
    nop
    nop
    nop
    nop
; ==== page 7
rcheck:
    set y, 26
kl: mput mac.rd, y
    mget x, mac.rdq
    in x, 2
    mov y, y + crc
    set x, 30
    jmp x!=y, kl
    mov x, osr
    mov y, isr
    jmp x!=y, bad
    clr flag, 2             ; ---- ok
    mov isr, null
    set x, 1
    in x, 2
    set y, 20
    mov y, y + y
    mov y, y + y
    mput mac.rd, y
    mget x, mac.rdq
    in x, 2                 ; tries
    set y, AS
    mput mac.rd, y
    mget x, mac.rdq
    in x, 12
    push
    ljmp main

bad:
    set flag, 2             ; no valid reply
failed:
    set y, 20
    mov y, y + y
    mov y, y + y            ; 80
    mput mac.pw, y
    mput mac.rd, y
    mget x, mac.rdq         ; tries so far
    set y, 3
    jmp x!=y, again
    mov isr, null           ; ---- give up: 2 refused, 3 silent
    set x, 2
    skip !flag 2
    set x, 3
    in x, 2
    in y, 2
    in null, 12
    push
    ljmp main
again:
    mov x, x + crc
    mput mac.wr, x          ; the try digit, one higher
    set x, AEND
    mput mac.rd, x
    mget x, mac.rdq
    mput mac.pw, x
    mov x, null
    mput mac.wr, x          ; C goes, and is computed anew
    ljmp try
