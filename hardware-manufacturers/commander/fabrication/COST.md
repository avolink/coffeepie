# Commander - what the boards cost to make

Status of 2026-11-24. US dollars, before shipping, import duties and taxes. A summary for planning, not a price list.

## Method

The three custom boards were quoted on JLCPCB's instant quote (PCB fabrication plus Standard PCBA assembly, both
faces) at 5, 10, 100, 1,000 and 10,000 units, from the packages in `gerber/` as they stood that day:

| Board | Build |
|---|---|
| `commander_mainboard` revA1 | 12 layers, 1.2 mm, ENIG, via-in-pad filled and capped, 0.15 mm vias, impedance control |
| `commander_hub` revU0 | 6 layers, 0.8 mm, ENIG, M.2 gold fingers, 0.15 mm vias, impedance control |
| `commander_keyboard` revK1 | 2 layers, 1.6 mm, lead-free HASL, RP2040 controller |

Parts are JLC / LCSC stock at their listed prices. JLC's quote silently leaves out any part it does not have enough
of; from 100 units that removes the most expensive chips, so those lines were added back at JLC's own listed price.
Figures from 100 units up are therefore estimates.

The mainboard and hub packages are marked QUOTE-ONLY: the design has not been reviewed by a layout engineer yet
(see `pcb/commander_mainboard/DESIGN_NOTES.md`).

## Cost per set of three boards

| Per set (mainboard + hub + keyboard) | 5 | 10 | 100 | 1,000 | 10,000 |
|---|---|---|---|---|---|
| Bare boards | 153 | 84 | 22 | 15 | 14 |
| Assembly fees | 103 | 56 | 10 | 3 | 2 |
| Parts | 111 | 100 | 86 | 79 | 76 |
| **Total** | **~368** | **~240** | **~117** | **~97** | **~92** |

| Per board | 5 | 10 | 100 | 1,000 | 10,000 |
|---|---|---|---|---|---|
| Mainboard | ~233 | ~155 | ~80 | ~69 | ~65 |
| Hub | 98 | 62 | ~28 | ~21 | ~20 |
| Keyboard | 37 | 23 | 9 | ~7 | ~6.50 |

Not included: shipping (DHL to Colombia is about $150 for the five-set prototype order), duties and VAT, yield
losses, test and programming, certification, the plug-in key switches, the battery and tray modules, the case,
cells, keycaps and display.

## What drives the cost

- **Up to about 100 units, one-time fees.** Engineering fees (about $370-400 for the 12-layer mainboard alone),
  assembly setup, stencils and fixtures are paid per order, so the price per set falls by two thirds from 5 to 100.
- **Above 100 units, the parts.** They are about 80 % of the cost, and a few chips barely get cheaper with quantity:
  the LPDDR4 memory (about $29), the RK3566 SoC (about $9.50-10) and the PoE transformer (about $10) are about $48 of
  every mainboard. This is why a set costs about $117 at 100 and still about $92 at 10,000.
- **The mainboard is about 70 % of a set at every quantity.** It is a separate module on an M.2 socket, so a damaged
  hub or keyboard never costs a mainboard.
- **Stock limits volume before money does.** At 100 units the USB5744 hub chip and the RK817 PMIC are short at the
  assembler; at 1,000 also the RK3566 and the LPDDR4; at 10,000 more than forty lines across the mainboard and hub.
  Past about 100 units the main chips have to be ordered ahead from franchised distributors.

## Ways to lower it (not yet quoted)

- Memory, SoC and PoE transformer on contract from franchised distributors instead of listed prices: with the
  contract prices assumed in earlier estimates, a set at 10,000 would be about $62.
- PoE as a variant: the PoE parts unfitted on the base model.
- The mainboard in a multi-up panel (offered by the fabricator from 100 boards).
- Above 1,000 units, a volume contract manufacturer rather than a prototype service.
- Hub: cheaper USB-C muxes, a cheaper USB 3 hub chip.

`estimated-cost.csv` (2026-11-13, from `pcb/commander_mainboard/tools/make_cost_estimate.py`) is an older budget for
the 6-layer mainboard alone, built from price snapshots; it is superseded by this page.
