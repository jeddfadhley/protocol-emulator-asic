.program pocket_argument
.side_set 1

; One engine tick = 10 clocks. CLK is side-set, DATA is the MOV/OUT pin.
; Each cell starts at tick 0, rises at 5 and falls at 15. Branches and
; extraction of the next bit fit inside the current cell.
.wrap_target
    pull                    side 0     ; opcode in [15:8], argument in [3:0]
    mov crc, null           side 0
    in osr, 4               side 0     ; build two copies in ISR[15:8]
    in osr, 4               side 0
    in null, 8              side 0
    set y, 4                side 0     ; number of argument bits still owed

opcode:
    out x, 1                side 0 [3] ; 16..19, feeds parity
    mov pins, x             side 0 [4] ;  0..4
    jmp !x, more            side 1 [9] ;  5..14
    jmp argument            side 0 [2] ; 15..17, insert even after opcode bit 8

argument:
    mov x, ::isr            side 0 [1] ; 18..19, put next argument bit in X[0]
    mov pins, x             side 0 [4] ;  0..4
    in x, 1                 side 1 [6] ;  5..11, shift ISR and feed parity
    set x, 0                side 1     ; 12
    skip x==y               side 1     ; 13, saturate Y at zero on replays
    jmp y--, more           side 1     ; 14, same timing if cancelled

more:
    jmp !osre, opcode       side 0     ; 15, threshold counts only opcode OUTs
    jmp !y, parity          side 0     ; 16
    jmp argument            side 0     ; 17, send the tail

parity:
    mov osr, crc            side 0 [2] ; 17..19, running XOR in bit 15
    out pins, 1             side 0 [4] ;  0..4
    nop                     side 1 [9] ;  5..14
    nop                     side 0 [4] ; 15..19
    mov pins, null          side 0     ; end of parity cell
    set x, 19               side 0
idle:
    jmp x--, idle           side 0 [9] ; 20 * 10 ticks = 2000 clocks
.wrap
