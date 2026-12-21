; TALLYHOP answerer, engine 0: receives and checks each ASK, picks the reply,
; sends it 2500 clocks after the request's last edge, logs accepted requests.
; CLKDIV 0: 1 tick = 1 clock = 1 sample.  LINE = pin 0 (open drain: PIN_OUT 0,
; the direction is toggled).  PULL_THRESH 12, TIMEOUT 600, no autopush/pull.
; Uses the MAC (given by engine 1) for its RAM port and its sums of products.
;
; Flags: 0 = hunting for 600 high   1 = a run was too short (engine 1 sets it)
;        2 = the reply is YES       3 = tables ready (start-up)
; Packet RAM (engine 1 writes the tables at start-up):
;   0-4   run length of class 0..4        5     run counter, 0x7FD8 + runs
;   6-10  weights 256 64 16 4 1           11    log write pointer
;   12    number of logged requests       16-26 C, then the YES digits + 1
;   32-37 NO: 900 340 160 340 100 0       38-49 YES: 700, ten runs, 0
;   56-62 37^6..37^0 mod 251              64    1
;   65..  received digits, each + 1       112-143 37^31..37^0 mod 1021
;   160.. log: try, tag, n, n data bytes per request answered YES
.program answer
.trap expired
    wait 1 flag 3           ; engine 1 has built the tables and given us the MAC

; ---- wait for LINE high for 600, then for a mark ----
hunt:
    set flag, 0
    wait 1 pin 0
    wait 0 pin 0 timeout
    jmp hunt                ; it fell too early
expired:                    ; a wait timed out: LINE kept one level for > 600
    jmp pin, exp_high
    jmp hunt                ; stuck low: no valid run is that long
exp_high:
    skip !flag 0
    jmp idle
    ljmp burst_end
idle:
    clr flag, 0
    wait 0 pin 0
    mov y, time             ; the mark starts
    clr flag, 1
    clr flag, 2
    set x, 5
    mov crc, x
    mov crc, crc swap       ; H = 5 - (class before the first data run)
    mov crc, ~y             ; V = ~(time of the last edge)
    mov isr, null           ; run counter = 0x7FD8
    set x, 31
    in x, 5
    set x, 30
    in x, 5
    set x, 24
    in x, 5
    set x, 5
    mput mac.pw, x
    mput mac.wr, isr
    mov isr, null           ; digits go to 65..
    set x, 2
    in x, 5
    set x, 1
    in x, 5
    mput mac.pw, isr
    mov isr, null           ; OSR = -464, ISR = -71
    set x, 14
    in x, 5
    set x, 15
    in x, 5
    mov osr, ~isr
    mov isr, null
    set x, 2
    in x, 5
    set x, 6
    in x, 5
    mov isr, ~isr
    wait 1 pin 0 timeout
    mov y, time
    mov x, crc
    mov x, x + y            ; X = mark length - 1
    mov crc, ~y
    mov x, x + osr
    skip !xneg
    jmp hunt                ; shorter than 465
    mov x, x + isr
    skip xneg
    jmp hunt                ; longer than 535: not an ASK
    ljmp runs
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page

; ---- one pass per data run; 61 clocks at most, the shortest run is 80 ----
runs:
    mov isr, null           ; OSR = -41, ISR = -19
    set x, 1
    in x, 5
    set x, 8
    in x, 5
    mov osr, ~isr
    set x, 18
    mov isr, ~x
.wrap_target
    wait any edge 0 timeout
    mov y, time
    set x, 5
    mput mac.inc, x         ; count the run
    mov x, crc
    mov x, x + y            ; X = length - 1
    mov crc, ~y
    mov crc, crc swap       ; V = 5 - previous class, H = ~time
    set y, 5
    mput mac.rd, y          ; read the counter (tested below)
    mov x, x + osr
    mov x, x + isr
    mov x, x + isr          ; X = length - 80
    skip !xneg
    jmp bad
class:                      ; Y = 5 - class; X = length - (80 + 60 class)
    mov x, x + osr
    skip !xneg
    jmp classed             ; 0..40: inside this class
    mov x, x + isr
    skip !xneg
    jmp bad                 ; 41..59: between two classes
    jmp y--, class
    jmp bad
