.program bytes
; Engine 0. Defer a completed byte until the next bit or boundary,
; then append a two-bit tag. Even a zero payload gives a nonzero word.
.define START 0
.define BIT 1
.define ONE 2
.define LONG 4
.define END 5
.define ERROR 7

    wait 1 flag START
begin:
    skip !flag END
    jmp done
    clr flag, LONG
    mov osr, null          ; count completed bytes with OUT
byte:
    jmp !osre, room
bad:
    set flag, ERROR
    jmp bad
room:
    set y, 7
more:
    ; Once a byte is due, even a snap and a bit fit within 192
    ; ticks. Bound this wait too, before TIME can wrap.
    set x, 31
pending:
    skip !flag BIT
    jmp got
    skip !flag START
    jmp bad
    jmp x--, pending [1]
    jmp bad
got:
    clr flag, BIT
    set x, 1
    skip !flag ONE
    in x, 1
    skip flag ONE
    in null, 1
    jmp y--, more
    out null, 1

    ; Allow a new bit or message. Idle long enough for an unambiguous
    ; gap sets LONG so even multiple wraps of TIME cannot hide it.
    set y, 9
outer:
    set x, 31
poll:
    skip !flag BIT
    jmp continued
    skip !flag START
    jmp boundary
    jmp x--, poll
    jmp y--, outer
    set flag, LONG
    wait 1 flag START
    jmp last
boundary:
    clr flag, START
last:
    set x, 2
    in x, 2
    push
    jmp begin
continued:
    set x, 1
    in x, 2
    push
    jmp byte
done:
    jmp done
