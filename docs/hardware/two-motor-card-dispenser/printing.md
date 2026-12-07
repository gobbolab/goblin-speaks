---
layout: default
title: Printing
description: Materials, slicer settings and fit checks for the two-motor card dispenser.
---

# Printing

!!! info "Status: revision 10 built and running"
    Revision 10 has been printed and assembled, and the builder reports that it deals multiple
    cards "pretty consistently" with the latest follower weight. That is one build's report, not a
    measured success rate. The motor timing and card-length figures are still calculated, not
    measured. The step pictures and the exploded view still show revision 9 where the gate and follower differ; the animations show revision 10. See [Revision 10](revision-10.md).

## Print the coupon first

Print the fit-test coupon (**P1**, `fit_test_coupon.stl`) and confirm each fit, as in [assembly step 1](assembly.md#step-1-test-the-fits), before printing anything else.

## Material

PETG for every part except the gate lip (**P11**), which is TPU 95A. That includes the follower (P13), its lid (P25) and the arms (P26).

## Slicer settings

| Setting | Value |
|---|---|
| Layer height | 0.20 mm |
| Walls | 4 |
| Infill pattern | Gyroid |

| Infill | Parts |
|---|---|
| 20% | Frames (P2, P3), front plate (P4), drive plate (P5), back wall (P6), card floor (P9), follower (P13), follower lid (P25), fit-test coupon (P1) |
| 40% | Hubs (P14, P17, P18), gears (P22, P23), pick coupler (P24), follower arms (P26), spacers (P16, P20, P21), gate (P10), gate bridge (P12), receiver bar (P8), rear base bar (P7) |
| Solid | Gate lip (P11), a 2.3 mm strip |

## Orientation

- The files are already turned to print without supports. Confirm this in your slicer.
- The gate bridge (P12) prints upside down, with its two thin fingers standing up.
- Add a brim to the long idler spacer (P20).

## G-code

G-code sliced for an **Original Prusa MK4S** is available from the project owner. It is for that printer only.

## Fit values

The files use these values. If you print from an earlier set, check them:

| Fit | Value | Why |
|---|---|---|
| HF0812 one-way bearing pocket (pick hub and coupon) | 12.05 mm | An 11.9 mm pocket needed sanding and hammer taps on the first printer used |
| Idler spring outside diameter (bought part H14) | 4 mm | A 4.5 mm spring leaves only 0.1 mm of room in the slot channel |

## Known issue: follower arm ribs

The arms (P26) have small crush ribs on the faces that rest on the bed when the arm is printed flat on its side, so the ribs print against the bed. A planned fix moves the ribs to the top and bottom edges of the plug. It is not done yet. If the plug is a poor fit, check the ribs first and trim them lightly.