classed:
    mov x, crc
    mov crc, y
    jmp y--, known
    jmp bad                 ; class 5
known:
    mov y, ~y
    mov x, x + y            ; X = class - previous class
    jmp !x, bad             ; a repeated class
    set y, 5
    skip !xneg
    mov x, x + y            ; X = digit + 1
    mov crc, crc swap
    mput mac.wr, x
    mget x, mac.rdq
    skip !xneg
    jmp bad                 ; 40 runs: too many
.wrap
bad:
    ljmp hunt

; ---- LINE high for > 600: the burst is over ----
burst_end:
    skip !flag 1
    jmp bad
    set x, 5
    mput mac.rd, x
    mget osr, mac.rdq       ; bits 5:2 = 8 + bytes, bits 1:0 = 0 if the count is right
    out null, 10
    out x, 1
    jmp !x, bad
    out y, 3
    jmp !y, bad
    out x, 2
    jmp !x, count_ok
    jmp bad
count_ok:
    ljmp check
    nop                     ; fill to the next page

; ---- c over 1, digits + 1: sum of products with 37^j, then mod 1021 ----
check:
    mov crc, crc swap
    mov crc, y
    mov crc, crc swap       ; H = number of data bytes n, V = ~(time of E)
    mov isr, null
    in y, 3
    in null, 2
    mov y, isr              ; Y = 4n
    set x, 4
    mov x, x + y
    mov osr, x              ; terms: 1 + 3 + 4n
    mov isr, null           ; 141
    set x, 4
    in x, 5
    set x, 13
    in x, 5
    mov x, ~y
    mov x, x + isr          ; 140 - 4n: 37^(3+4n)
    mput mac.pb, x
    mov isr, null
    set x, 2
    in x, 5
    in null, 5
    mput mac.pa, isr        ; 64
    set x, 1
    mput mac.bias, x        ; ACC = 0
    set x, 10
    mput mac.cfg, x
    mov x, osr
    mput mac.run, x
    mget x, mac.res         ; q = v >> 10
    mput mac.mula, x
    mov isr, null           ; -1021
    set x, 31
    in x, 5
    set x, 28
    in x, 5
    mov y, ~isr
    mput mac.macc, y        ; v - 1021 q, under 2042
    mget x, mac.acc0
    mov osr, x
    mov x, x + y
    skip !xneg
    mov x, osr              ; X = c
    set y, 16
    mput mac.pw, y
    mput mac.wr, x          ; R starts from it
    set y, 1
    mput mac.bias, y
    set y, 6
    mput mac.pb, y
    set y, 5
    mput mac.run, y         ; the five C digits (PA is there): C + 341
    mov isr, null           ; 341
    set y, 10
    in y, 5
    set y, 21
    in y, 5
    mov x, x + isr
    mget y, mac.acc0
    ljmp compare
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
compare:
    jmp x!=y, reply_no
    mov isr, null           ; 65: the try digit + 1
    set x, 2
    in x, 5
    set x, 1
    in x, 5
    mput mac.pa, isr
    mput mac.rd, isr
    mget x, mac.rdq
    set y, 4
    jmp x!=y, good
    ljmp hunt               ; C right but try 3: malformed
reply_no:
    ljmp wait_window

; ---- good: log try, tag, n and the bytes, add up the total ----
good:
    set flag, 2
    set y, 11
    mput mac.rd, y
    mget y, mac.rdq
    mput mac.pw, y
    set y, 0
    mov y, ~y
    mov x, x + y
    mput mac.wr, x          ; try
    set x, 10
    mput mac.pb, x
    set x, 1
    mput mac.run, x         ; steps PA past the try digit
    mput mac.bias, x
    set x, 9
    mput mac.pb, x
    set x, 2
    mput mac.run, x
    mget x, mac.acc0
    set y, 4
    mov y, ~y
    mov x, x + y
    mput mac.wr, x          ; tag
    mov crc, crc swap
    mov y, crc              ; n
    mov crc, crc swap
    mput mac.wr, y
    mov isr, null           ; -85
    set x, 2
    in x, 5
    set x, 20
    in x, 5
    mov isr, ~isr
    mov osr, null           ; total
    jmp y--, byte
