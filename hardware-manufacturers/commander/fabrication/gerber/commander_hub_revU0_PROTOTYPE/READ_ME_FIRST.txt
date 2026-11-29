commander_hub revU0 - PROTOTYPE PACKAGE (first build, to bring the design up) - NOT RELEASED FOR VOLUME

State
  every connection is made (KiCad: 0 unconnected); design-rule check on the board as saved: 6 remarks
  (courtyards, dangling track ends, silkscreen - no copper or hole clearance among them).
  What was checked, how, and what is known to be open: pcb/PRODUCTION_READINESS.md

Board
  layers            6, 0.8 mm, FR-4
  outline           a strip, 300.7 x 21.7 mm, plus an M.2 card tongue (19.85 mm wide, 4 mm long, Key M
                    notch) on its left end; milled
  copper            F.Cu sig / In1 GND / In2 sig / In3 power / In4 GND / B.Cu sig
  stack-up          ORDER BY NAME: JLC06081H-1080 (6 layers, 0.8 mm class), impedance control - the track widths were drawn for it
  features          smallest track / gap 0.09 / 0.09 mm, smallest via 0.25 mm pad / 0.15 mm hole,
                    ENIG
  holes             the *-NPTH.drl file holds NON-plated holes (some viewers show them as plated)
  card edge         M.2 Key M gold fingers on the left end: ENIG (hard gold if offered), fingers bevelled
                    20 deg, no copper or solder mask in the key notch - the card plugs into an M.2 socket
Assembly
  parts placed      217 on 38 BOM lines, both sides (136 top, 83 bottom) - including DNP positions in the CPL
  finest packages   USB5744 / USB2517 QFN (0.4 / 0.5 mm), 0.5 mm-pitch Type-C muxes, nine USB-C receptacles
  part numbers      LCSC numbers are given where one was chosen; passives are values and packages only
Files
  *.gbr / *.g*      copper, solder mask, paste, silkscreen, outline
  *.drl             plated and non-plated holes, millimetres, absolute origin
  ../../bom/commander_hub_revU0_bom_jlc.csv          parts list
  ../../position/commander_hub_revU0_cpl_jlc.csv     placement (rotations follow KiCad; JLCPCB will want some corrected)

Known risks of this first build
  - USB 3 speed is not assured: the ESD arrays hang on side branches of the SuperSpeed lines and the pairs'
    halves run apart; USB 2 and everything else is expected to work
  - routed by script, not reviewed by a layout engineer
