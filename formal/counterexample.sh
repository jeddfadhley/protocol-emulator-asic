# An interrupted solver, an inconsistent assumption set and a failed
# elaboration all need separate treatment from a reachable assertion failure.
found_counterexample() {
    [ "$1" -eq 1 ] &&
        grep -aq 'Assert failed in ' "$2" &&
        grep -aq 'Status: FAILED' "$2"
}