byte:
    set x, 1
    mput mac.bias, x
    set x, 7
    mput mac.pb, x
    set x, 4
    mput mac.run, x
    mget x, mac.acc0
    mov x, x + isr
    mput mac.wr, x          ; data byte
    mov x, x + osr
    mov osr, x
    jmp y--, byte
    ljmp make_yes

; ---- YES: total digits, R = [C, digits + 1] . 37^j mod 251, its digits ----
make_yes:
    set x, 17
    mput mac.pw, x
    set y, 1
    mov isr, null
    in osr, 12
    in null, 4
    mov osr, isr
tdig:
    out x, 2
    mov x, x + y
    mput mac.wr, x
    jmp !osre, tdig         ; 12 bits
    mput mac.bias, y
    set x, 16
    mput mac.pa, x
    set x, 28
    mov x, x + x
    mput mac.pb, x          ; 56
    set x, 8
    mput mac.cfg, x
    set x, 7
    mput mac.run, x
    mov isr, null           ; -251
    set x, 7
    in x, 5
    set x, 26
    in x, 5
    mov y, ~isr
    mget x, mac.res         ; v -= 251 (v >> 8), twice: under 502
    mput mac.mula, x
    mput mac.macc, y
    mget x, mac.res
    mput mac.mula, x
    mput mac.macc, y
    mget x, mac.acc0
    mov osr, x
    mov x, x + y
    skip !xneg
    mov x, osr              ; X = R
    mov isr, null
    in x, 12
    in null, 4
    mov osr, isr
    out null, 4
    set y, 1
rdig:
    out x, 2
    mov x, x + y
    mput mac.wr, x
    jmp !osre, rdig         ; 8 bits
    ljmp make_runs
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page

; ---- the ten digits become run lengths ----
make_runs:
    set x, 19
    mov x, x + x
    set y, 1
    mov x, x + y
    mput mac.pw, x          ; 39
    set y, 4
    mov isr, ~y             ; -5
    mov osr, null           ; class before the first data run
    set y, 17
hop:
    mput mac.rd, y
    mget x, mac.rdq
    mov x, x + osr
    mov osr, x
    mov x, x + isr
    skip !xneg
    mov x, osr
    mov osr, x              ; class
    mput mac.rd, x
    mget x, mac.rdq
    mput mac.wr, x          ; its length
    set x, 1
    mov y, y + x
    set x, 27
    jmp x!=y, hop

; ---- wait until about 2500 after E; LINE must stay high ----
wait_window:
    mov isr, null           ; 2475 = 2 13 11
    set y, 2
    in y, 5
    set y, 13
    in y, 5
    set y, 11
    in y, 5
    mov y, isr
    ljmp early
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
    nop                     ; fill to the next page
early:
    skip pin
    jmp quit                ; someone else pulls LINE: stay off it
    mov x, crc
    mov x, x + time
    skip x>=y
    jmp early
    set y, 16
    mov y, y + y            ; NO list at 32
    skip flag 2
    jmp send
    set x, 11               ; YES: commit the log record
    mput mac.rd, x
    mput mac.pw, x
    mov crc, crc swap
    mget x, mac.rdq
    mov x, x + crc
    set y, 3
    mov x, x + y
    mput mac.wr, x          ; pointer += 3 + n
    set x, 12
    mput mac.inc, x         ; one more request
    set y, 19
    mov y, y + y            ; YES list at 38

; ---- send the runs listed from RAM[Y], ended by a 0 ----
send:
    mov x, time
    mov crc, x              ; V = time of the last edge (it is 2 ticks later)
    set pindirs, 1
low:
    mput mac.rd, y
    mget x, mac.rdq
    mov x, x + crc
    mov crc, x              ; V = time of the next edge
    set x, 1
    mov y, y + x
    mov x, ~time
    mov x, x + crc
low_run:
    jmp x--, low_run
    set pindirs, 0
    mput mac.rd, y
    mget x, mac.rdq
    jmp !x, quit            ; the last low run is out, LINE is released
    mov x, x + crc
    mov crc, x
    set x, 1
    mov y, y + x
    mov x, ~time
    mov x, x + crc
high_run:
    jmp x--, high_run
    set pindirs, 1
    jmp low
quit:
    ljmp hunt
