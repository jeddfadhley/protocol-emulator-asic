.program seesaw
; Engine 0. IN_BASE = EAST, JMP_PIN = WEST, OUT shifts right.
; ISR is the value so far, including the current (still growing) digit.
; CRC holds the first uncommitted RAM address. A = 1, ACC = value count.
; RDQ = checksum preceding the current pair of bursts.
.define BAD 0
.define WEST 1
.define SECOND 2
.define FIRST 3
.trap gap

    mput mac.mula,x          ; X preloaded with 1. Start with no pending frame.

; The timeout fired on the 600th quiet sample. Sample BAD before
; anything from the next message can set it. A simultaneous monitor
; set takes priority over our clear.
gap:
    skip !flag BAD
    jmp discard
    skip flag WEST
    jmp reset
    skip !flag SECOND
    jmp reset
    mget y,mac.rdq
    mov x,isr
    jmp x!=y,reset
    mget x,mac.acc0
    jmp !x,reset
    mov y,crc
    mov y,y+x
    mov crc,y
    mov isr,x
    push                     ; publish this many words via RX DMA
reset:
    clr flag, WEST
    clr flag, SECOND
    mov isr,null
    set flag, FIRST
    wake pin
    wait 1 gpio 8
    jmp pin,wrong_start
    wake pin
    wait 0 gpio 8
    mov osr,pins
    out y,2
    mov x,~time
    ljmp space
discard:
    clr flag, BAD
    jmp reset
wrong_start:
    set flag, BAD
    wait 0 gpio 9
    mov osr,pins
    out y,2
    mov x,~time
    ljmp space

; Complete a WEST pulse or increment its digit.
to_west:
    skip !flag WEST
    jmp repeat_w
    set flag, WEST
    in null,3
    jmp high_w
repeat_w:
    mov osr,isr
    out y,3
    set x,7
    skip x!=y
    set flag, BAD
    set y,1
    mov y,y+isr
    mov isr,y
    skip flag WEST
    jmp send_e
high_w:
    wake !pin
    wait 1 gpio 8            ; WEST fell or EAST intruded
    mov osr,pins
    out y,2
    mov x,~time
    ljmp space

send_e:
    ljmp high_e
space:
    ; +6 from the fall. If the wait woke on overlap, at least one
    ; wire will still be high at +1 for otherwise legal pulse widths.
    jmp !y,quiet
    set flag, BAD
    jmp stage
quiet:
    nop [1]
stage:
    ; +9. Initialize the speculative write pointer, count and
    ; remainder on the first pulse. Both paths use the same time.
    skip flag FIRST
    jmp ongoing
    mov y,crc
    mput mac.pw,y
    set y,1
    mput mac.bias,y
    clr flag, FIRST
    mput mac.rd,isr          ; ISR = 0 for the first EAST pulse
    jmp prepare
ongoing:
    nop [6]
prepare:
    ; +18. Prepare the next lookup address, even on repeats.
    ; 64*c + pair = 3*c + pair (mod 61).
    mov osr,isr
    out y,6
    mget osr,mac.rdq
    mov y,y+osr
    mov y,y+osr
    mov y,y+osr
    mov osr,y
    set y,25
    wake pin
    wait 1 gpio 8 timeout    ; +27 through +599 inclusive

    mov x,x+time             ; space - 3
    skip x>=y
    set flag, BAD
    set y,29
    mov y,y+y
    skip x<y
    set flag, BAD
    ljmp pin,to_west
    skip flag WEST
    jmp repeat_e
    clr flag, WEST
    mov x,osr
    mput mac.rd,x
    skip flag SECOND
    jmp half
    clr flag, SECOND
    mget x,mac.acc0
    set y,10
    jmp x!=y,store
    set flag, BAD
    jmp high_e
store:
    mput mac.wr,isr
    mov isr,null
    set y,1
    mput mac.macc,y
high_e:
    wake pin
    wait 0 gpio 8
    mov osr,pins
    out y,2
    mov x,~time
    ljmp space
half:
    set flag, SECOND
    in null,3
    jmp high_e
repeat_e:
    ljmp repeat_w
