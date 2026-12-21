# Run from the repository root.
set -eu
export PYTHONDONTWRITEBYTECODE=1
dir=stranger/squish-rx
check() {
    speed=$1
    shift
    echo "Testing $* at --slow $speed"
    python3 "$dir/generate.py" "$@"
    python3 stranger/kit/pio_check.py stranger/kit/run_receive.py squish-rx "$dir/signal.txt" "$dir/messages.json" --slow "$speed"
}
check 0 examples --jitter 0 --idle 0
check 220 mixed --idle 0
check 0 mixed --jitter -1
check 220 mixed --jitter 1
check 220 short --jitter -1
check 0 still
check 0 random --gap 0
check 220 random --gap 0 --idle 0
check 220 short --gap 16000 --idle 0
check 220 fast --jitter -1
check 220 slow --jitter 1 --idle 0
check 0 all
check 220 all
python3 "$dir/reject.py"
