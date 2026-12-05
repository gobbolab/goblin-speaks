---
layout: default
title: Animations
description: Interactive assembly and working animations of the two-motor card dispenser.
---

# Animations

!!! warning "Status: not yet run on hardware"
    The mechanism was designed and checked in CAD (collision sweeps and geometry checks).
    The fit-test coupon has been printed and a dispenser assembled, but it has **not yet been
    run on the machine**. The software has not been run on a Raspberry Pi, only with simulated pins.

The page below has two tabs, **Assembly animation** and **Working animation** (one deal cycle, with a log that uses the software's messages).

[Open full screen: assembly](../../assets/card-dispenser/index.html#assembly){ .md-button }
[Open full screen: working](../../assets/card-dispenser/index.html#working){ .md-button }

<iframe src="../../../assets/card-dispenser/index.html" title="Card dispenser assembly and working animations" width="100%" height="720" style="border: 0;" loading="lazy" allowfullscreen></iframe>

Notes:

- The animations are drawn from the CAD model, not recorded from a real dispenser. The assembly view uses the revision 8 model.
- The working animation uses the software's starting settings and assumes no slip, so a real deal may differ.
- The page loads three.js r128 from cdnjs, so it needs an internet connection.
