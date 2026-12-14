# Build the CAN sender for the LAUNCHXL-F28379D (CPU1, runs from flash).
#   make                 -> build/can_sender.out (ELF, for UniFlash) and build/can_sender.hex
#   make frames          -> regenerate frames.h from the declared seed (sw/pemu/can_chosen.py)
#   make sha             -> SHA-256 of the image (goes into --peer-fw-sha / the declaration)
# Paths: TI code generation tools as installed with CCS 21.0.1, and C2000Ware 5.02.00.00.

CGT       ?= /Applications/ti/ccs2101/ccs/tools/compiler/ti-cgt-c2000_25.11.1.LTS
C2000WARE ?= $(HOME)/ti/C2000Ware_5_02_00_00
DEV        = $(C2000WARE)/device_support/f2837xd
DLIB       = $(C2000WARE)/driverlib/f2837xd/driverlib

CC  = $(CGT)/bin/cl2000
HEX = $(CGT)/bin/hex2000
STRIP = $(CGT)/bin/strip2000
OUT = build

CFLAGS = -v28 -ml -mt --float_support=fpu32 --tmu_support=tmu0 --vcu_support=vcu2 --cla_support=cla1 \
         --abi=eabi -O2 --symdebug:none --define=CPU1 --define=_FLASH --define=_LAUNCHXL_F28379D \
         -I$(CGT)/include -I$(DEV)/common/include -I$(DLIB) -I. \
         --diag_warning=225 --diag_suppress=10063 --display_error_number
LDFLAGS = -z -m$(OUT)/can_sender.map --entry_point code_start --stack_size=0x200 --heap_size=0 \
          --rom_model --reread_libs --warn_sections -i$(CGT)/lib -i$(DLIB)/ccs/Release

SRC = main.c $(DEV)/common/source/device.c $(DEV)/common/source/F2837xD_CodeStartBranch.asm
OBJ = $(OUT)/main.obj $(OUT)/device.obj $(OUT)/F2837xD_CodeStartBranch.obj

all: $(OUT)/can_sender.out $(OUT)/can_sender.hex

$(OUT):
	mkdir -p $(OUT)

$(OUT)/main.obj: main.c frames.h | $(OUT)
	$(CC) $(CFLAGS) --obj_directory=$(OUT) -c main.c
$(OUT)/device.obj: $(DEV)/common/source/device.c | $(OUT)
	$(CC) $(CFLAGS) --obj_directory=$(OUT) -c $<
$(OUT)/F2837xD_CodeStartBranch.obj: $(DEV)/common/source/F2837xD_CodeStartBranch.asm | $(OUT)
	$(CC) $(CFLAGS) --obj_directory=$(OUT) -c $<

$(OUT)/can_sender.out: $(OBJ) $(DEV)/common/cmd/2837xD_FLASH_lnk_cpu1.cmd
	$(CC) $(CFLAGS) $(OBJ) $(LDFLAGS) -o $(OUT)/can_sender_full.out $(DEV)/common/cmd/2837xD_FLASH_lnk_cpu1.cmd -ldriverlib_eabi.lib -llibc.a
	$(STRIP) -o $@ $(OUT)/can_sender_full.out    # no symbols or build paths: the same bytes on any machine

$(OUT)/can_sender.hex: $(OUT)/can_sender.out
	$(HEX) --intel -romwidth=16 -memwidth=16 -o $@ $<

frames:
	cd .. && python3 -m pemu.can_chosen header > c2000_can_sender/frames.h

sha: $(OUT)/can_sender.out
	shasum -a 256 $(OUT)/can_sender.out $(OUT)/can_sender.hex

clean:
	rm -rf $(OUT)

.PHONY: all frames sha clean
