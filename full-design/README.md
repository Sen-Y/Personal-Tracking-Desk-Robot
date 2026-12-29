# Desk robot, rough second version

STL files are in `stl/`, in mm, already turned the right way up for printing. PLA or PETG, 0.2 mm layers, 3 walls, 15-20% infill (neck: 4 walls, 40%). Drawn to need no supports.

| File | Size (mm) | Print now? |
|---|---|---|
| `1-pi-tray.stl` | 104 x 79 x 44 | Yes. Uses published Pi 4 sizes. Only the USB-C plug opening (14 x 9) is a guess. |
| `2-base-shell.stl` | 104 x 82 x 50 | Yes, as a test print. The rails should fit the tray, but the pan servo slot, speaker ribs and amp ribs are guesses. |
| `3-neck.stl` | 56 x 54 x 22 | Wait for the servos and their horns. |
| `4-head.stl` | 86 x 84 x 38 | Wait for the screen, camera and servo horn. |
| `5-head-back-cover.stl` | 76 x 50 x 7 | Wait for the head parts and mic. |
| `6-visor.stl` | 68 x 46 x 4 | Wait for the screen and camera. Dark filament looks best. |

## Measure when the parts arrive

- Servo: body length and width, tab height, thickness and length, screw spacing, case height, gear bump height, horn sizes
- Screen: module width, height, thickness, lit area and where it sits
- Camera: lens position, width and height, mounting hole spacing
- Speaker: width and depth. Amp: length, height, thickness
- Mic: length, width, thickness, and the USB extension lead's socket
- USB-C plug: width and height of its plastic body

## Screws

2x M3 x 10 (tray), 1x M3 x 8 (head pivot), 2x M2.5 x 6 (Pi), 2x M2.5 with washers (screen), 4x M2.5 x 8 (head cover), 2x M2 (camera), plus the screws that come with the servos. All cut their own thread in the plastic.

The visor's two pegs line it up with the head. Stick it on with thin double-sided tape or a little glue.

The tray and head back cover are the same as in the first version. The base, neck and head changed.

The mic also needs a short USB-A extension lead.

## Wiring extras to have on hand

- Servo plugs are female, so they need about 4 male-to-female jumpers (female-to-female won't fit them).
- Power the two servos from their own 5 V supply, with its ground joined to the Pi's, so they do not reset the Pi. The amp and fan can use the Pi's two 5 V pins.
- Camera ribbon: about 30 cm; 15 cm is unlikely to reach from the head to the Pi.
- Pan servo screws into the base roof: 6 mm or shorter.
