.program decode
; Engine 1. Input FIFO: capture duration (low word), DMA0_ADDR snapshot.
; RAM 0..3 label records, 4 next label, 5 capture end, 6 frame count,
; 32..111 groups of ten slots, 128..191 DMA1 results,
; 256..959 timestamps, reused for run counts and then nibbles.
; Flags 0 error, 1 high timeout, 2 done, 3 timeout at snapshot.

; X=196, Y=clock origin, CRC=256, CRC_X=-204.
    mput mac.mula, x
    pull
    mov y, y + osr
    set x, 5
    mput mac.pw, x
    mput mac.wr, y
    pull
    skip !flag 1
    set flag, 3
    skip !flag 0
    jmp error
    out x, 10
    skip !xodd
    jmp error          ; ends low
    mov y, crc
    jmp x!=y, nonempty
    jmp done
nonempty:
    set y, 15
    in y, 4
    in null, 6               ; 960, DMA exhausted
    mov y, isr
    skip x<y
    jmp error
    jmp x--, last_index
last_index:
    mov crc, crc swap
    mov isr, crc             ; keep -204 across the loop
    mov crc, x               ; last rising stamp index
    mov crc, crc swap        ; V=current, H=last
    mov x, crc
    mput mac.pw, x

; Convert pairs of timestamps to k in place. A width d gives
; X=d-1 even across TIME wrap. Keep d+4 for the lower bound.
run:
    mov x, crc
    mput mac.rd, x
    mov crc, crc swap
    mov y, crc
    mov crc, crc swap
    mget osr, mac.rdq
    jmp x!=y, span
    ljmp tail
span:
    set y, 1
    mov x, x + y
    mov crc, x
    mput mac.rd, x
    mov x, ~osr
    mget y, mac.rdq
    mov x, x + y
    set y, 5
    mov x, x + y
    mov osr, x
    set y, 8
    mov y, ~y
    mov x, x + y             ; d-5
    set y, 0
    jmp classify

error:
    set flag, 0
done:
    set flag, 2
halt:
    jmp halt

; Smallest k with d <= 204*k + 4. Even a too-long run here
; is bounded by capture/guard, so d-5 fits a signed word.
classify:
    mov y, ~y
    jmp y--, incremented
incremented:
    mov y, ~y
    mov x, x + isr
    skip xneg
    jmp classify
    set x, 19
    skip x>=y
    jmp bad_span
    mput mac.mul, y
    mov x, osr
    mov osr, y
    mget y, mac.acc0
    skip x>=y                ; d+4 >= 196*k
    jmp bad_span
    mov y, osr
    mput mac.wr, y
    ljmp run
bad_span:
    ljmp error

; Last run. Replace its timestamp with the available width + 4,
; saturating if the timeout had already occurred at end of input.
tail:
    set x, 5
    mput mac.rd, x
    mov x, ~osr
    mget y, mac.rdq
    mov x, x + y
    set y, 5
    mov x, x + y
    skip !flag 3
    mov x, ~null
    mput mac.wr, x

; Count expanded slots before the final run. Start address 256.
    mov isr, null
    set x, 1
    in x, 1
    in null, 8
    mov crc, crc swap        ; V=last
    mov y, crc
    mov crc, isr             ; V=first
    mov osr, y               ; last
    mov x, crc
    mov isr, null
sum_loop:
    mput mac.rd, x
    set y, 1
    mov x, x + y
    mget y, mac.rdq
    mov y, y + isr
    mov isr, y
    mov y, osr
    jmp x!=y, sum_loop

; X=slot count, OSR=last index. Subtract 50 at a time
; until negative to get -k, counting frames in Y.
    mov x, isr
    set y, 24
    mov isr, y
    set y, 1
    in y, 1                 ; 49
    mov isr, ~isr           ; -50
    set y, 0

count_frames:
    mov y, ~y
    jmp y--, plus_frame
plus_frame:
    mov y, ~y
    mov x, x + isr
    skip xneg
    jmp count_frames
    mov isr, x              ; -k
    set x, 16
    skip x>=y
    jmp bad_span
    set x, 6
    mput mac.pw, x
    mput mac.wr, y
    mov x, ~isr
    set y, 1
    mov x, x + y
    set y, 20
    skip x<y
    jmp bad_tail
    mput mac.mul, x
    mov y, osr
    mput mac.rd, y
    mget y, mac.acc0
    mov isr, x
    mget x, mac.rdq
    skip x>=y               ; enough samples to reach slot 50
    jmp bad_tail
    mov x, osr
    mput mac.pw, x
    mput mac.wr, isr
    mov crc, crc swap
    mov crc, x
    mov crc, crc swap       ; V=first, H=last

