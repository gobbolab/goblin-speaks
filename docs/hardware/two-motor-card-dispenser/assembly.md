---
layout: default
title: Assembly Steps
description: Step-by-step assembly of the two-motor card dispenser, with pictures.
---

# Assembly Steps

!!! info "Status: revision 10 built and running"
    Revision 10 has been printed and assembled, and the builder reports that it deals multiple
    cards "pretty consistently" with the latest follower weight. That is one build's report, not a
    measured success rate. The motor timing and card-length figures are still calculated, not
    measured. The step pictures and the exploded view still show revision 9 where the gate and follower differ; the animations show revision 10. See [Revision 10](revision-10.md).

Follow the steps in order, because later parts cover earlier screws. Gather the parts in the [Bill of Materials](bom.md) first.

The front is the open face where cards come out; the motor side is on your left when you face it. **Red dashed lines in the pictures show where a part goes.** Inserts, springs, grub screws, LEDs and mounting screws are drawn as simple shapes. Assembly paths were checked in CAD for collisions at sampled positions, except for springs and O-ring stretching.

The [assembly animation](../../assets/card-dispenser/index.html#assembly) shows the whole build. It cannot be opened at a particular step.

1. [Test the fits](#step-1-test-the-fits)
2. [Set the heat-set inserts](#step-2-set-the-heat-set-inserts)
3. [Prepare the rollers and gate](#step-3-prepare-the-rollers-and-gate)
4. [Mount the motors](#step-4-mount-the-motors)
5. [Fit the coupler and drive gear](#step-5-fit-the-coupler-and-drive-gear)
6. [Press in the frame bearings](#step-6-press-in-the-frame-bearings)
7. [Join the cross members to the motor-side frame](#step-7-join-the-cross-members-to-the-motor-side-frame)
8. [Attach the drive plate](#step-8-attach-the-drive-plate)
9. [Place the floor and rollers](#step-9-place-the-floor-and-rollers)
10. [Insert the pick rod](#step-10-insert-the-pick-rod)
11. [Fit the exit rod and pinion](#step-11-fit-the-exit-rod-and-pinion)
12. [Install the gate](#step-12-install-the-gate)
13. [Add the idler axle](#step-13-add-the-idler-axle)
14. [Close the frame](#step-14-close-the-frame)
15. [Lock the drive parts](#step-15-lock-the-drive-parts)
16. [Fit the IR pair](#step-16-fit-the-ir-pair)
17. [Mount and load](#step-17-mount-and-load)

After step 17: [wire it](wiring.md), [set up and calibrate the software](calibration.md), then [set the gate](#set-the-gate) and run the [final checks](#final-checks).

## Step 1: Test the fits

[Watch the assembly animation](../../assets/card-dispenser/index.html#assembly)

**Parts:** P1 ×1, H2 ×5. Test with H1, H8, H9 and an 8 mm rod.

Print the coupon (see [Printing](printing.md)) and confirm each fit before printing the rest. Try inserts in the three dotted holes first. The parts use 4.4 mm; if another size works better, change it in the CAD and export the parts again.

| Coupon feature                                        | Pass                                                                            | If it fails, adjust       |
|-------------------------------------------------------|---------------------------------------------------------------------------------|---------------------------|
| Small holes with 1, 2 and 3 dots: 4.2, 4.4 and 4.6 mm | One takes an insert straight and flush, with no bulging, and holds a snug screw | `INSERT_HOLE`             |
| Two holes 35 mm apart, plus centre hole               | Motor ears line up, boss drops in                                               | `M_EAR_PITCH`, `M_OFFSET` |
| Large bearing pocket                                  | 688ZZ presses in by hand                                                        | `BEARING_688`             |
| 12.05 mm hole                                         | HF0812 presses in firmly by hand, without hammering                             | `HF_BORE`                 |
| 8.15 mm hole                                          | Rod slides without wobble                                                       | `ROD_BORE`                |
| Flat-sided socket                                     | Motor shaft fits snugly                                                         | `D_DIA`, `D_FLAT`         |

The model assumes typical motor sizes. Check that the shaft tip is 10 mm from the mounting face, the flats are 6 mm long and the ears are 1 mm thick.

![Step 1: Test the fits](img/s01.jpg)

## Step 2: Set the heat-set inserts

[Watch the assembly animation](../../assets/card-dispenser/index.html#assembly)

**Parts:** H2 ×27.

Install 27 inserts, flush and straight. Put the smooth collar end in first. Stop when flush: the holes are 6.7 mm deep, so an insert can go too far. Go slowly on the pinion and the narrow bars, where the walls are thin.

| Part             | Inserts | Where                                         |
|------------------|---------|-----------------------------------------------|
| P6 Back wall     | 4       | Both ends                                     |
| P4 Front plate   | 4       | Both ends of each rail                        |
| P8 Receiver bar  | 2       | Both ends                                     |
| P12 Gate bridge  | 2       | Both ends                                     |
| P7 Rear base bar | 2       | Both ends                                     |
| P5 Drive plate   | 5       | Standoff tips                                 |
| P5 Drive plate   | 4       | Motor boss tips, on the side facing the frame |
| P10 Gate         | 2       | Top, one above each guide tab                 |
| P24 Pick coupler | 1       | Side hole                                     |
| P23 20T pinion   | 1       | Side hole                                     |

!!! note "The exit hubs have no insert"
    P17 and P18 have a 2.7 mm hole that takes a self-tapping M3 grub screw, because the wall is
    only 4 mm thick. See [step 15](#step-15-lock-the-drive-parts).

![Step 2: Set the heat-set inserts (revision 9 picture)](img/s02.jpg)

*The picture is from revision 9. Revision 10 has one more insert, in the gate.*

## Step 3: Prepare the rollers and gate

[Watch the assembly animation](../../assets/card-dispenser/index.html#assembly)

**Parts:** P14, P17, P18, P10, P11, H9 ×2, H27 ×4, H28 ×4. Optional: a drop of glue.

!!! danger "Both one-way bearings must lock the same direction"
    Press the two HF0812 bearings (H9) in from opposite ends of the hub, with their marked faces
    pointing to the **same end** of the hub.

    Test: put the 8 mm rod through both. It should turn freely one way and lock the other.
    If it locks both ways, one bearing is backwards.

1.  Press both H9 bearings into the pick hub (P14), locking the same way.
2.  Roll the four 17 × 2.5 O-rings (H27) onto the pick hub (P14), one into each groove. They stretch about 19% onto the 20.23 mm groove.
3.  Roll two 14 × 2.5 O-rings (H28) onto each exit hub (P17, P18).
4.  Check that every ring sits down in its groove without a twist.
5.  Press the gate lip (P11) into its seat in the gate (P10). Seat it dry, or with **one small drop of glue at the centre only**. Never glue along the length of the lip.

![Step 3: Prepare the rollers and gate (revision 9 picture)](img/s03.jpg)

*The picture is from revision 9. The pick O-rings are now 17 × 2.5 mm, and the gate lip is pressed in, not taped.*

## Step 4: Mount the motors

[Watch the assembly animation](../../assets/card-dispenser/index.html#assembly)

**Parts:** P5, H1 ×2, H4 ×4.

Screw both motors to the outer face of the drive plate. Set the pick motor with its ears horizontal, front to back, and its wire cap down. Set the exit motor with its ears vertical and its cap toward the front.

![Step 4: Mount the motors](img/s04.jpg)

## Step 5: Fit the coupler and drive gear

[Watch the assembly animation](../../assets/card-dispenser/index.html#assembly)

**Parts:** P22, P24.

Push the 40T gear (P22) fully onto the exit motor shaft and the coupler (P24) onto the pick motor shaft. The coupler’s insert hole must face up. The shaft flats allow two positions, so turn the shaft gently if needed.

![Step 5: Fit the coupler and drive gear](img/s05.jpg)

## Step 6: Press in the frame bearings

[Watch the assembly animation](../../assets/card-dispenser/index.html#assembly)

**Parts:** P2, P3, H8 ×4.

Press two 688ZZ bearings into each frame from its inner face. The top of each frame is the straight edge with the finger notch.

![Step 6: Press in the frame bearings](img/s06.jpg)

## Step 7: Join the cross members to the motor-side frame

[Watch the assembly animation](../../assets/card-dispenser/index.html#assembly)

**Parts:** P2, P4, P6, P7, P8, H3 ×6.

Do this before the drive plate, which covers two of these screws. Screw the back wall, front plate, receiver bar and rear base bar to the frame, driving the screws from the frame’s outer face. The back wall goes in with its thumb notch at the top.

![Step 7: Join the cross members to the motor-side frame](img/s07.jpg)

## Step 8: Attach the drive plate

[Watch the assembly animation](../../assets/card-dispenser/index.html#assembly)

**Parts:** Drive assembly from step 5, H4 ×5.

Hold the drive plate against the motor side. Drive five M3×10 screws from the frame’s inner face.

![Step 8: Attach the drive plate](img/s08.jpg)

## Step 9: Place the floor and rollers

[Watch the assembly animation](../../assets/card-dispenser/index.html#assembly)

**Parts:** P9, P14 assembly, P16 ×1, P17 assembly.

Work with the frame lying flat, inner face up.

1.  Let the motors hang off the table edge.
2.  Set one pick spacer (P16) on the pick bearing.
3.  Set the motor-side exit hub at the exit position, grub-screw end toward the frame.
4.  Hold the pick roller in the floor slot and lower the floor and roller together.

![Step 9: Place the floor and rollers](img/s09.jpg)

## Step 10: Insert the pick rod

[Watch the assembly animation](../../assets/card-dispenser/index.html#assembly)

**Parts:** H11, P16 ×1.

Push the 87 mm rod in from the open side. Pass it through the second spacer, the hub, the first spacer and the bearing. Seat it in the coupler until it bottoms out.

![Step 10: Insert the pick rod](img/s10.jpg)

## Step 11: Fit the exit rod and pinion

[Watch the assembly animation](../../assets/card-dispenser/index.html#assembly)

**Parts:** P18 assembly, P23, H12.

1.  Set the plain-side exit hub in its slot.
2.  Slide the pinion in from the front, between the frame and drive plate. Turn it to mesh with the 40T gear, leaving about 1.5 mm to the frame.
3.  Push the 92 mm rod from the open side through both hubs, the bearing and the pinion.
4.  Stop when the rod end is flush with the outer end of the pinion.

![Step 11: Fit the exit rod and pinion](img/s11.jpg)

## Step 12: Install the gate

[Watch the assembly animation](../../assets/card-dispenser/index.html#assembly)

**Parts:** P10 assembly, P12, H15 ×2, H5 ×2, H3 ×1.

Build the gate stack on the bench, then slide it in as one piece. The two fingers under the bridge keep a tall stack from sliding forward over the gate.

1.  Set a spring on the gate at each screw position. The two screws sit 24 mm either side of centre, one above each guide tab.
2.  Lower the bridge so its two fingers enter the grooves in the back of the gate. The fingers sit 11 mm either side of centre.
3.  Thread an M3×20 screw through the bridge into each gate insert. Stop when about 6 mm separates the gate and bridge.
4.  Slide the stack into the frame pocket and slot.
5.  Fix the bridge with one screw from the frame’s outer face.

Turning a gate screw clockwise raises that side of the gate. It should slide freely on the fingers; if it binds, clean up the grooves.

![Step 12: Install the gate (revision 9 picture, one centre screw)](img/s12.jpg)

*The picture is from revision 9. Revision 10 has two M3×20 screws and two springs, one above each guide tab, and the bridge fingers sit further in.*

![Close-up of the gate bridge fingers and the grooves in the gate (revision 9 position)](img/s12b.jpg)

## Step 13: Add the idler axle

[Watch the assembly animation](../../assets/card-dispenser/index.html#assembly)

**Parts:** H13, H10 ×2, P20, P21 ×2, H14 ×1.

This is the fiddliest step.

1.  File a chamfer on both ends of the 5 mm rod.
2.  Thread on an end spacer, bearing, middle spacer, bearing and end spacer.
3.  Check that nothing sags into the channel behind the strap. Slide a spring up under the strap in the motor-side slot, bending it as it goes, until its top end reaches the top of the slot.
4.  Slide the axle end into the slot below the spring. The chamfer pushes the spring up, and the 16 mm spring compresses into a 13.2 mm space.

![Step 13: Add the idler axle](img/s13.jpg)

![Close-up of an idler spring held in its slot by the strap](img/s13b.jpg)

## Step 14: Close the frame

[Watch the assembly animation](../../assets/card-dispenser/index.html#assembly)

**Parts:** P3, H14 ×1, H3 ×7.

Every rod and tab must seat before you tighten anything.

1.  Slide the second spring up under the strap in the plain-side slot, the same way as the first.
2.  Lower the plain-side frame onto the cross members, floor tongues, gate tab and rods. The chamfer on the idler axle nudges its spring up.
3.  Fit seven screws.

![Step 14: Close the frame](img/s14.jpg)

## Step 15: Lock the drive parts

[Watch the assembly animation](../../assets/card-dispenser/index.html#assembly)

**Parts:** H6 ×2, H7 ×2.

Tighten the four grub screws with the gears and hubs lined up. Snug the two in the coupler and pinion without cranking, because they push the insert back out.

1.  Fit an M3×6 into the coupler from above, onto the pick rod.
2.  Line the pinion teeth up with the 40T gear. Fit an M3×6 into the pinion.
3.  Centre each exit hub in its floor slot, hole facing front.
4.  Drive an M3×4 into each hub through the open front. The screws cut their own thread.

**Check:** with the motor still, the pick roller spins freely by hand in the feed direction and locks the other way.

!!! warning "Exit hub grub screws strip the plastic if over-tightened"
    Tighten each M3×4 only until the rod stops turning inside the hub, ideally onto a small flat
    filed on the rod. Add a drop of thread locker.

![Step 15: Lock the drive parts](img/s15.jpg)

## Step 16: Fit the IR pair

[Watch the assembly animation](../../assets/card-dispenser/index.html#assembly)

**Parts:** H16, H17.

The two IR parts face each other across the card path. Push the IR LED into the gate bridge from the top. Push the phototransistor into the receiver bar from below.

!!! tip "Telling the two apart"
    The **clear** LED is the emitter (gate bridge, top). The **dark** one is the phototransistor receiver (receiver bar, bottom).

![Step 16: Fit the IR pair](img/s16.jpg)

## Step 17: Mount and load

[Watch the assembly animation](../../assets/card-dispenser/index.html#assembly)

**Parts:** P13, P25, P26, steel nuts, cards.

1.  Drive the upper mounting screw over the top and the lower one under the rollers, through the notch in the rear base bar. Do this with the hopper empty.
2.  [Wire the dealer](wiring.md) to the Raspberry Pi and [set up the software](calibration.md).
3.  Load up to two decks.
4.  Pack steel nuts into the follower (P13). Its cavity holds about 18 cm³, about 58 to 73 g when packed.
5.  Press the lid (P25) in until it clicks. Its ridges snap into grooves in the end walls of the cavity.
6.  Slide the arms (P26) into the sockets in the follower's front posts, from the front face. They are a friction fit with no latch. To remove one, pull it straight forward.
7.  Set the follower on the cards over the pick roller, then push it forward until the arms touch the rear face of the gate. The arm length sets where the weight parks: a shorter reach parks it further forward, 1 mm for each mm shorter. The 12.5 mm arms are the recommended set; see [Revision 10](revision-10.md#tuning-the-follower).

![Step 17: Mount and load (revision 9 picture, old follower)](img/s17.jpg)

*The picture is from revision 9 and shows the old follower. Revision 10's follower is a tray over the pick roller, with a lid and two arms; see [Revision 10](revision-10.md#tuning-the-follower).*

## Set the gate

Start with the gate low. Turn the two screws clockwise together, a little at a time and by the same amount, until one card slides under the gate with light drag. Check both sides of the card, because each screw sets its own side.

## Final checks

1.  Rollers turn freely and the gears mesh without binding.
2.  Both motors turn in the feed direction (see the [test menu](calibration.md#first-run)).
3.  The IR receiver changes state when a card blocks it.
4.  Ten deals in a row give one card each, both with a full two-deck stack and with only a few cards left.

A deal should take about 6 seconds by calculation. If something fails, see [Troubleshooting](troubleshooting.md).

