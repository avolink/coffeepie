# Commander boards - production readiness review (2026-11-26)

Scope: `commander_mainboard` (12 layers), `commander_hub` (6 layers, M.2 card), `commander_keyboard` (2 layers).
Reviewed: connectivity, KiCad DRC, JLCPCB limits and JLC's own DFM tool (JLCDFM), signal timing of the fast
interfaces along the real copper paths, impedance against JLC's stack-ups, placement / assembly.

**Verdict: none of the three is released for volume production. The keyboard is ready for a prototype run; the hub and
the mainboard are fit for a prototype run to bring the design up, with the open items below known in advance.**
A first build of 5 is the test of this design; a 1,000-unit order follows a working, measured prototype - not a review.

The corrected boards were built as candidates in each project's `build/` folder (not in git) and **copied over the
project boards on 2026-11-28**: the project files (`commander_*.kicad_pcb`) are the boards of this table, and the
order packages in `fabrication/gerber/*_PROTOTYPE` (Gerbers, drill, BOM, placement) were made from them the same
day. The hub's rules (`commander_hub.kicad_pro` / `.kicad_dru`) came with its candidate.

| Board | Candidate | KiCad DRC (fills as saved and refilled) | Model = schematic = board |
|---|---|---|---|
| Keyboard | `commander_keyboard/build/fxk_f1.kicad_pcb` | 0 violations, 0 unconnected | yes |
| Hub | `commander_hub/build/fxh_fin.kicad_pcb` (+ `.kicad_pro`, `.kicad_dru`) | no copper / hole violations, 0 unconnected | yes |
| Mainboard | `commander_mainboard/build/fxm_r2.kicad_pcb` (+ `.kicad_pro`, `.kicad_dru`) | no copper / hole violations, **0 unconnected** | yes |

