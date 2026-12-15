.program ratiostrobe
.wrap_target
    pull block              ; n, then n raw words via TX DMA

    ; Seed the left-justified 12-bit CRC with 0x5A3.
    set x, 5
    mov isr, x
    set x, 10
    in x, 4
    set x, 3
    in x, 4
    in null, 4
    mov crc, isr

    mov x, osr
    set y, 1
    mov y, y + x            ; n payload words and one CHECK still to load
    jmp x--, header         ; n >= 1, so X becomes H
header:
    mov isr, x
    set x, 1                ; header takes only the last digit
    jmp update

more:                       ; tick 539, more digits of this word
    nop              [31]
    jmp slot         [28]

check:                      ; tick 541, take the high 12 bits of CRC
    mov osr, crc     [31]
    out isr, 12
    mov osr, isr
    out null, 4
    jmp slot         [23]

next_word:                  ; tick 540 of previous slot
    jmp !y, check
    pull block
    mov isr, osr
    set x, 0                ; full word
update:
    ; Polynomial 1 rotates the 12-bit state, XORing the bit into bit 0.
    ; The top bit of n or the payload is zero. Feed it once, then all
    ; 16 bits of the saved H or payload (four more zeros, then 12 bits).
    out null, 1
    mov osr, isr
feed:
    out null, 1
    jmp !osre, feed
    mov osr, isr
    out null, 4
    jmp !x, slot     [19]
    out null, 9             ; H only

slot:                       ; tick 0, one tick per 20 ns
    mov pins, ~pins  [31]   ; toggle STB, using internal loopback
    mov isr, y       [4]    ; save remaining word count
    out x, 3                ; k, MSB first
    mov x, ~x
    set y, 8
    mov x, x + y            ; X = 7-k
    set y, 7
position:                   ; tick 42 + 60*i, Y = 7-i
    skip x!=y        [17]
    set pins, 1      [31]   ; DAT rises at 60 + 60*k
    nop              [7]
    set pins, 0             ; falls 40 clocks later
    jmp y--, position

    ; All paths reach the next STB write at tick 600.
    mov y, isr       [15]   ; 522
    jmp !osre, more         ; 538
    jmp y--, next_word      ; 539, fall through after CHECK

    nop              [31]   ; 540
    nop              [27]
    mov pins, null          ; 600, final falling STB edge
    push block              ; completion token
    set y, 3
gap:
    set x, 30
pause:
    jmp x--, pause   [31]
    jmp y--, gap
.wrap
