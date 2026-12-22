## Reflex latency, slow

### control — FAIL (X on uo_out)

No latency band printed.

4 SRAMs loaded, 6 timing violations.
- FAIL `Timing violation: $setuphold hold at 1.281 (module units), interval=0.001 limit=0.071, /__w/pemu-builds/pemu-builds/in/stdcell.v:1134, scope=tb.user_project._46373_`
- FAIL `Timing violation: $setuphold hold at 1.281 (module units), interval=0.011 limit=0.061, /__w/pemu-builds/pemu-builds/in/stdcell.v:1134, scope=tb.user_project._47473_`
- FAIL `Timing violation: $setuphold hold at 1.291 (module units), interval=0.011 limit=0.061, /__w/pemu-builds/pemu-builds/in/stdcell.v:1134, scope=tb.user_project._47154_`
- FAIL `Timing violation: $setuphold hold at 1.311 (module units), interval=0.051 limit=0.061, /__w/pemu-builds/pemu-builds/in/stdcell.v:1134, scope=tb.user_project._47156_`
- first stage `Timing violation: $setuphold setup at 181.27 (module units), interval=0.009 limit=0.089, /__w/pemu-builds/pemu-builds/in/stdcell.v:1133, scope=tb.user_project._47595_`
- first stage `Timing violation: $setuphold hold at 155321 (module units), interval=0.047 limit=0.061, /__w/pemu-builds/pemu-builds/in/stdcell.v:1134, scope=tb.user_project._47605_`

### edited — PASS

reflex: 200 falling edges, IN to OUT 61.304 to 81.140 ns (band 19.836 ns, clock 20.0 ns)

4 SRAMs loaded, 4 timing violations.
- FAIL `Timing violation: $setuphold hold at 1.281 (module units), interval=0.001 limit=0.071, /__w/pemu-builds/pemu-builds/in/stdcell.v:1134, scope=tb.user_project._46373_`
- FAIL `Timing violation: $setuphold hold at 1.281 (module units), interval=0.011 limit=0.061, /__w/pemu-builds/pemu-builds/in/stdcell.v:1134, scope=tb.user_project._47473_`
- FAIL `Timing violation: $setuphold hold at 1.291 (module units), interval=0.011 limit=0.061, /__w/pemu-builds/pemu-builds/in/stdcell.v:1134, scope=tb.user_project._47154_`
- FAIL `Timing violation: $setuphold hold at 1.311 (module units), interval=0.051 limit=0.061, /__w/pemu-builds/pemu-builds/in/stdcell.v:1134, scope=tb.user_project._47156_`

**slow verdict — FAIL**
