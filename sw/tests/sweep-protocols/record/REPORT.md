# Coverage sweep: report (record)

Variants: 10000. PASS 5233, FAIL 0, INFEASIBLE 4767, HARNESS 0

## Per dimension (feasible variants: pass / run; infeasible)

- **topology**: sync2: 1294/1294 (+1255 inf.); sync3: 1279/1279 (+1243 inf.); async1: 2660/2660 (+2269 inf.)
- **code**: rz: 246/246 (+260 inf.); fm0: 230/230 (+258 inf.); fm1: 250/250 (+243 inf.); nrz: 307/307 (+161 inf.); pwm: 212/212 (+300 inf.); nrzi: 283/283 (+182 inf.); nrzs: 313/313 (+188 inf.); nrzinv: 312/312 (+174 inf.); clocked: 2573/2573 (+2498 inf.); manch_ieee: 237/237 (+262 inf.); manch_thomas: 270/270 (+241 inf.)
- **framing**: word: 297/297 (+170 inf.); frame: 4936/4936 (+4597 inf.)
- **rate_band**: >=3M: 0/0 (+2551 inf.); 1M-3M: 469/469 (+1512 inf.); <100k: 1302/1302; 300k-1M: 1569/1569 (+619 inf.); 100k-300k: 1893/1893 (+85 inf.)
- **W**: 5: 421/421 (+393 inf.); 6: 425/425 (+404 inf.); 7: 399/399 (+400 inf.); 8: 459/459 (+411 inf.); 9: 437/437 (+385 inf.); 10: 446/446 (+402 inf.); 11: 445/445 (+409 inf.); 12: 484/484 (+367 inf.); 13: 446/446 (+393 inf.); 14: 408/408 (+393 inf.); 15: 421/421 (+394 inf.); 16: 442/442 (+416 inf.)
- **N**: 1: 1371/1371 (+1182 inf.); 2: 1244/1244 (+1197 inf.); 3: 1295/1295 (+1172 inf.); 4: 1323/1323 (+1216 inf.)
- **order**: lsb: 2621/2621 (+2379 inf.); msb: 2612/2612 (+2388 inf.)
- **parity**: -: 4936/4936 (+4597 inf.); odd: 100/100 (+58 inf.); even: 94/94 (+54 inf.); none: 103/103 (+58 inf.)
- **stop**: -: 4936/4936 (+4597 inf.); 1: 169/169 (+82 inf.); 2: 128/128 (+88 inf.)
- **preamble**: -: 297/297 (+170 inf.); 0: 638/638 (+619 inf.); 1-7: 1596/1596 (+1431 inf.); 8-16: 2702/2702 (+2547 inf.)
- **sync**: -: 297/297 (+170 inf.); 0: 1414/1414 (+1348 inf.); 4: 697/697 (+651 inf.); 5: 694/694 (+633 inf.); 6: 691/691 (+642 inf.); 7: 767/767 (+669 inf.); 8: 673/673 (+654 inf.)
- **crc**: -: 297/297 (+170 inf.); none: 1968/1968 (+1845 inf.); w3/ones: 118/118 (+112 inf.); w4/ones: 105/105 (+87 inf.); w5/ones: 95/95 (+99 inf.); w6/ones: 116/116 (+88 inf.); w7/ones: 98/98 (+110 inf.); w8/ones: 107/107 (+113 inf.); w9/ones: 104/104 (+92 inf.); w10/ones: 112/112 (+82 inf.); w11/ones: 98/98 (+102 inf.); w12/ones: 124/124 (+119 inf.); w13/ones: 94/94 (+88 inf.); w14/ones: 124/124 (+101 inf.); w15/ones: 100/100 (+96 inf.); w16/ones: 104/104 (+111 inf.); w3/zeros: 92/92 (+113 inf.); w4/zeros: 96/96 (+95 inf.); w5/zeros: 111/111 (+100 inf.); w6/zeros: 96/96 (+104 inf.); w7/zeros: 121/121 (+112 inf.); w8/zeros: 98/98 (+85 inf.); w9/zeros: 102/102 (+93 inf.); w10/zeros: 99/99 (+92 inf.); w11/zeros: 117/117 (+88 inf.); w12/zeros: 101/101 (+107 inf.); w13/zeros: 117/117 (+83 inf.); w14/zeros: 105/105 (+97 inf.); w15/zeros: 98/98 (+82 inf.); w16/zeros: 116/116 (+101 inf.)
- **stuff**: -: 297/297 (+170 inf.); none: 3764/3764 (+3536 inf.); R3/s0: 92/92 (+77 inf.); R3/s1: 109/109 (+93 inf.); R4/s0: 109/109 (+85 inf.); R4/s1: 92/92 (+86 inf.); R5/s0: 100/100 (+78 inf.); R5/s1: 97/97 (+95 inf.); R6/s0: 91/91 (+90 inf.); R6/s1: 99/99 (+96 inf.); R7/s0: 115/115 (+73 inf.); R7/s1: 95/95 (+97 inf.); R8/s0: 99/99 (+93 inf.); R8/s1: 74/74 (+98 inf.)
- **idle**: 0: 2781/2781 (+2647 inf.); 1: 2452/2452 (+2120 inf.)
- **cpol**: -: 2660/2660 (+2269 inf.); 0: 1272/1272 (+1227 inf.); 1: 1301/1301 (+1271 inf.)
- **cpha**: -: 2660/2660 (+2269 inf.); 0: 1278/1278 (+1226 inf.); 1: 1295/1295 (+1272 inf.)

## Pairwise coverage (feasible variants)

Value pairs drawn in this run (any outcome): 4348; exercised on a feasible variant: 4212 (96.9 %). Pairs drawn only on infeasible variants are listed under the infeasible region.

## Instruction encodings used (feasible variants)

`clr flag` 5233; `jmp (always)` 5233; `jmp x--` 3808; `ljmp !osre` 5233; `ljmp !x` 1172; `ljmp (always)` 606; `ljmp y--` 1172; `mov crc, null` 1469; `mov crc, x` 1499; `mov osr, ::crc` 1470; `mov osr, crc` 1498; `mov pins, x` 5233; `mov pins, y` 1076; `mov pins, ~x` 819; `mov x, pins` 5233; `mov x, x + x` 1395; `mov x, y` 94; `mov x, ~null` 1499; `mov x, ~y` 100; `mov y, y + x` 194; `mov y, ~y` 1076; `nop` 3596; `out x` 5233; `pull block` 5233; `set flag` 5233; `set pins` 3939; `set x` 5190; `set y` 2660; `skip !flag` 5233; `skip !xodd` 513; `skip xodd` 563; `wait 1 flag` 5233; `wake` 5233

## Infeasible region

- too fast: 3529
- no (ticks, divider) pair within 1 % of the rate: 1238

Lowest infeasible rate per code (bit/s): clocked 116,926; fm0 117,696; fm1 235,383; manch_ieee 117,733; manch_thomas 117,484; nrz 749,138; nrzi 686,298; nrzinv 685,448; nrzs 515,485; pwm 105,602; rz 117,199
Highest feasible rate per code (bit/s): clocked 1,680,486; fm0 1,677,462; fm1 1,465,442; manch_ieee 1,682,659; manch_thomas 1,681,285; nrz 1,725,586; nrzi 1,720,531; nrzinv 1,656,034; nrzs 1,729,727; pwm 1,671,160; rz 1,681,666

## Failures and harness faults

None.
