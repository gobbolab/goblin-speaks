---
layout: default
title: Troubleshooting
description: Common problems with the two-motor card dispenser and what to check.
---

# Troubleshooting

!!! info "Status: revision 10 built and running"
    Revision 10 has been printed and assembled, and the builder reports that it deals multiple
    cards "pretty consistently" with the latest follower weight. That is one build's report, not a
    measured success rate. The motor timing and card-length figures are still calculated, not
    measured. The pictures and animations show revision 10. See [Revision 10](revision-10.md).

These are expected causes from the design, to be updated with what turns up on real hardware.

| Symptom or result | Check |
|---|---|
| Beam never changes in the beam test | Is the emitter lit (look through a phone camera)? Receiver wiring. `beam_pin` number |
| `jam, beam already blocked` | A card left in the gap. Receiver wiring. Room light on the receiver, or an unlit emitter |
| `no card` | Hopper empty. Gate too low. Pick roller O-rings. Pick direction |
| `jam` | A card stuck in the exit path. Exit direction. Exit hub grub screws loose |
| `long read` | The card took more exit travel than its length: usually grip slipping while it works its way out (see the pick and exit roller grip), or a second card following it. Also gate too high on either side. The bottom card pulling the top card with it can also jam the exit wheels: see [Revision 10](revision-10.md#working-notes) |
| `short read` | `length_offset_mm` too high, or the beam flickers (raise `beam_clear_grace_mm`; use the debug timeline to see it) |
| Motor stalls or skips | Motor supply. `step_rate` too high. Direction. Grub screws loose. Too much follower ballast with a full hopper. Exit springs too weak (a card edge can wedge into the exit nip) |
| Pick hub locks both ways | The two one-way bearings are opposed. See [assembly step 3](assembly.md#step-3-prepare-the-rollers-and-gate) |
| Motor buzzes or twitches without turning | Run the one-coil-at-a-time test; check IN1 to IN4 are wired in order |

With the beam pin's pull-up, a disconnected receiver reads the same as a blocked beam. So does one that sees no light.
