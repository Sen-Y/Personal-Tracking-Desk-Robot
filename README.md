# Personal Tracking Desk Robot

A small desk robot built around a Raspberry Pi 4. The head turns and nods on two micro servos and carries a camera, and is meant to follow the person at the desk.

![Quick prototype](quick-prototype/preview.png)

## What's here

| Folder | What it is | Slicer estimate |
|---|---|---|
| [`quick-prototype/`](quick-prototype/) | Three-part open frame with a paper face. **Start here:** print `all-parts-one-plate.stl`. | about 1 h 11 min, 20 g |
| [`full-design/`](full-design/) | Six-part enclosed robot with a slide-out Pi tray and a place for a small screen. Several parts need real measurements first. | about 7 h 12 min, 139 g |

Estimates are from PrusaSlicer with PLA, a 0.4 mm nozzle, 0.28 mm layers, 2 walls and 15% infill.

## Status

- Early version: checked on a computer only, not test-printed yet.
- Servo sizes are typical SG90/MG90S values. Measure yours before printing the parts that hold them.
- The animated face, person tracking, feelings and assistant tools run on a computer: see [`software/`](software/). They are not tried on a real Pi, servos or screen yet, and voice is still being built.

Each folder's README covers printing, screws and wiring. Have someone who knows electronics check the wiring before powering it.
