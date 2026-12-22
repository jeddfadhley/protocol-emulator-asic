### Corner typ: timing checks
- simulations with the 4 timed SRAM shells loaded: 18 of 18
- SRAM timing violations: 0
- cell timing violations: 324 ($setuphold setup: 180, $setuphold hold: 144)
  - allowed, input synchroniser first stage u_core.sync1: 162
  - allowed, power-up (before 2 ns): 144
  - allowed, power-up (before 2 ns), line cut by other log output: 18
**verdict: ok**
