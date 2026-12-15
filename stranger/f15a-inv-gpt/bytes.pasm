; Engine 1. Keep the most recent byte in ISR until the next symbol
; proves it was payload, or the gap proves it was K.
.program bytes
.define DATA 0
.define B 1
.define END 2
.define RISE 4
.define ACTIVE 5
.define ERROR 6

init:
    set x, 22
    mov isr, x
    set x, 2
    in x, 2                 ; 0x5a
    in null, 8
    mov crc, isr            ; c in bits 15..8
    mov isr, null
    set y, 16               ; remaining byte slots, including K
    mov osr, null
    out null, 8             ; OSRE means byte boundary (threshold 8)

event:
    wake flag END
    wait 1 flag DATA
    skip !flag END
    jmp finish
    jmp !osre, symbol
    set x, 16
    skip x!=y
    jmp first
    mov osr, isr
    push                    ; previous payload byte, right justified

; Polynomial 0x0100. Only one-bit OUTs clock the CRC. Each rotates
; c by one and XORs its incoming bit at the bottom of c. Feeding a
; zero and then b MSB first therefore gives rotl8(c,1) XOR b.
    out null, 7
    out null, 1
    set x, 7
bitloop:
    out null, 1
    jmp x--, bitloop
first:
    jmp y--, begin
    jmp failed              ; more than 16 bytes
begin:
    mov osr, null
symbol:
    set x, 0
    skip !flag RISE
    set x, 1
    in x, 1
    set x, 0
    skip !flag B
    set x, 1
    in x, 1
    out null, 2             ; count two bits, no CRC step
    jmp event

finish:
    clr flag, ACTIVE        ; +400 after last edge
    clr flag, END
    jmp !osre, failed       ; partial byte
    set x, 15
    skip x>=y
    jmp failed              ; no bytes
    skip x!=y
    jmp failed              ; only K
    in null, 8              ; align received K with CRC
    mov x, isr
    mov y, crc
    jmp x!=y, failed
    mov isr, ~null
    push                    ; 0xffff commits the message
    jmp init

failed:
    set flag, ERROR
    jmp failed
