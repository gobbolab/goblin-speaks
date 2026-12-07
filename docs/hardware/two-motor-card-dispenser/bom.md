---
layout: default
title: Bill of Materials
description: Printed and bought parts for the two-motor card dispenser.
---

# Bill of Materials

!!! info "Status: revision 10 built and running"
    Revision 10 has been printed and assembled, and the builder reports that it deals multiple
    cards "pretty consistently" with the latest follower weight. That is one build's report, not a
    measured success rate. The motor timing and card-length figures are still calculated, not
    measured. The step pictures and the exploded view still show revision 9 where the gate and follower differ; the animations show revision 10. See [Revision 10](revision-10.md).

Revision 10 of the two-motor, one-card dealer. It is designed to hold two decks (104 cards, or 108 with jokers), driven by a Raspberry Pi running goblin-speaks.

## Printed parts

28 pieces from 24 designs, plus alternative arm sets. The numbers P15 and P19 are unused. Print P1 first. Each file is the name shown plus `.stl`.

!!! info "Model files"
    **[Printables](#)** *(link coming soon)*. G-code sliced for an Original Prusa MK4S is available from the project owner.

| ID  | Part                      | File                  | Qty | Material           | Infill              | Print size (mm)    |
|-----|---------------------------|-----------------------|-----|--------------------|---------------------|--------------------|
| P1  | Fit-test coupon           | `fit_test_coupon`     | 1   | PETG               | 20%                 | 80 × 48 × 8        |
| P2  | Frame, motor side         | `frame_motor_side`    | 1   | PETG               | 20%                 | 128.5 × 85 × 8     |
| P3  | Frame, plain side         | `frame_plain_side`    | 1   | PETG               | 20%                 | 128.5 × 85 × 8     |
| P4  | Front plate               | `front_plate`         | 1   | PETG, face down    | 20%                 | 99.6 × 78.5 × 13.5 |
| P5  | Drive plate               | `drive_plate`         | 1   | PETG               | 20%                 | 98.5 × 63.5 × 22   |
| P6  | Back wall                 | `back_wall`           | 1   | PETG                | 20%                 | 47 × 66.7 × 8      |
| P7  | Rear base bar             | `rear_base_bar`       | 1   | PETG                | 40%                 | 10 × 66.7 × 10     |
| P8  | Receiver bar              | `receiver_bar`        | 1   | PETG                | 40%                 | 8.5 × 66.7 × 9     |
| P9  | Card floor                | `card_floor`          | 1   | PETG                | 20%                 | 120.3 × 66.6 × 3.5 |
| P10 | Gate (rev 10: two adjusters)  | `gate`            | 1   | PETG               | 40%                 | 17.6 × 66.6 × 9.1  |
| P11 | Gate lip                  | `gate_lip`            | 1   | TPU 95A            | 100% (2.3 mm strip) | 4.1 × 64 × 2.3     |
| P12 | Gate bridge (rev 10: stop fingers moved inboard) | `gate_bridge` | 1 | PETG | 40% | 15.5 × 66.7 × 18.5 |
| P13 | Follower (rev 10: open-top weight box) | `follower` | 1 | PETG | 20% | 30 × 63.2 × 14.4 |
| P14 | Pick hub                  | `pick_hub`            | 1   | PETG               | 40%                 | 22.1 × 22.1 × 32   |
| P16 | Pick spacer               | `pick_spacer_x2`      | 2   | PETG               | 40%                 | 10.2 × 10.2 × 16   |
| P17 | Exit hub, motor side      | `exit_hub_motor_side` | 1   | PETG               | 40%                 | 17.6 × 17.6 × 20.6 |
| P18 | Exit hub, plain side      | `exit_hub_plain_side` | 1   | PETG               | 40%                 | 17.6 × 17.6 × 20.6 |
| P20 | Idler middle spacer       | `idler_spacer_mid`    | 1   | PETG               | 40%                 | 8 × 8 × 28.8       |
| P21 | Idler end spacer          | `idler_spacer_end_x2` | 2   | PETG               | 40%                 | 8 × 8 × 12.3       |
| P22 | 40T gear                  | `motor_gear_40T`      | 1   | PETG               | 40%                 | 42 × 42 × 18.5     |
| P23 | 20T pinion                | `pinion_20T`          | 1   | PETG               | 40%                 | 21.9 × 21.9 × 14.5 |
| P24 | Pick coupler              | `pick_coupler`        | 1   | PETG               | 40%                 | 20 × 20 × 19       |
| P25 | Follower lid              | `follower_lid`        | 1   | PETG               | 20%                 | not recorded       |
| P26 | Follower arms, 12.5 mm reach (recommended) | `follower_arm_12.5mm_x2` | 1 set of 2 | PETG | 40% | not recorded |

P26 is one print holding both arms. Three other arm sets use the same sockets and are optional **tuning** parts. A shorter reach parks the weight further forward, 1 mm per mm of reach:

| Arm set | File | Reach | Use |
|---|---|---|---|
| 12.5 mm | `follower_arm_12.5mm_x2` | 12.5 mm | Recommended: the set the working build uses |
| 21 mm | `follower_arm_x2` | 21 mm | The CAD default; weight parks furthest back |
| 15.75 mm | `follower_arm_15.75mm_x2` | 3/4 of default | Tuning |
| 10.5 mm | `follower_arm_10.5mm_x2` | 1/2 of default | Tuning |

The file names above are the CAD part names without their number prefix. The part IDs P25 and P26, the print sizes and the infill for the lid and arms are not recorded yet.

See [Printing](printing.md) for materials, settings and orientation.

## Bought parts

Gather these before [step 2](assembly.md#step-2-set-the-heat-set-inserts). Links are examples of listings that matched the specification when they were chosen, not endorsements; price and stock were not checked, and any part meeting the specification will do. The Raspberry Pi and its power belong to the goblin-speaks machine and are not listed. Numbers missing from the H sequence are unused.

| ID  | Part                   | Qty | Specification and use                                                                      | Source                                                                                   |
|-----|------------------------|-----|--------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------|
| H1  | 28BYJ-48 motor         | 2   | 5 V; one picks, one drives the exit rollers                                                | Any supplier; often sold with a ULN2003 board |
| H2  | M3 heat-set insert     | 32  | 3 mm long, 5 mm outside diameter; 27 in the dealer, up to 5 in the coupon                  | [Example](https://www.amazon.com/dp/B0DQL4YV93) |
| H3  | M3×8 screw             | 14  | Socket head; frame                                                                         | Any supplier |
| H4  | M3×10 screw            | 9   | Socket head; 5 for the drive plate, 4 for the motors                                       | Any supplier |
| H5  | M3×20 gate screw       | 2   | Socket head; one over each guide tab, sets the card gap                                    | Any supplier |
| H6  | M3×6 grub screw        | 2   | Pick coupler and pinion                                                                    | [Kodrily kit, Set B](https://www.amazon.com/dp/B0DKFKB62X)                               |
| H7  | M3×4 grub screw        | 2   | Exit hubs                                                                                  | Same kit as H6                                                                           |
| H8  | 688ZZ bearing          | 4   | 8 × 16 × 5 mm                                                                              | [uxcell, pack of 20](https://www.amazon.com/dp/B07FW2YKL8)                               |
| H9  | HF0812 one-way bearing | 2   | 8 × 12 × 12 mm; inside the pick hub                                                        | [Yodaoke, 5 pieces](https://www.amazon.com/dp/B07GZMPXNM)                                |
| H10 | 625ZZ bearing          | 2   | 5 × 16 × 5 mm; idler wheels                                                                | [625-ZZ listing](https://www.amazon.com/dp/B0GCZBYBSD) (check the pack quantity)         |
| H11 | 8 mm rod, pick shaft   | 1   | Cut to 87 mm; hardened, because both one-way bearings run on it                            | [uxcell, 2 × 320 mm](https://www.amazon.com/dp/B0D1P4VB5W)                               |
| H12 | 8 mm rod, exit shaft   | 1   | Cut to 92 mm; smooth                                                                       | Same purchase as H11                                                                     |
| H13 | 5 mm rod, idler axle   | 1   | Cut to 72 mm                                                                               | [304 stainless, 250 mm](https://www.amazon.com/dp/B0D5D3Q3Q6)                            |
| H14 | Idler spring           | 2   | Original: about 4 mm outside diameter, about 16 mm long. The working build uses later, stiffer springs (specification not recorded). The slot channel has about 0.6 mm of room around a 4 mm spring; 4.5 mm would leave only 0.1 mm. Stiffer springs make it harder for a card edge to wedge into the exit nip | Example: Dianrui spring kit, 0.3 × 4 × 15 |
| H15 | Gate spring            | 2   | One per gate screw. Fits over M3, up to 6.8 mm outside diameter, about 12 mm long                              | Example: Dianrui spring kit, 0.5 × 6 × 15, trimmed |
| H16 | IR LED                 | 1   | 3 mm infrared                                                                              | Included in the H17 kit. Optional: [separate LEDs](https://www.amazon.com/dp/B01BVEKXNC) |
| H17 | IR phototransistor     | 1   | 3 mm NPN                                                                                   | [MERICDA, 10 pairs](https://www.amazon.com/dp/B0F6YLJ52M)                                |
| H18 | Resistor               | 1   | 220 Ω, ¼ W or higher, for the IR LED                                                       | Any supplier |
| H21 | ULN2003 driver board   | 2   | One per motor                                                                              | Any supplier; often sold with the motor |
| H26 | Dupont jumper wire     | 16  | 12 for the two driver boards, 4 for the IR pair                                            | Any supplier |
| H27 | Pick O-ring            | 4   | 17 mm inside diameter × 2.5 mm cord (kit size R16, 22 mm outside); the pick hub groove is 20.23 mm, so about 19% stretch. Stands about 0.4 mm taller than the earlier R17 (18 × 2). If you reorder, 18 × 2.5 stretches 12% and stands 0.47 mm taller. Four on the pick roller | [Example O-ring kit](https://www.amazon.com/dp/B0CBTYXVCV) |
| H28 | Exit O-ring            | 4   | 14 mm inside diameter × 2.5 mm cord (kit size R14); two on each exit hub, about 9% stretch | Same kit as H27                                                                          |

The kit O-rings are probably black nitrile, about 70A (not confirmed).

## Also needed

These are not numbered in the tables above:

- A separate 5 V supply for the two motors (recommended, see [Wiring](wiring.md#power))
- Two screws to mount the dealer, to suit your cabinet (mounting holes are 3.2 mm)
- Optional: glue for the gate lip, one small drop at the centre only (see [step 3](assembly.md#step-3-prepare-the-rollers-and-gate))
- Steel nuts for the follower: its cavity holds about 18 cm³, which packs to about 58 to 73 g

## Tools

| Tool                           | Used for                        |
|--------------------------------|---------------------------------|
| Soldering iron with insert tip | Heat-set inserts and wiring     |
| 2.5 mm hex key                 | M3 socket head screws           |
| 1.5 mm hex key                 | M3 grub screws                  |
| Small saw and file             | Cutting and chamfering rod      |
| Calipers                       | Checking motors and rod lengths |
| Screwdriver to suit            | Mounting screws                 |

## Full exploded view

Every revision 9 part is labelled, along with the two IR parts. Select the picture to open it full size.

[![Full exploded view of the card dealer with parts labelled by ID (revision 9 picture)](img/full.jpg)](img/full.jpg)

*The picture is from revision 9. It still shows one gate screw and spring, the old follower, 26 inserts and 18 × 2 pick O-rings, and has no follower lid or arms. The tables above are current.*

## Revision history

These pages describe revision 10. Only people who printed an earlier revision need this.

| Printed from | Reprint |
|---|---|
| Revision 9 | P10 gate and P12 gate bridge (two adjusters), and the new follower P13, lid P25 and arms P26. The O-ring size also changed, with no reprint. See [Revision 10](revision-10.md) |
| Revision 8 | Also P2 and P3, which now have a strap over each idler spring slot |
| Revision 7 | Also P14, P17 and P18, and fit O-rings H27 and H28. The TPU tires, formerly P15 and P19, are no longer used |
| Revision 6 | Also P4 and P12 |
| Revision 5 | Also P6 and P10 |
