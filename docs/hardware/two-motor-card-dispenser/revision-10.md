---
layout: default
title: Revision 10
description: What changed in revision 10 of the two-motor card dispenser, and how it behaves in use.
---

# Revision 10

!!! info "Status: revision 10 built and running"
    Revision 10 has been printed and assembled, and the builder reports that it deals multiple
    cards "pretty consistently" with the latest follower weight. That is one build's report, not a
    measured success rate. The step pictures and the exploded view elsewhere in this guide still show revision 9
    where the gate and follower differ. The animations show revision 10.

## What changed from revision 9

| Part | Change |
|---|---|
| P10 Gate | Two adjusters instead of one central screw: an insert above each guide tab, at 24 mm either side of centre. The TPU lip seat is opened up (see [Gate lip](#gate-lip)) |
| P12 Gate bridge | Stop fingers moved inboard, to 11 mm either side of centre |
| P13 Follower | New design: a 30 × 63.2 mm open-top box, 14.4 mm tall, that sits over the pick roller instead of ahead of it. About 18 cm³ for steel nuts, about 58 to 73 g packed |
| P25 Follower lid | New. A snap-in lid with a hollow skirt and 45-degree ridges that click into grooves in the cavity end walls |
| P26 Follower arms | New. Pop-in forward-stop arms that stop on the gate's rear face and set where the weight parks |
| H27 Pick O-ring | Fitted ring is now kit size R16, 17 × 2.5 mm (see [O-rings](#o-rings)) |

### Hardware counts

| Item | Revision 9 | Revision 10 |
|---|---|---|
| H2 M3 heat-set insert | 31 | 32 (27 in the dealer, up to 5 in the coupon) |
| H5 M3×20 gate screw | 1 | 2 |
| H15 Gate spring | 1 | 2 |

All printed parts are PETG except the gate lip (P11), which is TPU 95A. See the [Bill of Materials](bom.md) for the full list.

## Gate lip

The lip seat is wider: X 92.1 to 96.6 mm, down to Z 3.6 mm. Seat the TPU lip dry, or with **one small drop of glue at the centre only**. Never glue along the length of the lip.

## Setting the gate

Both screws move the gate: turn them together, a little at a time and by the same amount, until one card slides under the gate with light drag. See [Set the gate](assembly.md#set-the-gate).

## Tuning the follower

1. Pack steel nuts into the follower, press the lid in until it clicks, and slide the arms into the sockets in the front posts from the front face.
2. Set the follower on the cards and push it forward until the arms touch the rear face of the gate.
3. Arms are friction-fit and removable: pull straight forward. They crush a little against the socket, with no latch.

The arms set where the weight parks. A shorter reach parks it further forward, closer to the gate, by 1 mm for each mm shorter. All sets use the same sockets and are interchangeable.

| Arm set | Reach | Role |
|---|---|---|
| `follower_arm_12.5mm_x2` | 12.5 mm | **Recommended**: the set the working build uses |
| `follower_arm_x2` | 21 mm | CAD default |
| `follower_arm_15.75mm_x2` | 3/4 of default | Tuning |
| `follower_arm_10.5mm_x2` | 1/2 of default | Tuning |

## O-rings

The pick hub groove is 20.23 mm across.

| Ring | Where | Notes |
|---|---|---|
| R16, 17 × 2.5 mm (22 mm outside) | Pick roller, four | About 19% stretch. Stands about 0.4 mm taller than the earlier R17 (18 × 2) |
| 18 × 2.5 mm | Alternative for reordering | About 12% stretch, 0.47 mm taller than R17 |
| R14, 14 × 2.5 mm | Exit hubs, two each | Unchanged |

The kit rings are from a 1020-piece metric O-ring kit and are probably black nitrile, about 70A. That is not confirmed.

## Wiring and direction, as built

- GPIO pins (BCM numbers, checked against the Adafruit Servo Bonnet labels): `pick_pins: [17, 18, 27, 22]`, `exit_pins: [5, 6, 12, 13]`, `beam_pin: 16`. GPIO 26 is not labelled on the bonnet, which is why it was dropped from earlier pin lists.
- The beam LED is on the 5 V rail through a 220 Ω resistor, not on a GPIO. The phototransistor collector goes to GPIO 16, which uses the internal pull-up, and its emitter goes to a Pi GND pin.
- The pick roller is on one-way (HF0812) bearings. Pushing the roller toward the exit by hand should spin freely, and the other way should lock. That is correct: it locks when the rod drives forward and freewheels when the exit rollers pull a card through. "Forward" means toward the exit. `pick_direction: -1` and `exit_direction: 1` only set the coil order.

## Working notes

- The pick roller feeds a single card consistently when the weight sits over the pick roller, with the arms centring it, even at the default pick distance (`pick_after_mm: 12`).
- **Multi-card issue.** The bottom card can pull the top card with it and jam the exit wheels. Things that were tried or helped: a tighter gate, the weight moved forward with shorter arms, and possibly less weight. The final combination of arm length, nut count and gate gap that settled it is not recorded in this guide.
- **Exit springs.** The working build has the later, stiffer exit springs rather than the original ones. Stiffer springs make it harder for a card edge to wedge into the exit nip. Their size is not recorded here.
- A short read at the very start of a feed can be beam flicker; see `beam_clear_grace_mm` in [calibration](calibration.md).

## Known issues

- The arms' crush ribs sit on the faces that rest on the bed when the arm is printed flat on its side, so the ribbing prints against the bed. The planned fix moves the ribs to the plug's top and bottom edges. It has not been done yet.
- The lid snap (about 0.2 mm of net ridge engagement) and the arm fit are untested numbers. If the lid or arms are too tight or too loose, the fit needs adjusting in the CAD.

## Future ideas

These are ideas only. They are not built and are not parts:

- A spring or leaf hold-down shoe in front of the gate lip, to flatten bent cards.
- A sloped gate face.
