#!/bin/bash
# Chronium as a USB low-speed keyboard, plugged into a Mac: pre-flight, run
# and macOS-side record in one go (docs/usb-device.md, "Bench procedure:
# keyboard on a Mac").
#
#   tools/usb_keyboard_mac.sh [--bit FILE.bit] [--delay SECONDS] ["text to type"]
#
# 1. checks the Mac side (macOS, python3, pyserial);
# 2. checks the board link, the chip ID and the 50 MHz clock (fpga check);
# 3. checks that no Chronium keyboard is already on the USB bus;
# 4. starts recording the macOS USB log;
# 5. loads usb_ls_hid and waits for the Mac (python3 -m pemu.fpga usb-keyboard),
#    telling you when to plug in; once the Mac has configured the keyboard it
#    closes the Keyboard Setup Assistant and brings a TextEdit window to the
#    front, so the typed text lands there;
# 6. records what macOS saw (ioreg, system_profiler, hidutil) next to the
#    witness folder, and prints PASS or FAIL.
#
# The witness folder is test/board/<UTC date>-usb-keyboard-mac-<time>/ and
# the macOS records go to the same name with "-macos" added (a witness
# folder may hold only the files its SHA256SUMS lists).

set -u
REPO=$(cd "$(dirname "$0")/.." && pwd)
DELAY=10
BIT=""
TEXT=""
while [ $# -gt 0 ]; do
  case "$1" in
    --bit) BIT="$2"; shift 2 ;;
    --delay) DELAY="$2"; shift 2 ;;
    -h|--help) sed -n '2,21p' "$0"; exit 0 ;;
    *) TEXT="$TEXT${TEXT:+ }$1"; shift ;;
  esac
done
TEXT="${TEXT:-hello from chronium}"

say()  { printf '\n\033[1m%s\033[0m\n' "$*"; }
fail() { printf '\n\033[1;31mSTOP: %s\033[0m\n' "$*"; exit 1; }
ok()   { printf '  ok   %s\n' "$*"; }

say "1/6  The Mac side"
[ "$(uname -s)" = Darwin ] || fail "this script is for macOS (on Linux follow docs/usb-device.md)"
command -v python3 >/dev/null || fail "python3 not found"
python3 -c 'import serial' 2>/dev/null || fail "pyserial missing: run  python3 -m pip install pyserial"
case "$DELAY" in ''|*[!0-9]*) fail "--delay must be whole seconds" ;; esac
[ "$DELAY" -ge 5 ] || fail "--delay must be at least 5 s (time to bring TextEdit to the front)"
if [ -n "$BIT" ]; then [ -f "$BIT" ] || fail "no such bitstream file: $BIT"; fi
ok "macOS $(sw_vers -productVersion), $(python3 --version 2>&1), pyserial present"

cd "$REPO/sw" || fail "no sw/ folder in $REPO"

say "2/6  The board: serial link, chip ID, clock"
CHECK=$(python3 -m pemu.fpga check 2>&1)
echo "$CHECK" | sed 's/^/       /'
echo "$CHECK" | grep -q "Chronium found" || fail "no answer from the board. Is it on, the USB bitstream loaded, the micro-USB cable in?"
MHZ=$(echo "$CHECK" | sed -n 's/.*clocked at \([0-9.]*\) MHz.*/\1/p')
if [ -n "$MHZ" ] && [ "$MHZ" != "50.000" ]; then
  fail "Chronium runs at $MHZ MHz; usb_ls_hid needs 50 MHz (load the USB bitstream)"
fi
ok "board answers${MHZ:+, clock $MHZ MHz}"

say "3/6  Nothing called Chronium on the Mac's USB yet"
if ioreg -p IOUSB -w0 | grep -q "Chronium USB keyboard"; then
  fail "a Chronium keyboard is already attached: unplug the USB-C adapter, wait 5 s, run again"
fi
ok "USB bus clear"

STAMP=$(date -u +%Y-%m-%d)-usb-keyboard-mac-$(date -u +%H%M%S)
OUT="$REPO/test/board/$STAMP"
MAC="$OUT-macos"
mkdir -p "$MAC"
ioreg -p IOUSB -w0 > "$MAC/ioreg-before.txt" 2>&1