; Expand in order. The low bit of the address is the level.
; OSR count marks groups of ten, ISR shifts left, oldest bit first.
    set x, 16
    mov x, x + x
    mput mac.pw, x
    mov osr, null
    mov isr, null
expand:
    mov x, crc
    mput mac.rd, x
    mget y, mac.rdq
    jmp y--, bit
bit:
    in x, 1
    out null, 1
    jmp !osre, more
    mput mac.wr, isr
    mov isr, null
    mov osr, null
more:
    jmp y--, bit
    mov crc, crc swap
    mov y, crc
    mov crc, crc swap
    jmp x!=y, advance
    jmp unpack
advance:
    set y, 1
    mov x, x + y
    mov crc, x
    jmp expand
bad_tail:
    ljmp error

; Read group count in frames. Store socket nibbles at 256 up.
unpack:
    set x, 6
    mput mac.rd, x
    set x, 16
    mov x, x + x
    mov crc, x               ; next group
    mov crc, crc swap
    mget y, mac.rdq
    mov crc, y               ; remaining frames
    mov crc, crc swap
    mov isr, x
    in null, 3
    mput mac.pw, isr
characters:
    set y, 3
character:
    mov x, crc
    mput mac.rd, x
    mov x, ~x
    jmp x--, next_group
next_group:
    mov crc, ~x
    mget isr, mac.rdq
    mov osr, ::isr
    out null, 6
    out x, 1
    jmp !x, start_ok
    jmp bad_uart
start_ok:
    out x, 4
    mput mac.wr, x
    out x, 4
    mput mac.wr, x
    out x, 1
    jmp !x, bad_uart
    ljmp y--, character
    mov x, crc
    mput mac.rd, x
    set y, 1
    mov x, x + y
    mov crc, x
    mget x, mac.rdq
    mov osr, ~x
    out x, 10               ; gap must be all ones
    jmp !x, gap_ok
bad_uart:
    ljmp error
gap_ok:
    mov crc, crc swap
    mov x, crc
    jmp x--, frame_dec
frame_dec:
    mov crc, x
    mov crc, crc swap
    jmp !x, labels
    ljmp characters
labels:
    set x, 6
    mput mac.rd, x
    mov isr, null
    set y, 1
    in y, 1
    in null, 8
    mov crc, isr             ; socket pointer
    mov crc, crc swap
    mget x, mac.rdq
    mov crc, x               ; remaining frames
    mov crc, crc swap

; Label records are zero if unseen. A leading 1 marks a used
; record, followed by a:3, h1:2, and (when closed) h2:2, b:3.
; Eight accepted sockets and no third ends force four pairs.
new_frame:
    set x, 0
    mput mac.pw, x
    mput mac.wr, x
    mput mac.wr, x
    mput mac.wr, x
    mput mac.wr, x
    mput mac.wr, x
socket:
    mov x, crc
    mput mac.rd, x
    mget osr, mac.rdq
    out isr, 2
    out x, 2
    mov osr, isr
    mput mac.rd, x
    mput mac.pw, x
    mget y, mac.rdq
    ljmp !y, open
    set x, 16
    mov x, x + x
    mov x, x + x
    skip x>=y               ; closed values are at least 1024
    jmp bad_label
    mov isr, y
    in osr, 2
    in crc, 3
    mput mac.wr, isr
    jmp next_socket
open:
    set y, 4
    mput mac.rd, y
    mget y, mac.rdq
    jmp x!=y, bad_label
    set y, 1
    mov isr, y
    in crc, 3
    in osr, 2
    mput mac.wr, isr
    mov x, x + y
    set y, 4
    mput mac.pw, y
    mput mac.wr, x
next_socket:
    mov x, crc
    set y, 1
    mov x, x + y
    mov crc, x
    mov osr, x
    out x, 3
    jmp !x, emit
    ljmp socket
bad_label:
    ljmp error
emit:
    set x, 0
    set y, 3
emit_one:
    mput mac.rd, x
    mov x, ~x
    jmp x--, next_label
next_label:
    mov x, ~x
    mget isr, mac.rdq
    push
    jmp y--, emit_one
    mov crc, crc swap
    mov x, crc
    jmp x--, dec_left
dec_left:
    mov crc, x
    mov crc, crc swap
    ljmp !x, done
    ljmp new_frame
