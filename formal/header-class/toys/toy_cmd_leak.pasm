.program toy_cmd_leak
; A toy for testing the harness before the note is sealed: a flag, a preset word that is payload,
; then a word whose first 5 bits out are the header, then payload through the CRC.
.side_set 1
.wrap_target
    wait 1 flag 0       side 0
    pull                side 0
    mov crc, osr        side 0
    pull                side 0      ; header: 4 bits of count, 1 bit of kind
    out x, 4            side 0
    out y, 1            side 0
    out null, 11        side 0
    jmp !y, bit         side 0
    nop                 side 0 [2]
bit:
    out pins, 1         side 1
    out y, 1            side 1
    jmp !y, even        side 1
    nop                 side 1
even:
    jmp x--, bit        side 0
    mov pins, crc       side 0
.wrap
