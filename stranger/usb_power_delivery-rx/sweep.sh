#!/bin/sh
# usage (from the repository root): sweep.sh TAG "SIGGEN ARGS" SEEDS...
# One line per run; set SLOW="--slow 220" to slow the host port.
if [ "$1" = "--one" ]; then
  tag=$2; args=$3; s=$4
  python3 stranger/usb_power_delivery/siggen.py .tmp/$tag-$s --seed $s $args &&
  python3 stranger/kit/run_receive.py usb_power_delivery .tmp/$tag-$s.sig.txt .tmp/$tag-$s.msgs.json $SLOW |
    grep -E 'messages right|BROKEN' | sed "s/^/$tag seed $s: /"
  exit 0
fi
tag=$1; args=$2; shift 2
for s in "$@"; do echo $s; done | xargs -P 8 -n 1 sh "$0" --one "$tag" "$args"
