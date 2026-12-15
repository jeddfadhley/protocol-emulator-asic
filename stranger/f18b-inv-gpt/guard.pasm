; One independent width guard per wire. Since JMP_PIN is this
; wire, unrolled branches check every sample, even for a glitch.
; Engine 0 clears the shared reject flag at the end of the frame.
.program guard
.trap reject
    jmp start
reject:
    set flag, 0
    wait 0 pin 0
.wrap_target
start:
    wait 1 pin 0
    jmp pin,h1
    jmp reject
h1:
    jmp pin,h2
    jmp reject
h2:
    jmp pin,h3
    jmp reject
h3:
    jmp pin,h4
    jmp reject
h4:
    jmp pin,h5
    jmp reject
h5:
    jmp pin,h6
    jmp reject
h6:
    jmp pin,h7
    jmp reject
h7:
    jmp pin,h8
    jmp reject
h8:
    jmp pin,h9
    jmp reject
h9:
    jmp pin,h10
    jmp reject
h10:
    jmp pin,h11
    jmp reject
h11:
    jmp pin,h12
    jmp reject
h12:
    jmp pin,h13
    jmp reject
h13:
    jmp pin,h14
    jmp reject
h14:
    jmp pin,h15
    jmp reject
h15:
    jmp pin,h16
    jmp reject
h16:
    jmp pin,h17
    jmp reject
h17:
    jmp pin,h18
    jmp reject
h18:
    jmp pin,h19
    jmp reject
h19:
    jmp pin,h20
    jmp reject
h20:
    jmp pin,h21
    jmp reject
h21:
    jmp pin,h22
    jmp reject
h22:
    jmp pin,h23
    jmp reject
h23:
    jmp pin,h24
    jmp reject
h24:
    jmp pin,h25
    jmp reject
h25:
    jmp pin,h26
    jmp reject
h26:
    jmp pin,h27
    jmp reject
h27:
    wait 0 pin 0 timeout     ; +28 to +60 inclusive
    jmp pin,reject
    jmp pin,reject
    jmp pin,reject
    jmp pin,reject
    jmp pin,reject
    jmp pin,short_space
    jmp pin,short_space
    jmp pin,short_space
    jmp pin,short_space
    jmp pin,short_space
    jmp pin,short_space
    jmp pin,short_space
    jmp pin,short_space
    jmp pin,short_space
    jmp pin,short_space
    jmp pin,short_space
    jmp pin,short_space
    jmp pin,short_space
    jmp pin,short_space
    jmp pin,short_space
    jmp pin,short_space
    jmp pin,short_space
    jmp pin,short_space
    jmp pin,short_space
    jmp pin,short_space
    jmp pin,short_space
    jmp pin,short_space
.wrap
short_space:
    ljmp reject
