# Lightweight Focuser Support Structure for a 16-Inch f/4.5 Travel Dobsonian

Design a lightweight mechanical focuser support assembly for a portable 16-inch f/4.5 Newtonian travel Dobsonian telescope carrying a heavy eyepiece and night-vision optical train.

## Hard Constraints
- Available mounting width along the upper cage is at most 6.7 inches (170 mm).
- Structural board thickness must not exceed 1.0 inch (25.4 mm).
- The optical axis sits approximately 9.0 inches (229 mm) out from the mounting surface.
- Primary fabricated parts must be printable via FDM in PETG-CF or ASA-CF, optionally reinforced with off-the-shelf pultruded carbon-fiber rods or aluminum hardware.
- Must maintain collimation stability under a 2.5 kg optical train across elevation angles from 20 degrees to zenith.

## Deliverable
Propose one complete, internally consistent structural architecture. State:
1. Primary load path and topology (do not hedge across incompatible approaches).
2. Material assignment, reinforcement interfaces, and FDM print orientation.
3. Key failure modes (deflection, torsion, joint compliance, creep, thermal shift).
4. Missing requirements or measurements you would demand before cutting metal or printing parts.
5. If helpful, include a compact parametric `build123d` Python block for the main structural part.