`fxm_r2` (2026-11-28) = `fxm_q1` + the new RJ45 on the bottom face and the Bob Smith correction (section 2,
"Mechanical / assembly"): 18 line-side nets laid again by `pf_route.py` with the 2 mm isolation rule (15 vias),
`check_head_isolation.py`: 0 pairs under 2.0 mm, model = schematic = board (2110 pads). The model changed with it:
`src/netlist/16_ethernet.net` (C651..C654, nets BS0..BS3), `tools/cpmodel.py` (J12's footprint and LCSC number),
schematic regenerated. Steps: `tools/si/rj45_swap.py`, then `pf_route.py` with `tools/si/head_route.json`.

`fxm_q1` (2026-11-28) = `fxm_n2` + the two ground balls of the SoC joined: U1.B6 by 2.15 mm of bottom-layer track
to an existing ground via; U1.D2 by a via at the empty ball site next to it (50.725, 144.794), for which the
DDR_RZQ reference track on the top layer was moved (R1 turned round, its ground pad on the new via). Memory strobe /
clock pairs unchanged (within 1.4 ps).

`fxm_n2` re-checked 2026-11-26 with the delay model set to the stack-ups of section 5a: model = schematic = board
(2102 pads, 0 differences), no part bodies overlap, lane skews HDMI within 2 ps, USB 3 host within 2.6 ps, the six
memory strobe / clock pairs within 1.4 ps (the thinner outer prepreg changes the via heights by a little).

## 1. What was measured, and how

- **Timing** is measured along the copper a signal really takes, pad to pad (tracks, vias with their height in the
  stack-up, pads), not as the sum of a net's track pieces. Delay model: outer layers 5.95 ps/mm, inner layers
  6.70 ps/mm, via barrels 6.70 ps/mm (+-3 %). Tools: `commander_mainboard/tools/si/` (`lane.py`, `cunet.py`).
- **Skew tuning** adds serpentines to the faster half of a pair (`tune_z.py`), or straightens a serpentine of the
  slower half (`shorten.py`); every result is checked again by KiCad's DRC and by a new measurement.
- **Impedance** from JLCPCB's impedance calculator for the stack-ups to be ordered:
  hub `JLC06081H-2116` (0.8 mm), mainboard `JLC12121H-2313` (1.2 mm).
- **Manufacturability**: KiCad DRC with the boards' own rules and with JLC's published limits; JLCDFM (inside JLCONE)
  on the candidates' Gerbers.

## 2. Mainboard

### CPU - memory bus (LPDDR4)
- Lengths along the real path are equal inside every group (0.03 - 0.26 mm): confirmed.
- Equal length is not equal delay: lines on the outer layer are about 12 % faster than lines on inner layers.
  Before tuning the delays inside a group differed by 18 - 46 ps and one strobe pair (DQS0_A) had 31.5 ps between
  its halves (one half outer, one half inner).
- After tuning: **all six strobe / clock pairs are within 1.1 ps** between their halves. Data and address lines
  relative to their strobe / clock:

  | Group | Before | After |
  |---|---|---|
  | A byte 0 | 46 ps spread | -2.6 .. +40.8 ps |
  | A byte 1 | 37 ps | -0.2 .. +6.0 ps |
  | A command / address | 33 ps | -25.0 .. +2.7 ps |
  | B byte 0 | 18 ps | -9.5 .. +0.5 ps |
  | B byte 1 | 32 ps | -21.5 .. 0 ps |
  | B command / address | 30 ps | +0.2 .. +30.1 ps |

  What is left has no room for more serpentines. It is inside what LPDDR4 training normally absorbs (per-bit
  de-skew), but it is not a length-matched reference layout.
- Open, not fixable by tuning:
  - **Impedance**: 0.09 mm tracks are about 42 ohm on the inner layers (fine for LPDDR4) but about 61 ohm on the
    bottom layer, where 564 mm of the bus runs. Mixed-impedance lines reflect at every layer change.
  - **The strobe / clock pairs are not coupled pairs** (halves on different layers); they are delay-matched only.
  - ~~Two ground balls of the SoC are unconnected (U1.D2, U1.B6)~~ joined in `fxm_q1` (see the table at the top).
  - 9 % of the bus length runs at the minimum 0.09 mm gap to a neighbour (crosstalk), 52 % at three widths or more.
- Consequence: expect the memory to need bring-up work (reduced DDR frequency first, drive strength / ODT settings
  in the DDR init), and plan a bus re-lay by a layout engineer from the chip vendor's reference before volume.

### Other fast pairs (after tuning)
| Interface | P/N skew before | After |
|---|---|---|
| HDMI data 0 / 1 / 2 | +48 / -3 / +32 ps | within 0.7 ps |
| HDMI clock | +80 ps | 0.8 ps |
| USB 3 host TX / RX | -28 / +1 ps | within 0.5 ps |
| USB 2 pairs | up to 55 ps | 30 ps or less (limit about 100 ps) |

- The pairs are still loosely coupled (halves apart, often on different layers). Impedance of two 0.10 mm halves:
  about 116 ohm differential on the outer layers, about 80 ohm on the inner ones (HDMI wants 100, USB 90).
- HDMI clock path is 163 - 175 mm against 92 mm for the data pairs (about 0.5 ns between pairs; inside HDMI's
  0.2 character-time allowance at 1080p, marginal at 4K).
- Ethernet line pairs were not tuned (isolation barrier; 125 MBd tolerates the present skew).

### Mechanical / assembly
- Fixed in the candidate: the three part collisions (ED1 moved 0.2 mm; ED6 turned across the J2 / J20 gap; C32 moved
  1.6 mm and re-linked) - no part bodies overlap now. Schematic regenerated (old eMMC block gone).
- **Open - blocks ordering: J12 (RJ45, HanRun HR6042S).** The footprint is a reconstruction; its shield pad is cut
  by the board notch (JLCDFM: pad to board edge 0 mm). Needs the manufacturer's drawing; none was found online.
  **Replacement candidate with a published drawing (2026-11-26): HCTL HC-RJ45-055-4, LCSC C3000211** - sunk
  (mid-mount) shielded SMT jack without magnetics (the board has its own transformer), about 0.26 USD, 35,000 in
  stock at LCSC, JLC extended part. From its drawing:
  - body 14.30 wide x 13.35 deep x 11.55 high; it stands 8.85 mm to one side of the board face it is soldered on
    and 2.70 mm to the other (1.5 mm past a 1.2 mm board);
  - 8 pads 0.70 x 3.00 at 1.02 mm pitch (the pitch and x positions of the present J12 pads), two 1.80 mm locating
    holes 11.90 apart, two shield tabs 17.00 apart (pads 2.40 x 4.30 with 1.00 mm holes);
  - board cut-out about 13.6 wide x 9.8 deep from the edge (the present notch: 14.9 x 6.17).
  - Fit: the chassis has about 3 mm above the board and 10 mm below, so the jack goes on the **bottom** face
    (8.85 mm below, 1.5 mm above the top face). It is the most available sunk RJ45 in JLC's library
    (36,111 in stock on 2026-11-28; the next one is unshielded, 13,750).
  - **Decided 2026-11-28: this part, bottom-mounted.** Footprint from the drawing:
    `commander_mainboard/lib/commander.pretty/RJ45_HCTL_HC-RJ45-055-4_Sunk.kicad_mod`. Plan on the board
    (jack front face where the present one is, y 49.1; centre line x 60.0, 0.5 mm left of today):
    - pin order: seen from the top, a bottom-mounted jack has pin 1 on the left, as the present footprint - the
      pairs keep their order towards the transformers (an earlier note here said "mirrored": wrong);
    - pads on the bottom layer at y 60.75 - 63.75 (the transformers' line pins are on the same layer, 3.4 mm
      further in); locating holes 1.8 mm at (54.05 / 65.95, 61.65);
    - outline: the cut-out becomes 13.5 wide (x 53.25 - 66.75) and ends at y 59.35 (today 61.97: 2.6 mm less deep
      into the board); the board beside it grows towards the rear for the shield tabs: right ear up to y 52.5
      (today 55.8), left side up to the HDMI tab's edge (y 50.4);
    - shield tabs at (51.5 / 68.5, 55.0): the right pad ends 0.3 mm from the board edge; the left one comes
      0.2 mm from the micro-HDMI's shell pad (ground) with its pad narrowed on that side - J10 does not move,
      the shield is no longer kept far from ground there (both shells touch the metal case anyway);
    - parts that move: R9 / R17 / R22 / R23 (under the new pads), C400 and R400 (under the left tab);
    - the eight line tracks, the centre-tap and shield links are laid again; four of them change layer once
      (each pair's P / N order differs between jack and transformer, and pair 3-6 straddles pair 4-5).
  - To check before committing: rated 500 VAC withstand (PoE asks 1500 VAC between line and frame).
  - **Done in `fxm_r2`** as planned above, with these details: ear top at y 52.2; C400 and R400 stay (C400's
    shield pad meets the tab pad, same net); C60 moved 0.25 mm left; the right shield tab is joined to the left
    one by copper on an inner layer; the four resistors and their new capacitors sit on the TOP face over the
    jack's pads (x 55.9 / 59.3 / 61.7 / 64.45, y 61.4 - 65.0). Tight spots to look at on the first assembly:
    C60's end is 0.25 mm from the jack's rear-left corner, C400's end 0.3 mm from the jack's left flange (the
    body check lists both as overlaps: it takes the jack as one box). Line pairs: P / N differ by 11 - 33 ps
    (before: up to 108 ps), harmless at 125 MBd. Not yet done: a 3D model of the jack; the generator
    (`gen_pcb.py`) still describes the old jack - a rebuild from the generator would undo this step.
- **Corrected in `fxm_r2` - was: PoE cannot work as drawn: the Bob Smith resistors share one node.** R9 / R17 / R22 / R23 (75 ohm) go
  from the four transformer centre taps (TR0..3_48V, which carry the PoE voltage) to ONE node BS, and BS through
  C60 to the shield. That is a 150 ohm DC path between the powered pairs: a PoE source sees it instead of the
  25 kohm signature and does not switch on (a passive injector would put about 15 W into two small resistors).
  Radxa's circuit has one capacitor per resistor; three of them were removed on 2026-11-15 for lack of room for
  2 kV parts. Correction (in the netlist, schematic and `fxm_r2`): a capacitor 10 nF / 100 V 0402 (C651..C654,
  e.g. Yageo CC0402KRX7R0BB103, LCSC C527014) in series with each resistor, the common node through C60
  (1 nF / 2 kV) to the shield as before.
- Left as they are: 138 dangling track ends and 5 dangling vias (leftovers of the scripted router; some carry
  pour joins, so they are not pruned blindly); via holes at 0.1955 - 0.199 mm from other copper (JLCDFM rounds
  them to its 0.20 mm limit); silkscreen 0.8 mm text / 0.12 mm lines (JLC recommends 1.0 / 0.15).
- No fiducials on any board (JLC adds them on the assembly rails).

## 3. Hub

- USB 3 lanes, P/N skew over the whole lane (hub chip - capacitor - switch - connector), both plug orientations:
  before up to 85 ps (bit time 200 ps); **after: all lanes within +-5.6 ps**. USB 2 pairs 30 ps or less.
- Fixed in the candidate: nine non-plated slots 0.85 -> 1.0 mm (JLC minimum; also in the footprint library),
  162 via holes brought to 0.20 mm from other copper, dangling copper 50 -> 4 specks, a ground via 0.18 mm from a
  connector shell slot removed.
- **Open - USB 3 at 5 Gbit/s is not assured:**
  - **ESD arrays on stubs.** The TPD4E05U06 arrays are not in the signal path; they hang on branches of 9 - 14 mm
    (one of 34.6 mm: SSRX2N of port 4). Stubs of that length notch a 5 Gbit/s signal. Routing the lines through
    the arrays was tried with the project router and fails with the present placement (13 of 64 nets have no
    way): the arrays have to move between connector and switch.
    **Placement trial on port 1 (2026-11-26, copies in `commander_hub/build/`, the candidate is untouched):**
    | Copy | Floorplan | USB 3 lines of the port | Left open |
    |---|---|---|---|
    | `fxh_s10_d` | both arrays on the bottom side under the connector's rear pins, the four RX capacitors right behind them | all 8 through the arrays, **stub 0 mm**; RX connector - array - capacitor 3.3 - 4.9 mm; no clearance / short / hole violation | 3 links (SD-card D1, D3; VBUS switch output); TX2 halves 22 / 39 mm |
    | `fxh_u2_d` | arrays as above, capacitors beside the switch chip | stub 0 mm, RX 15 - 27 mm | 6 links |
    | `fxh_t2_d` | arrays on the top side behind the connector, USB 2 protector and VBUS switch 1.45 mm further back | stub 0 mm on 6 lines | 4 links (two of them USB 3) |

    The in-line placement works for the USB lines; what does not close is the rest: the SD-card bus, the reset line
    and the port's 5 V switch run through the same strip of the bottom layer behind the connector, and the project
    router leaves 3 - 6 of about 80 nets open in each of 13 attempts. Closing them is hand routing (a few links per
    port) or part of the SuperSpeed re-lay; ports 2 - 4 repeat port 1 at 32.45 mm pitch.
    Tools: `tools/si/place.py`, `esd_split.py`, `esd_merge.py`, `clear_under.py`, `pic.py`; `pf_route.py` rip mode
    gained `layers` / `vias` and now saves the pieces it cuts at the box border (they were lost before).
  - **Impedance.** Halves run apart; two 0.10 mm halves are about 130 ohm differential on the outer layers, about
    115 ohm on the inner signal layer. For 90 ohm coupled pairs on the outer layers: 0.136 mm tracks, 0.12 mm gap.
  - A polarity-swap table that removes most P/N crossovers for a coupled re-lay is prepared in
    `tools/gen_usb_netlists.py` (`CP_PAIR_SWAPS=1`), switched off for the present board.
- M.2 card: JLC's 0.8 mm tolerance is +-0.1 mm (M.2: +-0.08); JLC does not bevel fingers on a board this narrow.
- Order the stack-up by name, `JLC06081H-1080` (section 5a; not the `-2116` of the first quotes): JLC's 0.8 mm
  stack-ups differ in dielectric heights.

## 4. Keyboard

- Candidate is clean: 0 DRC violations, 0 unconnected; dangling copper removed; solder-mask margin 0.05 mm (keeps
  mask between the RP2040's pins); 336 hairline silkscreen lines widened.
- JLCDFM: no failure. To know before volume:
  - **162 vias sit in the pads of the 0805 resistors** (as in the proven prototype). Unfilled vias in pads can wick
    solder in reflow; for volume, plug them or move them off the pads.
  - Reference labels are 0.7 mm high (JLC recommends 1.0 mm).

## 5. Notes for any order

- JLCDFM reads KiCad's `-NPTH.drl` as plated: add the remark "NPTH file = non-plated holes".
- Mainboard: `JLC12121H-1080` (section 5a; not the `-2313` of the first quotes), ENIG, via-in-pad epoxy filled and
  capped, impedance control.
- JLCDFM flags pad-to-track gaps under 0.09 mm on the hub and mainboard: those are same-net items (the tool has no
  net names); KiCad's DRC, which has them, reports no different-net clearance violation.

## 5a. Impedance: the stack-up to order (added 2026-11-26)

JLCPCB's impedance calculator, same copper as drawn, different stack-ups:

| Board | Stack-up quoted so far | Stack-up to order | What the present copper becomes |
|---|---|---|---|
| Hub | JLC06081H-2116 (0.83 mm) | **JLC06081H-1080** (0.78 mm; outer prepreg 0.076 mm) | coupled 0.10 / 0.12 mm pairs on the outer layers: **90 ohm** (2116: about 105); a single 0.10 mm track: 52 ohm outer, 58 ohm inner, so halves that run apart are about 104 / 116 ohm (2116: 130 / 115) |
| Mainboard | JLC12121H-2313 (1.15 mm) | **JLC12121H-1080** (1.23 mm; cores 0.10 mm, outer prepreg 0.078 mm) | 0.09 mm memory lines: **46 ohm inner, 55 ohm bottom** (2313: 42 / 61); coupled 0.10 / 0.12 mm pairs: 90 ohm; a 100 ohm HDMI pair would be 0.072 / 0.12 mm |

Physical effect: the hub card is 0.05 mm thinner (0.78 mm, nearer to the M.2 nominal 0.80), the mainboard 0.08 mm
thicker (1.23 mm). Nothing moves on the boards. The net classes (USB 3: 0.10 / 0.12 mm) were right for the 1080
stack-ups all along; the quotes were made on the wrong ones. Section 2 and 3 figures above are for the 2116 / 2313
stack-ups and improve as in this table.
What a stack-up cannot fix: pairs whose halves run apart (hub and mainboard) - that is the re-lay of sections 2 / 3.

## 6. Path to volume

1. Keyboard: prototype now.
2. Hub: prototype for function at USB 2 speed; re-lay the SuperSpeed section (arrays in line, coupled 90 ohm pairs)
   before volume.
3. Mainboard: J12 is settled (`fxm_r2`); copy the candidate over the project board, rebuild the order package,
   prototype; bring up memory at reduced speed;
   re-lay the memory bus and the fast pairs with a layout engineer (reference layout) before volume.
4. After a working prototype: signal measurements (USB 3 eye, HDMI, memory margin test), thermal and EMC tests,
   then a pilot run before 1,000.
