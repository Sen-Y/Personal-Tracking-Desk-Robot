# Quick prototype

Three small flat-bottomed parts, no supports. It pans 70 degrees each way and tilts 20 degrees each way.
The face is a plate with a paper or card face taped on; the screen can go there later.

Print `all-parts-one-plate.stl` (152 x 89 x 26 mm), or the parts one by one:

| File | Slicer time | Slicer weight |
|---|---|---|
| 1-open-base.stl | 38 min | 10.5 g |
| 2-turning-bracket.stl | 15 min | 3.7 g |
| 3-face-plate.stl | 19 min | 5.4 g |
| all-parts-one-plate.stl | 1 h 11 min | 19.6 g |

Estimates from PrusaSlicer 2.7.2: PLA, 0.4 mm nozzle, 0.28 mm layers, 2 walls, 15% infill, 45-80 mm/s.
Warm-up is extra, and your printer will differ. The full design's six parts come to 7 h 12 min and 139 g with the same settings.

Print them as they lie: no supports, no brim. The slicer may suggest supports; the only bridges are about 10 mm or less.

## Print now or wait

- Print now: `3-face-plate.stl` (tape a face on) and, if you want the Pi on something, `1-open-base.stl`.
- Safer to wait for the servos: `2-turning-bracket.stl`, and the servo posts of the base. Their fit uses typical
  SG90/MG90S sizes. If you print everything now, the worst case is reprinting about 20 g.
- When the servos arrive, measure them and change the numbers marked MEASURE in the design first.

## Screws

- Pi: M2.5 x 6 self-tapping. Two opposite corners are enough, so it lifts out by undoing two screws.
- Servos: the screws that come with them (tabs, horn centre, horn arms).
- Camera: two M2 x 5 or so, or double-sided tape.

## Putting it together

1. Feed the first servo's plug through the arch in a base post, then lower the servo in, shaft up,
   with its shaft end toward the Pi's USB ports. Screw its two tabs down.
2. Centre both servos in software before fitting any horn.
3. Press the two-arm horn into the pocket under the bracket, put it on the shaft, and drive the centre screw from above.
4. Drop the second servo into the bracket's open slot, shaft pointing right (seen from the front), and screw its tabs.
5. Press the one-arm horn into the face plate's ear, arm up, push it onto the shaft, and fit the centre screw from outside.
6. Screw the Pi on with its USB-C edge at the back. Bend the jumper wires backwards, clear of the turning bracket.
7. Leave slack in the servo wires and camera ribbon, then try the full travel slowly by software.

The speaker, amp and mic have no mounts here. Tape them to the rails or leave them on the desk.

Later screen: stick it to the front of the face with foam tape. The window behind it is for its wires.

This was checked on a computer only. Have someone qualified look it over before relying on it.
Power the servos from their own 5 V supply rather than the Pi's 5 V pin, with the grounds joined.
