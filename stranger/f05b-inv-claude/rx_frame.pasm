; RAILFLIP-T2 receiver, engine 1: frames -> words for the host.
;
; Config (handin.py): CLKDIV 0, MSB-first IN, no autopush, PULL_THRESH 16,
; JMP_PIN 8 (Z), CRC register = 1 (a constant "1" source for `in crc, 1`;
; CRC_IN is off). Its RX FIFO goes to the packet RAM through DMA channel 1.
;
; Bits come from engine 0: flag 1 = value, flag 0 = ready; flag 3 = end of
; frame. Engine 2 keeps the CRC: flag 5 tells it "feed this bit", flag 6 asks
; "is the CRC register 0?" and flag 4 is its answer being ready (it raises
; flag 2 first if the CRC is wrong). Flag 2 = this frame is bad (any engine).
;
; One frame gives these words, in order:
;   ch                (3 bits)
;   k                 (3 bits)
;   word 1 .. word k  (16 bits each)
;   status            1 = frame good; 0 = bad (CRC, closing, length, timing)
; If a frame ends before its 16k+16 bits, the program raises flag 7 (sticky:
; the capture is invalid; the words of that frame are incomplete).
;
; Checks: n = 16k+16 (no bit after the closing before the end of frame, and
; no end of frame before it); CRC (engine 2); closing: its last bit is 1
; and Z is low after the frame (= an even count of zeros in the bits before
; the closing's last one, which is the parity rule; O low then follows from
; the even bit count n).
;
; One bit loop serves every field: the OSR count counts the field's bits and
; Y holds the address of the code that runs when the field is complete (the
; handlers are at addresses 0-31, so `set y` reaches them).
; X: words still to come; X < 0 (bit 15) in the closing field, whose two
; bits are not fed to the CRC.
.program rx_frame
.define CH_DONE 3
.define K_DONE 8
.define W_DONE 13
.define CRC_DONE 16
.define CL_DONE 21

frame:
    set x, 0
    set y, CH_DONE
    jmp three
ch_done:                        ; (address CH_DONE)
    push                        ; ch
    set y, K_DONE
three:
    mov osr, null
    out null, 13                ; 3 bits to come
    jmp bit
k_done:                         ; (K_DONE)
    mov x, isr                  ; X = k
    push                        ; k
    set y, W_DONE
    jmp x--, w_start
    jmp crc_start
w_done:                         ; (W_DONE)
    push                        ; a word
    jmp x--, w_start
    jmp crc_start
crc_done:                       ; (CRC_DONE) the CRC bits are checked by engine 2
    mov x, ~null                ; closing bits: not fed to the CRC
    mov osr, null
    out null, 14                ; 2 bits: closing
    set y, CL_DONE
    jmp bit
cl_done:                        ; (CL_DONE)
    skip flag 1
    set flag, 2                 ; the closing's last bit must be 1
    skip !pin
    set flag, 2                 ; Z high after the frame: parity rule broken
    mov isr, null
end_wait:                       ; now only the end of the frame may come
    wake flag 3
    wait 1 flag 0
    skip flag 3
    set flag, 2                 ; another bit: the frame is too long
    skip flag 3
    jmp end_wait
    clr flag, 3
check:
    set flag, 6                 ; ask engine 2 for the CRC check
    wait 1 flag 4               ; answered (flag 2 raised if wrong)
    skip flag 2
    in crc, 1                   ; status 1 = good
    clr flag, 2
    push                        ; status
    jmp frame

short:                          ; the frame ended before its last bit
    clr flag, 3
    set flag, 7
    set flag, 2
    mov isr, null
    jmp check

crc_start:
    set x, 0
    set y, CRC_DONE
    mov osr, null
    out null, 8                 ; 8 bits: CRC
    jmp bit
w_start:
    mov osr, null               ; 16 bits: a word
bit:
    wake flag 3                 ; end of frame ...
    wait 1 flag 0               ; ... or the next bit
    skip !flag 3
    jmp short                   ; the frame ended early
    skip flag 1
    in null, 1                  ; bit 0
    skip !flag 1
    in crc, 1                   ; bit 1
    skip xneg
    set flag, 5                 ; feed it to the CRC (not the closing bits)
    out null, 1
    jmp !osre, bit
    mov pc, y                   ; the field is complete
