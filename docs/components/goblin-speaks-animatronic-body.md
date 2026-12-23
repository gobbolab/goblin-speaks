---
layout: default
title: Goblin Speaks Animatronic Body
description: A 3D-printable animatronic torso with a quiet servo-driven jaw mechanism, designed to carry the Goblin Speaks head.
---

# Goblin Speaks Animatronic Body

The Goblin Speaks Animatronic Body is the printable torso that sits under the [Goblin Speaks Head](goblin-speaks-head.md). It holds the mouth servo, drives the jaw through a pushrod, and gives the head and the optional arm something solid to bolt to.

The mouth is driven by an **SG90 micro servo** on the Servo Bonnet and controlled by the [`GSBody`](https://github.com/gobbolab/goblin-speaks/blob/main/src/animatronic/gs_body.py) class, which opens and closes the jaw for as long as the audio plays.

> **Status:** this revision of the body and mouth linkage is designed and checked in CAD (no overlaps, clearances checked through the full jaw travel), but has not been printed or run yet. Treat the dimensions and print settings below as a starting point and expect to adjust after the first build.

---

## How the jaw works

The jaw is a nutcracker-style hinge in the head. A short **jaw lever** is glued into the mouth piece and pivots on an M3 rod through the head. The lever's 22 mm tail is joined to the servo horn by a **pushrod** (M2 threaded rod with a ball link at each end).

- The servo shaft faces the side of the body and the horn swings at a 10 mm radius.
- **Servo at 90° is mouth closed.** 120° opens it about 13°, 150° about 23°.
- Ball links, not fixed pins, join the rod to the horn and lever so the rod can tilt as the jaw swings and nothing binds.
- The pushrod is 226.5 mm between ball centres. A printable setting jig makes sure it is exactly that length.

### Keeping it quiet

- The servo sits on a TPU pad, and its ear screws go through TPU washers.
- The back and front panels sit on TPU gaskets.
- The body is held to the floor on TPU washers and rings under each screw head.
- A TPU flap closes the slot the pushrod passes through.
- When Goblin Speaks stops, the body closes the mouth and releases both servos, so they do not keep holding a position. (The servo board would otherwise keep sending the last position after the program has ended.) A released arm can sag or fall under its own weight.
- A hobby servo jumps to its target angle as fast as it can, and that jump is most of the noise. A smaller jaw travel (a lower `mouth_open_angle`) and a longer `mouth_movement_delay` help. Eased movement in software would help more, but `GSBody` does not do that yet.

---

## 3D Model Files

> 🔗 **[Goblin Speaks Animatronic Body — Printables](#)** *(link coming soon)*

The models are built in GoblinCAD, one script per part plus an assembly. The parts are listed below by the name used in the assembly.

### Printed parts

| Qty | Part | Material | Notes |
|-----|------|----------|-------|
| 1 | Body, lower half (`01_body_bottom`) | PETG or PLA | Includes the servo tower. Print on its floor. |
| 1 | Body, upper half (`02_body_top`) | PETG or PLA | Prints upside down, no supports. |
| 1 | Back panel, lower (`03_back_panel_lower`) | PETG or PLA | Flat plate. |
| 1 | Back panel, upper (`04_back_panel_upper`) | PETG or PLA | Flat plate. Glue to the lower panel with a 10 mm overlap. |
| 1 | Front panel, lower (`11_front_panel_lower`) | PETG or PLA | Print as modelled. |
| 1 | Front panel, upper (`12_front_panel_upper`) | PETG or PLA | Print as modelled. |
| 1 | Jaw lever (`05_jaw_lever`) | PETG or PLA | Print flat, 100% infill. |
| 1 | Mouth piece | Resin | Hollow, 2 mm wall, flat back open for draining. |
| 1 | Linkage jig (`19_linkage_jig`) | PETG or PLA | Used once to set the rod length. |
| 1 | Servo pad (`07_servo_pad_tpu`) | TPU | |
| 2 | Ear washers (`08_ear_washer_tpu_x2`) | TPU | |
| 2 | Back gaskets (`09`, `10`) | TPU | Lower and upper. |
| 2 | Front gaskets (`16`, `17`) | TPU | Lower and upper. |
| 4 | Floor washers (`13_floor_washer_tpu_x4`) | TPU | |
| 4 | Floor rings (`14_floor_ring_tpu_x4`) | TPU | |
| 1 | Notch flap (`15_notch_flap_tpu`) | TPU | |
| 1 | *(optional)* Horn offset arm (`18_horn_offset_arm`) | PETG or PLA | Only if your horn leaves less than 4.5 mm under it. |

### Print settings

| Parts | Settings |
|-------|----------|
| Body halves | 0.20 mm layers, 4 perimeters, 25% gyroid infill, 5 top and bottom layers. Add a 3 mm brim to the lower half (it is tall and narrow). No supports. |
| Panels | 0.20 mm layers, 3 perimeters, 20% infill. |
| Jaw lever | 0.15 mm layers, 4 perimeters, 100% infill. Drill the pivot bore to 3.2 mm afterwards. |
| TPU parts | 0.20 mm layers, slow (about 20 to 25 mm/s), no supports or brim. |

PETG is preferred for the body: it damps servo buzz a little better and takes the self-tapping M3 screws well.

---

## Bill of Materials

| Qty | Part | Notes |
|-----|------|-------|
| 1 | SG90 micro servo, with horn and screws | Same servo family as the arm. |
| 1 | M2 threaded rod, 300 mm | Cut to about 210 mm (see the jig). |
| 2 | M2 ball link rod ends, 18 mm | 2 mm ball hole, M2 thread. Usually sold in packs of 10. |
| 2 | M2 x 8 screws | Ball links to the horn and to the jaw lever. |
| 2 | M2 screws for the servo ears | The ones supplied with the servo, or M2 x 10. |
| 4 | M3 x 12 screws | Join the two body halves. |
| 4 | M3 x 10 screws | Front panels. |
| 4 | M3 x 8 screws | Back panels. |
| 4 | #6 x 3/4 in pan head wood screws | Body to the wood floor. |
| 1 | M3 threaded rod and nuts | Jaw pivot and neck posts. |
| 1 | CA glue | Panel halves, mouth peg, flap. |
| 1 | *(optional)* quieter micro servo | Same case size as the SG90. Check it fits the tower. |

Filament: about 600 g of PLA or PETG and 20 g of TPU.

You also need a screwdriver with a shaft about 4 mm thick and at least 80 mm long, to reach the servo screws through the side of the body.

---

## Build Steps

Before you start, check the gap under your servo horn. The ball link sits between the horn and the servo case, so you need **at least 4.5 mm** from the case face to the underside of the horn. If your horn leaves less, use the optional offset arm.

1. **Make the pushrod.** Thread a ball link onto each end of the M2 rod and set the length on the jig (see [below](#setting-the-pushrod-length-with-the-jig)). Lock both links with thread locker or an M2 nut. Leave the pushrod on the bench.

   ![Pushrod with a ball link on each end, lying on the setting jig](../images/animatronic-body/jig-overview.jpg)

2. **TPU washers.** Press one TPU floor washer into each of the four recesses in the underside of the lower half.

   ![TPU washers in the underside of the lower body half](../images/animatronic-body/step-02.jpg)

3. **Mount the body to the floor.** Feed the wires through first. Put a TPU ring under each #6 wood screw and fix the body to the floor. Do not overtighten.

   ![Body mounted on the floor board](../images/animatronic-body/step-03.jpg)

4. **Servo.** Put the TPU pad on the tower, then slide the servo in through the large slot in the side wall until the ears sit on the pad. Fit a TPU washer under each ear screw head and drive the two screws through the same slot. The servo lead leaves at the top end, through the slot in the tower. Do this before the horn goes on.

   ![Servo and TPU pad fitted in the tower, seen through the side slot](../images/animatronic-body/step-04.jpg)

5. **Pushrod to horn (on the bench).** Drill the horn hole to 1.7 mm at 10 mm radius so the M2 screw bites. Fix one end of the pushrod to the horn with an M2 x 8 screw through the ball. Snug it: the link should swivel around the ball.

   ![Ball link fixed to the servo horn on the bench](../images/animatronic-body/step-05.jpg)

6. **Horn onto servo.** Set the servo to 90° first. Press the horn on, pointing back, with the pushrod standing up through the open body, then fit the centre screw through the side slot.

   ![Horn fitted on the servo shaft](../images/animatronic-body/step-06.jpg)

7. **Upper body half.** Lower it over the pushrod (the roof slot is open to the back) and fix it with four M3 x 12 screws from inside the top flange.

   ![Upper body half lowered over the pushrod](../images/animatronic-body/step-07.jpg)

8. **Front panels (on the bench).** Glue the upper shell onto the collar of the lower shell.

   ![Front panel shells being glued together on the bench](../images/animatronic-body/step-08.jpg)

9. **Fit the front panels.** Stick the TPU gaskets on, then fix the panels with four M3 x 10 screws from inside, through the open back.

   ![Front panels fitted with gaskets](../images/animatronic-body/step-09.jpg)

10. **TPU flap.** Slide it around the rod from the back. Glue the front end and the side edges.

   ![TPU flap around the pushrod at the roof slot](../images/animatronic-body/step-10.jpg)

11. **Head (on the bench).** Glue the mouth piece onto the jaw lever's peg. Fit the lever and mouth into the head and fix them with the M3 pivot rod and nuts.

   ![Head with jaw lever and mouth piece on the bench](../images/animatronic-body/step-11.jpg)

12. **Mount the head.** Lower the head onto the body and fix it with the M3 neck rods and nuts.

   ![Head lowered onto the body](../images/animatronic-body/step-12.jpg)

13. **Connect the jaw.** Fit the pushrod's upper ball link to the jaw lever tail with an M2 x 8 screw. The jig has already set the length, so it is 226.5 mm between ball centres. With the servo at 90° the mouth should be closed; if it is not, screw both links in or out by the same amount.

   ![Pushrod connected to the jaw lever tail](../images/animatronic-body/step-13.jpg)

14. **Back panel (on the bench).** Glue the two back panel halves together and stick the TPU gaskets to the body.

   ![Back panel and gaskets on the bench](../images/animatronic-body/step-14.jpg)

15. **Close the back.** Fix the back panel with four M3 x 8 screws.

   ![Back panel fixed with four screws](../images/animatronic-body/step-15.jpg)


![The finished body with the head fitted](../images/animatronic-body/complete.jpg)

Once everything works, plug the large screwdriver slot in the side wall with a little TPU, foam or tape. It lets some servo noise out.

### Setting the pushrod length with the jig

The jig is a flat bar with two M2 x 8 screws standing up from it, 226.5 mm apart. It sets the distance between ball centres, so it works whatever the exact size of your ball links.

1. Push the screws up through the jig from underneath so about 4 mm sticks out of the top.
2. Thread a ball link onto each end of the rod with both balls facing the same way.
3. Lay the rod on the jig and drop each ball over its screw. Turn the links in or out until both balls drop on without force.
4. Lock the links, then lift the rod off.

![A ball link sitting over one of the jig screws](../images/animatronic-body/jig-closeup.jpg)

---

## Configuration

The body is driven by the `gs_body` animatronic class. The mouth servo uses channel 1 on the Servo Bonnet by default.

```yaml
components:
  goblin_body:
    type: animatronic
    class: gs_body
    mouth_pin: 1
    mouth_closed_angle: 90
    mouth_open_angle: 120
```

| Field | Default | Description |
|-------|---------|-------------|
| `mouth_pin` | `1` | Servo Bonnet channel for the mouth servo. |
| `mouth_closed_angle` | `70` | Servo angle with the mouth closed. Use **90** with this body. |
| `mouth_open_angle` | `180` | Servo angle with the mouth open. This body opens about 13° at 120° and 23° at 150°. Keep it below about 165°. |
| `mouth_movement_delay` | `0.6` | Seconds the mouth stays open, and then closed, on each cycle. |
| `mouth_min_pulse`, `mouth_max_pulse` | `750`, `2250` | The pulse width in microseconds that puts the mouth servo at 0° and at its far end. Many servos need `500` and `2500`; see below. |
| `arm_min_pulse`, `arm_max_pulse` | `750`, `2250` | The same for the arm servo. |

**If a servo shakes, buzzes or hits its stops**, its pulse range probably does not match the default. The angle the software asks for maps onto the pulse width between `*_min_pulse` and `*_max_pulse`; a servo that wants a wider range than that is driven past its end, and one that wants a narrower range is driven into its stops. Check the servo's data sheet (500–2500 µs is common) and set the pair, then use **Set Arm Angles** or **Set Mouth Angles** in the menu to find the angles that work. The **I2C Check** shows the pulse each servo is being sent, worked out against these ranges.

All of these settings are checked when the body loads. A value outside its sensible range (a servo channel above 15, an angle above 180, `arm_steps: 0`) stops the program with a message naming the setting.

Start with `mouth_open_angle: 120` and raise it only if you want a wider mouth. Smaller travel is also quieter. See the [configuration reference](../software/configuration.md) for the rest of the file.

---

## Software Implementation

The body is powered by the `GSBody` software component. The `animate` action runs the mouth (and the arm servo, on channel 0 by default) for the number of seconds you give it, which a sequence normally takes from the length of the audio clip.

The mouth and arm can also be driven separately: `lip_sync` moves only the mouth, `move_arm` only the arm (it stays wherever it stopped), and `reset_arm` moves the arm smoothly back to its start angle. For example, move the arm during one sound, then reset it for the next.

[Read more about sequences and the body's actions](../software/configuration.md)
