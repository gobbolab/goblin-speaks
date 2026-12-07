---
layout: default
title: Card Dispensers
description: Choosing between the single-motor and two-motor card dispensers.
---

# Card Dispensers

Both dispensers are for poker-sized cards and work with the same `dispense` sequence step.

| | [Single-motor](../components/goblin-speaks-card-dispenser.md) | [Two-motor](two-motor-card-dispenser/index.md) |
|---|---|---|
| Config `class` | `single_stepper` | `two_motor_card` |
| Motors | 1 × 28BYJ-48 | 2 × 28BYJ-48 |
| Card sensor | None | IR beam |
| Capacity | Roughly one deck | Two decks (design figure) |
| Printed parts | 3 | 24 pieces |
| Reports problems | No | Double feed, short read, no card, jam |
| Build effort | Small | Larger: bearings, cut rods, springs, heat-set inserts |
| Status | Supported | Built; figures calculated, not measured |

!!! warning "Two-motor dispenser status"
    Revision 10 has been printed, assembled and run, and deals multiple cards "pretty
    consistently" in the builder's report. Motion timing and card-length figures are still
    calculated rather than measured. Choose the single-motor dispenser if you need the
    longest-proven option.
