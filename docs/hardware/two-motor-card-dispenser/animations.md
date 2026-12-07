---
layout: default
title: Animations
description: Interactive assembly and working animations of the two-motor card dispenser.
---

# Animations

!!! info "Status: revision 10 built and running"
    Revision 10 has been printed and assembled, and the builder reports that it deals multiple
    cards "pretty consistently" with the latest follower weight. That is one build's report, not a
    measured success rate. The motor timing and card-length figures are still calculated, not
    measured. Pictures and animations still show revision 9 where the gate and follower differ;
    see [Revision 10](revision-10.md).

The page below has two tabs, **Assembly animation** and **Working animation** (one deal cycle, with a log that uses the software's messages).

[Open full screen: assembly](../../assets/card-dispenser/index.html#assembly){ .md-button }
[Open full screen: working](../../assets/card-dispenser/index.html#working){ .md-button }

<iframe src="../../../assets/card-dispenser/index.html" title="Card dispenser assembly and working animations" width="100%" height="720" style="border: 0;" loading="lazy" allowfullscreen></iframe>

Notes:

- The animations are drawn from the CAD model, not recorded from a real dispenser. The assembly view uses the revision 8 model, so it does not show revision 10's two gate adjusters or the new follower, lid and arms.
- The working animation uses the software's starting settings and assumes no slip, so a real deal may differ.
- The page loads three.js r128 from cdnjs, so it needs an internet connection.
