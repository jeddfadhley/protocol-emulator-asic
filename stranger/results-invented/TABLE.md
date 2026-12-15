# Invented-protocols round: model verdicts

Claude 27 of 30 pass, GPT 23 of 30 pass (model verdicts; the RTL rerun of all 60 hand-ins is in rtl-verdicts.txt).

| protocol | family | direction | Claude (model) | GPT (model) |
|---|---|---|---|---|
| f01b | new line code | rx | PASS | PASS |
| f02a | pulse position | rx | PASS | pass with host help |
| f02b | pulse position | tx | PASS | PASS |
| f03a | pulse width alphabet | rx | PASS | PASS |
| f03b | pulse width alphabet | rx | pass with host help | pass with host help |
| f04a | framing with stuffing | rx | PASS | PASS |
| f04b | framing with stuffing | tx | PASS | PASS |
| f05a | odd check | tx | PASS | PASS |
| f05b | odd check | rx | pass with host help | pass with host help |
| f06a | clock and data, new clocking | rx | PASS | PASS |
| f07a | clockless two-wire | tx | PASS | PASS |
| f07b | clockless two-wire | rx | PASS | PASS |
| f08a | parallel with strobe | rx | PASS | pass with host help |
| f08b | parallel with strobe | tx | PASS | PASS |
| f09a | run-length self-clocking | tx | PASS | PASS |
| f09b | run-length self-clocking | tx | PASS | PASS |
| f10b | multi-wire state | tx | PASS | PASS |
| f11a | announced rate | rx | PASS | PASS |
| f11b | announced rate | tx | PASS | PASS |
| f12a | time-slotted channels | tx | PASS | PASS |
| f12b | time-slotted channels | tx | PASS | PASS |
| f13a | error-correcting on the wire | rx | PASS | pass with host help |
| f13b | error-correcting on the wire | rx | PASS | pass with host help |
| f14b | gap semantics | tx | PASS | PASS |
| f15a | edge direction | rx | PASS | PASS |
| f15b | edge direction | tx | PASS | PASS |
| f16a | prefix-code symbols | tx | PASS | PASS |
| f17a | ratio coding | rx | PASS | PASS |
| f17b | ratio coding | tx | PASS | PASS |
| f18b | pulse counting | rx | pass with host help | pass with host help |

## Shared misses (both vendors missed a full pass on the same protocol)

A miss is any grade other than PASS, including pass with host help; it is not an outright fail. The pre-registration calls this table the shared-failure table. A shared miss is treated as a defect of the manual or the spec until shown otherwise (correlated failures of independent versions: Knight and Leveson, 1986).

- f03b
- f05b
- f18b
