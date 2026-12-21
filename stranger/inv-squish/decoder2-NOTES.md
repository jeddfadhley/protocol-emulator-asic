# SQUISH (`squish`)

- **82 samples.** Receiver step 1 says “82 or fewer” and also calls 82..249
  an error. I reject 82. The largest permitted spacing in step 2 is 81
  (5 × 16 + 1), and the Errors section explicitly includes 82. Spacings
  of 82..249 stay in the current message because only 250 or more starts
  a new one.
- **Invalid captures.** The spec defines capture validity but leaves the
  message list on failure unspecified. I return every complete, valid
  message in order and omit each faulty or cut-off message. The idle rule
  gives an unambiguous point to resume. Any problem still invalidates the
  entire capture.
- **Checks after a fault.** The spec gives no repair or diagnostic recovery
  rule. I keep using the rounded length from step 2 for subsequent checks,
  even when the spacing also fails timing. Only one-unit steps from a
  non-wall predecessor contribute bits. A bad reference, snap or step
  contributes none. This preserves the observed symbol boundaries and
  lets later faults be reported without guessing missing flips.
- **Problem format.** The kit does not specify a format for individual
  problems. I report each failed rule per message, with the first affected
  sample (zero-based) and an occurrence count for repetitions. This keeps
  diagnostics bounded even when every sample flips. I check the bit count
  for both range and byte alignment, including a count of zero for a lone
  flip.
- **Capture edges and input.** I treat empty and short constant captures as
  all-still because there is no last flip to check. The first possible flip
  is at index 1. I read bit 0 of each integer as DATA per the kit's wire
  mapping. Higher bits have no assigned wire in this spec.
