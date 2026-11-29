# Warping, cooling and plastic use

## A large flat PLA part lifting at one corner

Setup where it failed: a 301 mm PLA base, 6 to 10 mm from the bed edge, SuperTack plate at 40 °C, garage at about 10 °C, door closed, stock fans.

What changed, all before the reprint:

1. Shrank the part so a 10 mm brim fits with margin from the bed edges, and gave it a plate of its own. A failure then costs only that plate.
2. Part fan on its filament slot: 40% minimum, 50% maximum (stock 60 to 100%). Bridges and overhangs still get 100%.
3. Auxiliary fan 0 on every slot that prints on that plate, support and interface slots included. It blows across the bed from the side.
4. Brim with no gap to the part (`brim_object_gap` 0).
5. Corner tabs: 0.8 mm thick, reaching 12 mm past each corner, modelled as a second part of the object.
6. Chamber target 35 °C.

Result: the base printed with no lifting on 2026-11-28, about 6.8 hours including a 17-minute AMS pause. The brim and tabs stayed flat throughout.

## Chamber heating

1. The chamber target is per filament slot (`chamber_temperatures`). The G-code sends `M141 S<target>`.
2. The start G-code waits for the chamber only when the target is 40 °C or more. Below that, printing starts at once.
3. In a 10 °C garage with the door closed, a 35 °C target reached only 22 to 24 °C over six hours. Expect little from it there.
4. PLA tolerates 35 °C. Above about 45 °C, PLA can soften in the feed path and clog.

## Fans

1. Part fan, auxiliary fan and chamber target are per filament slot. Changing them changes every part on that slot.
2. The exhaust fan is set by the machine start G-code (`M106 P3`). No filament setting reaches it.
3. Status reports show the part fan and the auxiliary fan separately, so you can confirm the auxiliary fan stays at 0.

## Using less plastic

On a 0.8 mm nozzle, measured per feature in the G-code for one kit:

| Feature | Share of plastic |
|---|---|
| Outer and inner walls | about 35% (47% on wall-heavy plates) |
| Solid skins, bridges and solid infill | about 33% |
| Sparse infill (15% grid) | about 18% |
| Supports | about 6% |
| Prime tower | about 5% |

| Setting change | Total |
|---|---|
| As sliced (15% grid, 4 top, 3 bottom layers) | 1,520 g, 31.8 h |
| 10% grid, 3 top, 2 bottom layers, partial vertical shells | 1,286 g, 29.4 h |
| 15% lightning, 3 top, 2 bottom layers, partial vertical shells | 1,123 g, 28.4 h |

1. Lightning infill only grows where a top surface needs it.
2. Keep two wall loops where parts have dovetails, holes or magnet pockets.
3. A thinner part saves little: the wall loops trace every surface detail regardless of thickness.
4. Large flat tops over lightning infill may show slight dimpling.

## Fit measurements

1. 8 × 3 mm disc magnets (measured 8.02 × 2.76 mm) press-fit a pocket designed at 8.5 mm wide and 3.2 mm deep.
2. That size includes the 0.37 mm round-hole shrink above.
3. Parts printed on an A1 (0.4 mm nozzle, 0.20 mm layers, PLA Pure) slid onto an H2C 0.8 mm print with the same 0.30 mm dovetail clearance. The fit was perfect.
