# Data and edge times on the timed netlist: recorded result

The method, the result and the limits are in [docs/gl-claim.md](../../docs/gl-claim.md).
This folder holds the record.

The run took 6 h 23 min on 11 Dec 2026. It ran on a private self-hosted runner, as run 48801714147 of a
private repository. That run page is not public, so everything needed to check it is here.

| File | What it holds |
|---|---|
| `inputs.txt` | sha256 of the netlist, the three SDF files and the cell models; the harness commit; both simulator versions |
| `edges.tar.gz` | Every recorded pin change: `<job>.rtl.json` and `<job>.<corner>.json` for 18 jobs and 3 corners |
| `summary.md`, `summary.json` | The checks' output, made by `test/gl_claim.py` from those files |
| `gl_runs.txt` | Each of the 54 gate-level simulations: exit code, seconds, timing-check messages, SDF messages |
| `logs/<rtl, typ, slow, fast>.txt` | Per simulation, the pin changes of each pattern and the cocotb verdict, cut from the full logs |
| `timing-checks/<corner>.txt` | Every "Timing violation" message, by job. File paths are shortened to `in/` |

Check the table from the raw edges, no simulator needed:

```sh
mkdir -p /tmp/glc && tar -xzf test/gl-claim-results/edges.tar.gz -C /tmp/glc
python3 test/gl_claim.py /tmp/glc --json /tmp/glc/summary.json   # prints OVERALL: PASS
cmp /tmp/glc/summary.json test/gl-claim-results/summary.json
```

The same rerun from scratch is `.github/workflows/gl-claim.yaml` on GitHub's own runners.
