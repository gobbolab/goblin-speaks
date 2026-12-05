---
layout: default
title: Bill of Materials
description: Printed and bought parts for the two-motor card dispenser.
---

# Bill of Materials

!!! warning "Status: not yet run on hardware"
    The mechanism was designed and checked in CAD (collision sweeps and geometry checks).
    The fit-test coupon has been printed and a dispenser assembled, but it has **not yet been
    run on the machine**. The software has not been run on a Raspberry Pi, only with simulated pins.

Revision 9 of the two-motor, one-card dealer. It is designed to hold two decks (104 cards, or 108 with jokers), driven by a Raspberry Pi running goblin-speaks.

## Printed parts

24 pieces from 22 designs. The numbers P15 and P19 are unused. Print P1 first. Each file is the name shown plus `.stl`.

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
| P10 | Gate                      | `gate`                | 1   | PETG               | 40%                 | 17.6 × 66.6 × 9.1  |
| P11 | Gate lip                  | `gate_lip`            | 1   | TPU 95A            | 100% (2.3 mm strip) | 4.1 × 64 × 2.3     |
| P12 | Gate bridge               | `gate_bridge`         | 1   | PETG               | 40%                 | 15.5 × 66.7 × 18.5 |
| P13 | Follower                  | `follower`            | 1   | PETG                | 20%                 | 19.8 × 63.2 × 16   |
| P14 | Pick hub                  | `pick_hub`            | 1   | PETG               | 40%                 | 22.1 × 22.1 × 32   |
| P16 | Pick spacer               | `pick_spacer_x2`      | 2   | PETG               | 40%                 | 10.2 × 10.2 × 16   |
| P17 | Exit hub, motor side      | `exit_hub_motor_side` | 1   | PETG               | 40%                 | 17.6 × 17.6 × 20.6 |
| P18 | Exit hub, plain side      | `exit_hub_plain_side` | 1   | PETG               | 40%                 | 17.6 × 17.6 × 20.6 |
| P20 | Idler middle spacer       | `idler_spacer_mid`    | 1   | PETG               | 40%                 | 8 × 8 × 28.8       |
| P21 | Idler end spacer          | `idler_spacer_end_x2` | 2   | PETG               | 40%                 | 8 × 8 × 12.3       |
| P22 | 40T gear                  | `motor_gear_40T`      | 1   | PETG               | 40%                 | 42 × 42 × 18.5     |
| P23 | 20T pinion                | `pinion_20T`          | 1   | PETG               | 40%                 | 21.9 × 21.9 × 14.5 |
| P24 | Pick coupler              | `pick_coupler`        | 1   | PETG               | 40%                 | 20 × 20 × 19       |

See [Printing](printing.md) for materials, settings and orientation. The `card_fit_gauge.stl` file is an optional extra for checking your own cards and is not counted above.

## Bought parts

