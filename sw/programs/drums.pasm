.program drums
.side_set 1
; The band's drum machine (engine 2), self-timed from one word per hit.
; Pins: side-set = pin 8 (the tone: kick body, snare body), out_base = pin 9
; (the noise), out_count 1. The CRC unit is the noise source: a 16-bit
; LFSR, polynomial 0x8005, stepped by `out null, 1` (SHIFT.CRC_OUT; the OSR
; is 0 then, so it feeds zeros). The engine owns the MAC (MAC_CTRL = 6):
; CFG S = 16, A and B unsigned.
;
; A word: [15:13] kind (0 rest, 1 kick, 2 snare, 3 hat, 4 kick + snare),
; [12:0] G: the hit starts after a gap of G units of 1,027 ticks (+1).
;
; Every sound is made of 34-tick frames (29 kHz, above hearing; the mixer's
; RC and any amplifier remove it). In a frame:
;   - the noise pin follows the LFSR's bit for 2v + 4 ticks, then is low;
;   - the tone pin is high for 2(v + 1) ticks ("high" frames), every other
;     tick of them ("mid" frames: half the level, exactly), or not at all
;     ("low" frames);
; so v (0-11) is the loudness. v comes from the envelope a (16 bits, in the
; CRC's hidden half H): v = (a >> 12) - 1; a hit ends when a >> 12 is 0. The
; MAC's ACC holds 65,536 c + n: the frame's padding c = 25 - 2v (RES) and the
; segment length n (ACC0).
;
;   kick:   a tone with no 3rd harmonic: high 120 degrees, mid 60, low 120,
;           mid 60 (a 120-degree pulse has no 3rd harmonic; the mid steps
;           remove the even ones). Once a period, a and the pitch are
;           updated: a <- a (1 - 224 n / 65,536) with n = frames per 60
;           degrees, an exponential fade; and n = 95 - (a^2 >> 25), so the
;           pitch falls with the square of the fade, 207 Hz down to 52 Hz.
;           A short click (16 frames of noise) starts it. 129 ms long.
;   kick + snare: the same, with the noise pin playing noise all along.
;   snare:  a 180 Hz square body (its first cycle 226 Hz) and the noise,
;           both fading together (about 55 ms); the body stops after 6
;           cycles, the noise goes on: 139 ms long.
;   hat:    noise, fading in about 13 ms, 36 ms long.

    jmp top             side 0      ; 0, 1: rest (and the engine's start)
    nop                 side 0
    ljmp kick           side 0      ; 2, 3
    ljmp snare          side 0      ; 4, 5
    ljmp hat            side 0      ; 6, 7
    ljmp kicksnare      side 0      ; 8, 9
top:
    pull                side 0
    out isr, 3          side 0      ; kind
    out x, 13           side 0      ; gap
gap:
    jmp !x, go          side 0
    set y, 31           side 0
inner:
    nop                 side 0 [15]
    jmp y--, inner      side 0 [15]
    jmp x--, gap        side 0
go:
    mov x, isr          side 0
    mov x, x + x        side 0
    mov pc, x           side 0      ; the table above

; ----- the noise voice, continued: v, c and n for the next n + 1 frames -----
nfin:                               ; y = v, OSR = n
    mov isr, y          side 0
    mov y, y + y        side 0
    mov y, ~y           side 0
    set x, 26           side 0
    mov x, x + y        side 0      ; c = 25 - 2v
    mov y, ~null        side 0
    mput mac.mula, y    side 0
    mput mac.mul, x     side 0 [2]
    set y, 1            side 0
    mput mac.mula, y    side 0
    mov y, osr          side 0
    mov y, y + x        side 0
    mput mac.macc, y    side 0 [2]  ; ACC = 65,536 c + n
    mov osr, null       side 0
    mget y, mac.acc0    side 0
    ljmp nframe         side 0

    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
; ----- the kick, and the kick with the snare -----
kick:                               ; the click: V = OSR = 0xFFFF, so the LFSR
    mov x, ~null        side 0      ; is fed its own top bit and shifts out to 0
    mov crc, x          side 0      ; in 16 frames: 16 frames of noise, then none
    mov osr, x          side 0
    jmp kinit           side 0
kicksnare:
    set x, 31           side 0
    mov x, ::x          side 0
    mov crc, x          side 0      ; the noise seed 0xF800, fed zeros: noise all along
    mov osr, null       side 0
kinit:
    set x, 24           side 0
    mov x, x + x        side 0
    mov x, x + x        side 0
    mov x, x + x        side 0
    mov x, x + x        side 0
    mov x, x + x        side 0
    set y, 16           side 0
    mov x, x + y        side 0
    mput mac.cfg, x     side 0      ; S = 16, UA, UB
    set x, 3            side 0
    mov x, ::x          side 0      ; a = 0xC000
    mov crc, crc swap   side 0
    mov crc, x          side 0
    mov crc, crc swap   side 0      ; H = a
    set x, 11           side 0
    mov isr, x          side 0      ; v = 11
    mov y, ~null        side 0
    mput mac.mula, y    side 0
    set x, 3            side 0
    mput mac.mul, x     side 0 [2]  ; c = 3
    set x, 1            side 0
    mput mac.mula, x    side 0
    set x, 26           side 0
    mput mac.macc, x    side 0 [2]  ; n = 23 (the pitch for a = 0xC000)
    jmp kL              side 0
kL:                                 ; low, 120 degrees, less 2 frames for the update
    mget y, mac.acc0    side 0
    mov y, y + y        side 0
    jmp y--, kL0        side 0
kL0:
    jmp y--, kLf        side 0
kLf:
    mov pins, ::crc     side 0
    mov x, isr          side 0
kL1:
    nop                 side 0
    jmp x--, kL1        side 0
    mov pins, null      side 0
    out null, 1         side 0
    mget x, mac.res     side 0
kL2:
    jmp x--, kL2        side 0
    jmp y--, kLf        side 0
    mget y, mac.acc0    side 0      ; mid, 60 degrees
kMf:
    mov pins, ::crc     side 0
    mov x, isr          side 0
kM3:
    nop                 side 1
    jmp x--, kM3        side 0
    mov pins, null      side 0
    out null, 1         side 0
    mget x, mac.res     side 0
kM4:
    jmp x--, kM4        side 0
    jmp y--, kMf        side 0
    ljmp kH             side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
kH:                                 ; high, 120 degrees
    mget y, mac.acc0    side 0
    mov y, y + y        side 0
kHf:
    mov pins, ::crc     side 0
    mov x, isr          side 0
kH1:
    nop                 side 1
    jmp x--, kH1        side 1
    mov pins, null      side 0
    out null, 1         side 0
    mget x, mac.res     side 0
kH2:
    jmp x--, kH2        side 0
    jmp y--, kHf        side 0
    mget y, mac.acc0    side 0      ; mid, 60 degrees
kM1f:
    mov pins, ::crc     side 0
    mov x, isr          side 0
kM1:
    nop                 side 1
    jmp x--, kM1        side 0
    mov pins, null      side 0
    out null, 1         side 0
    mget x, mac.res     side 0
kM2x:
    jmp x--, kM2x       side 0
    jmp y--, kM1f       side 0
kupd:                               ; once a period: the fade and the pitch
    mov crc, crc swap   side 0
    mov x, crc          side 0
    mov crc, crc swap   side 0      ; a
    mput mac.mula, x    side 0
    mput mac.mul, x     side 0 [2]
    mget x, mac.res     side 0      ; a^2 >> 16
    mov osr, x          side 0
    out y, 7            side 0      ; e = a^2 >> 25
    mov y, ~y           side 0
    set x, 24           side 0
    mov x, x + x        side 0
    mov x, x + x        side 0
    mov x, x + y        side 0      ; n = 95 - e: frames per 60 degrees
    mov isr, x          side 0
    in null, 8          side 0
    mov y, ~isr         side 0      ; 65,535 - 256 n
    mov isr, x          side 0
    in null, 5          side 0
    mov y, y + isr      side 0      ; 65,535 - 224 n
    mov osr, x          side 0      ; (n)
    mov crc, crc swap   side 0
    mov x, crc          side 0
    mov crc, crc swap   side 0
    mput mac.mula, x    side 0
    mput mac.mul, y     side 0 [2]
    mget y, mac.res     side 0      ; a (1 - 224 n / 65,536)
    mov crc, crc swap   side 0
    mov crc, y          side 0
    mov crc, crc swap   side 0
    mput mac.mula, y    side 0
    set x, 16           side 0
    mput mac.mul, x     side 0 [2]
    mget y, mac.res     side 0      ; a >> 12
    jmp y--, kgo        side 0
    ljmp top            side 0      ; a >> 12 = 0 (-22 dB): the end
kgo:
    mov isr, y          side 0      ; v = (a >> 12) - 1
    mov y, y + y        side 0
    mov y, ~y           side 0
    set x, 26           side 0
    mov x, x + y        side 0      ; c = 25 - 2v
    mov y, ~null        side 0
    mput mac.mula, y    side 0
    mput mac.mul, x     side 0 [2]  ; ACC = 65,535 c
    set y, 1            side 0
    mput mac.mula, y    side 0
    mov y, osr          side 0
    mov y, y + x        side 0
    mput mac.macc, y    side 0 [2]  ; ACC = 65,536 c + n
    mov osr, null       side 0
    ljmp kL             side 0

    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
; ----- the snare -----
snare:
    set x, 31           side 0
    mov x, ::x          side 0
    mov crc, x          side 0      ; the noise seed 0xF800
    mov osr, null       side 0
    set x, 24           side 0
    mov x, x + x        side 0
    mov x, x + x        side 0
    mov x, x + x        side 0
    mov x, x + x        side 0
    mov x, x + x        side 0
    set y, 16           side 0
    mov x, x + y        side 0
    mput mac.cfg, x     side 0      ; S = 16, UA, UB
    set x, 3            side 0
    mov x, ::x          side 0      ; a = 0xC000
    mov crc, crc swap   side 0
    mov crc, x          side 0
    mov crc, crc swap   side 0
    set x, 11           side 0
    mov isr, x          side 0      ; v = 11
    mov y, ~null        side 0
    mput mac.mula, y    side 0
    set x, 3            side 0
    mput mac.mul, x     side 0 [2]  ; c = 3
    set x, 1            side 0
    mput mac.mula, x    side 0
    set x, 16           side 0
    mov x, x + x        side 0
    mov x, x + x        side 0
    set y, 3            side 0
    mov x, x + y        side 0
    mput mac.macc, x    side 0 [2]  ; n = 64: the first cycle 226 Hz
    ljmp sH             side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
    nop                 side 0
sH:
    mget y, mac.acc0    side 0
sHf:
    mov pins, ::crc     side 0
    mov x, isr          side 0
sH1:
    nop                 side 1
    jmp x--, sH1        side 1
    mov pins, null      side 0
    out null, 1         side 0
    mget x, mac.res     side 0
sH2:
    jmp x--, sH2        side 0
    jmp y--, sHf        side 0
    mget y, mac.acc0    side 0      ; low, less 1 frame for the update
    jmp y--, sLf        side 0
sLf:
    mov pins, ::crc     side 0
    mov x, isr          side 0
sL1:
    nop                 side 0
    jmp x--, sL1        side 0
    mov pins, null      side 0
    out null, 1         side 0
    mget x, mac.res     side 0
sL2:
    jmp x--, sL2        side 0
    jmp y--, sLf        side 0
    mov crc, crc swap   side 0      ; once a cycle: a <- a * 0.906
    mov x, crc          side 0
    mov crc, crc swap   side 0
    mput mac.mula, x    side 0
    set y, 23           side 0
    mov y, ::y          side 0      ; 0xE800
    mput mac.mul, y     side 0 [2]
    mget y, mac.res     side 0
    mov crc, crc swap   side 0
    mov crc, y          side 0
    mov crc, crc swap   side 0
    mput mac.mula, y    side 0
    set x, 16           side 0
    mput mac.mul, x     side 0 [2]
    mget y, mac.res     side 0      ; a >> 12
    set x, 6            side 0
    skip x<y            side 0      ; a >> 12 <= 6: the body ends, the noise goes on
    jmp stail           side 0
    jmp y--, sgo        side 0
sgo:
    mov isr, y          side 0      ; v = (a >> 12) - 1
    mov y, y + y        side 0
    mov y, ~y           side 0
    set x, 26           side 0
    mov x, x + y        side 0      ; c = 25 - 2v
    mov y, ~null        side 0
    mput mac.mula, y    side 0
    mput mac.mul, x     side 0 [2]
    set y, 1            side 0
    mput mac.mula, y    side 0
    set y, 20           side 0
    mov y, y + y        side 0
    mov y, y + y        side 0      ; n = 80: 180 Hz
    mov y, y + x        side 0
    mput mac.macc, y    side 0 [2]
    jmp sH              side 0
stail:
    set x, 25           side 0
    mov x, x + x        side 0
    mov osr, x          side 0      ; n = 50
    ljmp nset           side 0

    nop                 side 0
    nop                 side 0
    nop                 side 0
; ----- the noise voice (the hat, and the snare after its body) -----
; Frames of noise only, n + 1 at a time, then a <- a * 0.969 (a fade of
; about 1.1 n ms). The hat uses n = 11, the snare's tail n = 50.
hat:
    set x, 11           side 0      ; n
    mov osr, x          side 0
    set x, 31           side 0
    mov x, ::x          side 0      ; 0xF800: the noise seed
    mov crc, x          side 0
    set x, 3            side 0
    mov x, ::x          side 0      ; a = 0xC000
    mov crc, crc swap   side 0
    mov crc, x          side 0
    mov crc, crc swap   side 0      ; H = a, V = the seed
    set x, 24           side 0
    mov x, x + x        side 0
    mov x, x + x        side 0
    mov x, x + x        side 0
    mov x, x + x        side 0
    mov x, x + x        side 0      ; 768
    set y, 16           side 0
    mov x, x + y        side 0      ; CFG 0x310: S = 16, UA, UB
    mput mac.cfg, x     side 0
    jmp nset            side 0      ; (the first update sets v, c, n from a)
nframe:
    mov pins, ::crc     side 0
    mov x, isr          side 0
n1: nop                 side 0
    jmp x--, n1         side 0
    mov pins, null      side 0
    out null, 1         side 0
    mget x, mac.res     side 0
n2: jmp x--, n2         side 0
    jmp y--, nframe     side 0
nupd:
    mget y, mac.acc0    side 0      ; n
    mov osr, y          side 0
    mov crc, crc swap   side 0
    mov x, crc          side 0
    mov crc, crc swap   side 0
    mput mac.mula, x    side 0      ; A = a
    set y, 31           side 0
    mov y, ::y          side 0      ; 0xF800
    mput mac.mul, y     side 0 [2]
    mget x, mac.res     side 0      ; a * 0.969
    mov crc, crc swap   side 0
    mov crc, x          side 0
    mov crc, crc swap   side 0
nset:                               ; OSR = n; H = a
    mov crc, crc swap   side 0
    mov x, crc          side 0
    mov crc, crc swap   side 0
    mput mac.mula, x    side 0
    set x, 16           side 0
    mput mac.mul, x     side 0 [2]
    mget y, mac.res     side 0      ; a >> 12
    jmp y--, ngo        side 0
    ljmp top            side 0      ; a >> 12 = 0: the end
ngo:
    ljmp nfin           side 0      ; y = v = (a >> 12) - 1
