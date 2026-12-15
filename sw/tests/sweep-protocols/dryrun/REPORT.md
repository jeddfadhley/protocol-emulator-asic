# Coverage sweep: report (dryrun)

Variants: 200. PASS 94, FAIL 0, INFEASIBLE 106, HARNESS 0

## Per dimension (feasible variants: pass / run; infeasible)

- **topology**: sync2: 19/19 (+30 inf.); sync3: 24/24 (+31 inf.); async1: 51/51 (+45 inf.)
- **code**: rz: 6/6 (+4 inf.); fm0: 2/2 (+5 inf.); fm1: 3/3 (+5 inf.); nrz: 6/6 (+3 inf.); pwm: 3/3 (+3 inf.); nrzi: 8/8 (+3 inf.); nrzs: 6/6 (+3 inf.); nrzinv: 6/6 (+5 inf.); clocked: 43/43 (+61 inf.); manch_ieee: 5/5 (+6 inf.); manch_thomas: 6/6 (+8 inf.)
- **framing**: word: 5/5 (+4 inf.); frame: 89/89 (+102 inf.)
- **rate_band**: >=3M: 0/0 (+55 inf.); 1M-3M: 8/8 (+36 inf.); <100k: 27/27; 300k-1M: 28/28 (+14 inf.); 100k-300k: 31/31 (+1 inf.)
- **W**: 5: 10/10 (+7 inf.); 6: 6/6 (+7 inf.); 7: 4/4 (+20 inf.); 8: 7/7 (+5 inf.); 9: 8/8 (+9 inf.); 10: 5/5 (+9 inf.); 11: 12/12 (+9 inf.); 12: 10/10 (+7 inf.); 13: 9/9 (+7 inf.); 14: 7/7 (+9 inf.); 15: 11/11 (+8 inf.); 16: 5/5 (+9 inf.)
- **N**: 1: 18/18 (+24 inf.); 2: 28/28 (+29 inf.); 3: 21/21 (+28 inf.); 4: 27/27 (+25 inf.)
- **order**: lsb: 46/46 (+50 inf.); msb: 48/48 (+56 inf.)
- **parity**: -: 89/89 (+102 inf.); odd: 1/1 (+1 inf.); even: 2/2 (+2 inf.); none: 2/2 (+1 inf.)
- **stop**: -: 89/89 (+102 inf.); 1: 5/5 (+3 inf.); 2: 0/0 (+1 inf.)
- **preamble**: -: 5/5 (+4 inf.); 0: 11/11 (+13 inf.); 1-7: 24/24 (+32 inf.); 8-16: 54/54 (+57 inf.)
- **sync**: -: 5/5 (+4 inf.); 0: 25/25 (+30 inf.); 4: 8/8 (+14 inf.); 5: 17/17 (+17 inf.); 6: 13/13 (+10 inf.); 7: 14/14 (+17 inf.); 8: 12/12 (+14 inf.)
- **crc**: -: 5/5 (+4 inf.); none: 29/29 (+42 inf.); w3/ones: 6/6 (+3 inf.); w4/ones: 3/3 (+1 inf.); w5/ones: 0/0 (+1 inf.); w6/ones: 1/1 (+2 inf.); w7/ones: 1/1 (+3 inf.); w8/ones: 6/6 (+2 inf.); w9/ones: 0/0 (+2 inf.); w10/ones: 2/2 (+2 inf.); w11/ones: 3/3 (+4 inf.); w12/ones: 4/4 (+2 inf.); w13/ones: 1/1 (+2 inf.); w14/ones: 3/3 (+1 inf.); w16/ones: 2/2 (+5 inf.); w3/zeros: 3/3 (+2 inf.); w4/zeros: 1/1 (+3 inf.); w5/zeros: 1/1 (+3 inf.); w6/zeros: 4/4 (+2 inf.); w7/zeros: 0/0 (+2 inf.); w8/zeros: 1/1 (+2 inf.); w9/zeros: 2/2 (+3 inf.); w10/zeros: 2/2 (+1 inf.); w11/zeros: 4/4; w12/zeros: 1/1 (+2 inf.); w13/zeros: 3/3 (+4 inf.); w14/zeros: 1/1 (+2 inf.); w15/zeros: 3/3 (+2 inf.); w16/zeros: 2/2 (+2 inf.)
- **stuff**: -: 5/5 (+4 inf.); none: 69/69 (+81 inf.); R3/s0: 2/2 (+4 inf.); R3/s1: 1/1 (+2 inf.); R4/s0: 1/1 (+5 inf.); R4/s1: 3/3; R5/s0: 2/2 (+5 inf.); R5/s1: 1/1; R6/s0: 1/1 (+1 inf.); R6/s1: 0/0 (+2 inf.); R7/s0: 3/3 (+1 inf.); R7/s1: 2/2; R8/s0: 3/3; R8/s1: 1/1 (+1 inf.)
- **idle**: 0: 56/56 (+63 inf.); 1: 38/38 (+43 inf.)
- **cpol**: -: 51/51 (+45 inf.); 0: 21/21 (+35 inf.); 1: 22/22 (+26 inf.)
- **cpha**: -: 51/51 (+45 inf.); 0: 22/22 (+26 inf.); 1: 21/21 (+35 inf.)

## Pairwise coverage (feasible variants)

Value pairs drawn in this run (any outcome): 2776; exercised on a feasible variant: 2156 (77.7 %). Pairs drawn only on infeasible variants are listed under the infeasible region.

## Instruction encodings used (feasible variants)

`clr flag` 94; `jmp (always)` 94; `jmp x--` 70; `ljmp !osre` 94; `ljmp !x` 20; `ljmp (always)` 12; `ljmp y--` 20; `mov crc, null` 28; `mov crc, x` 32; `mov osr, ::crc` 32; `mov osr, crc` 28; `mov pins, x` 94; `mov pins, y` 19; `mov pins, ~x` 17; `mov x, pins` 94; `mov x, x + x` 30; `mov x, y` 2; `mov x, ~null` 32; `mov x, ~y` 1; `mov y, y + x` 3; `mov y, ~y` 19; `nop` 62; `out x` 94; `pull block` 94; `set flag` 94; `set pins` 75; `set x` 94; `set y` 51; `skip !flag` 94; `skip !xodd` 10; `skip xodd` 9; `wait 1 flag` 94; `wake` 94

## Infeasible region

- too fast: 78
- no (ticks, divider) pair within 1 % of the rate: 28

Lowest infeasible rate per code (bit/s): clocked 117,284; fm0 2,649,814; fm1 2,226,281; manch_ieee 1,298,883; manch_thomas 424,804; nrz 2,013,961; nrzi 2,047,304; nrzinv 2,410,715; nrzs 9,243,422; pwm 663,925; rz 2,438,554
Highest feasible rate per code (bit/s): clocked 1,382,504; fm0 379,018; fm1 120,655; manch_ieee 571,407; manch_thomas 1,193,464; nrz 1,560,049; nrzi 1,657,229; nrzinv 302,752; nrzs 613,089; pwm 1,040,855; rz 1,077,447

## Failures and harness faults

None.