Gather these before [step 2](assembly.md#step-2-set-the-heat-set-inserts). Links are examples of listings that matched the specification when they were chosen, not endorsements; price and stock were not checked, and any part meeting the specification will do. The Raspberry Pi and its power belong to the goblin-speaks machine and are not listed. Numbers missing from the H sequence are unused.

| ID  | Part                   | Qty | Specification and use                                                                      | Source                                                                                   |
|-----|------------------------|-----|--------------------------------------------------------------------------------------------|------------------------------------------------------------------------------------------|
| H1  | 28BYJ-48 motor         | 2   | 5 V; one picks, one drives the exit rollers                                                | Any supplier; often sold with a ULN2003 board |
| H2  | M3 heat-set insert     | 31  | 3 mm long, 5 mm outside diameter; 26 in the dealer, up to 5 in the coupon                  | [Example](https://www.amazon.com/dp/B0DQL4YV93) |
| H3  | M3×8 screw             | 14  | Socket head; frame                                                                         | Any supplier |
| H4  | M3×10 screw            | 9   | Socket head; 5 for the drive plate, 4 for the motors                                       | Any supplier |
| H5  | M3×20 gate screw       | 1   | Socket head; sets the card gap                                                             | Any supplier |
| H6  | M3×6 grub screw        | 2   | Pick coupler and pinion                                                                    | [Kodrily kit, Set B](https://www.amazon.com/dp/B0DKFKB62X)                               |
| H7  | M3×4 grub screw        | 2   | Exit hubs                                                                                  | Same kit as H6                                                                           |
| H8  | 688ZZ bearing          | 4   | 8 × 16 × 5 mm                                                                              | [uxcell, pack of 20](https://www.amazon.com/dp/B07FW2YKL8)                               |
| H9  | HF0812 one-way bearing | 2   | 8 × 12 × 12 mm; inside the pick hub                                                        | [Yodaoke, 5 pieces](https://www.amazon.com/dp/B07GZMPXNM)                                |
| H10 | 625ZZ bearing          | 2   | 5 × 16 × 5 mm; idler wheels                                                                | [625-ZZ listing](https://www.amazon.com/dp/B0GCZBYBSD) (check the pack quantity)         |
| H11 | 8 mm rod, pick shaft   | 1   | Cut to 87 mm; hardened, because both one-way bearings run on it                            | [uxcell, 2 × 320 mm](https://www.amazon.com/dp/B0D1P4VB5W)                               |
| H12 | 8 mm rod, exit shaft   | 1   | Cut to 92 mm; smooth                                                                       | Same purchase as H11                                                                     |
| H13 | 5 mm rod, idler axle   | 1   | Cut to 72 mm                                                                               | [304 stainless, 250 mm](https://www.amazon.com/dp/B0D5D3Q3Q6)                            |
| H14 | Idler spring           | 2   | About 4 mm outside diameter, about 16 mm long. The slot channel has about 0.6 mm of room around a 4 mm spring; 4.5 mm would leave only 0.1 mm                                            | Example: Dianrui spring kit, 0.3 × 4 × 15 |
| H15 | Gate spring            | 1   | Fits over M3, up to 6.8 mm outside diameter, about 12 mm long                              | Example: Dianrui spring kit, 0.5 × 6 × 15, trimmed |
| H16 | IR LED                 | 1   | 3 mm infrared                                                                              | Included in the H17 kit. Optional: [separate LEDs](https://www.amazon.com/dp/B01BVEKXNC) |
| H17 | IR phototransistor     | 1   | 3 mm NPN                                                                                   | [MERICDA, 10 pairs](https://www.amazon.com/dp/B0F6YLJ52M)                                |
| H18 | Resistor               | 1   | 220 Ω, ¼ W or higher, for the IR LED                                                       | Any supplier |
| H21 | ULN2003 driver board   | 2   | One per motor                                                                              | Any supplier; often sold with the motor |
| H26 | Dupont jumper wire     | 16  | 12 for the two driver boards, 4 for the IR pair                                            | Any supplier |
| H27 | Pick O-ring            | 4   | 18 mm inside diameter × 2 mm cord (kit size R17); stretches about 12% on the pick hub      | [Example O-ring kit](https://www.amazon.com/dp/B0CBTYXVCV) |
| H28 | Exit O-ring            | 4   | 14 mm inside diameter × 2.5 mm cord (kit size R14); two on each exit hub, about 9% stretch | Same kit as H27                                                                          |

## Also needed

These are not numbered in the tables above:

- A separate 5 V supply for the two motors (recommended, see [Wiring](wiring.md#power))
- Two screws to mount the dealer, to suit your cabinet (mounting holes are 3.2 mm)
- Tape for the gate lip
- About 30 g of ballast for the follower, up to about 60 g (estimates)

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

Every mechanical part is labelled, along with the two IR parts. Select the picture to open it full size.

[![Full exploded view of the card dealer with parts labelled by ID](img/full.jpg)](img/full.jpg)

## Revision history

These pages describe revision 9. Only people who printed an earlier revision need this.

| Printed from | Reprint |
|---|---|
| Revision 8 | P2 and P3, which now have a strap over each idler spring slot |
| Revision 7 | Also P14, P17 and P18, and fit O-rings H27 and H28. The TPU tires, formerly P15 and P19, are no longer used |
| Revision 6 | Also P4 and P12 |
| Revision 5 | Also P6 and P10 |