say "4/6  Recording the macOS USB log"
log stream --style compact --info \
  --predicate 'senderImagePath CONTAINS[c] "IOUSBHost" OR senderImagePath CONTAINS[c] "AppleUSB" OR subsystem == "com.apple.iokit.usb" OR eventMessage CONTAINS[c] "Chronium" OR process == "KeyboardSetupAssistant"' \
  > "$MAC/usb-log.txt" 2>&1 &
LOGPID=$!
disown "$LOGPID" 2>/dev/null
ok "log stream running (pid $LOGPID) -> $MAC/usb-log.txt"

finish() {
  kill "$LOGPID" 2>/dev/null
  sleep 1
  ioreg -p IOUSB -w0 > "$MAC/ioreg-after.txt" 2>&1
  ioreg -p IOUSB -l -w0 > "$MAC/ioreg-full.txt" 2>&1
  system_profiler SPUSBDataType > "$MAC/system-profiler-usb.txt" 2>&1
  system_profiler SPUSBHostDataType > "$MAC/system-profiler-usbhost.txt" 2>&1
  hidutil list > "$MAC/hidutil-list.txt" 2>&1
  { sw_vers; uname -a; } > "$MAC/mac.txt" 2>&1
}

say "5/6  Chronium becomes a keyboard"
osascript -e 'tell application "TextEdit" to make new document' >/dev/null 2>&1
osascript -e 'tell application "Terminal" to activate' >/dev/null 2>&1
cat <<EOF
  A new TextEdit window is open in the background.

  When the next lines say "Plug the cable into the PC now":
    -> plug the USB-C adapter into the Mac.
  If macOS asks "Allow accessory to connect?": click Allow.
  If the Keyboard Setup Assistant opens: ignore it; this script closes it.
  About $((DELAY - 3)) s after "configured", TextEdit comes to the front by
  itself and the text "$TEXT" is typed into it. Do not touch the keyboard
  or mouse until the line "typed ..." appears.
  Ctrl-C stops (nothing breaks; unplug the adapter afterwards).

EOF
ARGS=(--delay "$DELAY" --out "$OUT")
[ -n "$BIT" ] && ARGS+=(--bit "$BIT")
# Ctrl-C reaches python (which still writes its witness); this shell carries on.
trap ':' INT
python3 -u -m pemu.fpga usb-keyboard "${ARGS[@]}" "$TEXT" 2>&1 | tee "$MAC/console.txt" | while IFS= read -r line; do
  printf '%s\n' "$line"
  case "$line" in
    configured\;*)
      ( sleep $((DELAY - 3))
        pkill -x KeyboardSetupAssistant 2>/dev/null
        osascript -e 'tell application "TextEdit" to activate' >/dev/null 2>&1 ) & ;;
  esac
done
RC=${PIPESTATUS[0]}
trap - INT
finish

say "6/6  Result"
SEEN=no
grep -q "Chronium USB keyboard" "$MAC/ioreg-full.txt" "$MAC/system-profiler-usb.txt" \
  "$MAC/system-profiler-usbhost.txt" 2>/dev/null && SEEN=yes
grep -qi "0x1209" "$MAC/hidutil-list.txt" && HID=yes || HID=no
echo "  macOS lists 'Chronium USB keyboard' on USB:  $SEEN"
echo "  macOS lists it as a HID device (hidutil):    $HID"
echo "  usb-keyboard exit code:                      $RC (0 = every key report taken)"
echo "  witness folder:  $OUT"
echo "  macOS records:   $MAC"
if [ "$SEEN" = yes ] && [ "$RC" = 0 ]; then
  printf '\n\033[1;32mPASS\033[0m  Now check by eye that TextEdit shows exactly: %s\n' "$TEXT"
  echo "      Screenshot TextEdit, and System Information > USB with the device selected."
  exit 0
fi
printf '\n\033[1;31mFAIL\033[0m  Keep both folders (a fail is a result). See "If it fails" in docs/usb-device.md.\n'
exit 1
