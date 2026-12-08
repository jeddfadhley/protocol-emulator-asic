# Firmware experiments

## Neural signal recogniser

The recogniser records transitions on an input pin. Its firmware extracts features, runs an integer neural network using the shared multiplier, then votes across five windows. It can identify a signal family or abstain. The programs use 477, 494 and 464 of the three engines’ 512 instruction words. The weights and working data fill the 1,024-word packet RAM. [Firmware](../sw/pemu/nn/onchip.py) · [Implementation and tests](verification.md#v5-stage-3-shared-mac-and-the-on-chip-recogniser-branch-v5-c)

<dl class="scoreline">
<div><dt>Selection wires</dt><dd>293</dd></div>
<div><dt>Received an answer</dt><dd>51.2%</dd></div>
<div><dt>Correct among answers</dt><dd>98.7%</dd></div>
</dl>

These are the results for the shipped weights and five-window vote (L1) on SEL7, the set used to select the rule. The sealed evaluation is pending in the recorded results. With the shipped weights the synthetic UART example abstains. The successful demonstration used the earlier r5_irall weights. After the firmware identified the NRZ family, the host loaded the UART receiver and recovered 24 bytes. [Selection results, rule L1](../sw/pemu/nn/ROUND7.md#part-b-listening-rules-r6_ft) · [UART demonstration](verification.md#L1247-L1258)

## The band

The host arranges the pitched parts of *Smooth Grooves* for eight output pins. Engine 0 plays the four chord voices and engine 1 plays melody, bass and counter-melody. Engine 2 synthesises kick, snare and hi-hat on two more pins. This recording was rendered from the reference model’s pin levels. [Arrangement and measurements](band.md) · [Renderer](../sw/board/midi2pemu.py)

<!-- band -->

## Timing instruments

The timing X-ray sends UART frames with a glitch at a chosen time and measures where a receiver reads a different bit. In the explorer, a simulated receiver reads each damaged frame. The map shows which glitch positions and widths cause errors. [Model and measurement](instruments.md#1-the-timing-x-ray) · [Explorer implementation](xray-explorer/xray.js)

<!-- instrument -->

The bit-error tester transmits a pseudorandom bit sequence and checks the received sequence for errors. The host-side signal detector records pulse lengths and tries candidate decoders. These are separate instruments from the neural firmware. [Bit-error tester](../sw/pemu/more/bert.py) · [Host detector](../sw/pemu/autodetect.py)
