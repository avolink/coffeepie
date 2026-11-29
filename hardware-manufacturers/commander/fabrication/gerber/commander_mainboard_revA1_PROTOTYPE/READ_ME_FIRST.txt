commander_mainboard revA1 - PROTOTYPE PACKAGE (first build, to bring the design up) - NOT RELEASED FOR VOLUME

State
  every connection is made (KiCad: 0 unconnected); design-rule check on the board as saved: 356 remarks
  (courtyards, dangling track ends, silkscreen - no copper or hole clearance among them).
  What was checked, how, and what is known to be open: pcb/PRODUCTION_READINESS.md

Board
  layers            12, 1.2 mm, FR-4
  outline           a column, about 30.0 x 148.3 mm (rounded corners), milled, with a small tab under
                    the M.2 socket; one RJ45 notch
  copper            F.Cu sig / In1 GND / In2 sig / In3 power / In4 power / In5 sig / In6 GND / In7 sig / In8 GND /
                    In9 power / In10 GND / B.Cu sig
  stack-up          ORDER BY NAME: JLC12121H-1080 (12 layers, 1.2 mm class), impedance control - the track widths were drawn for it
  features          smallest track / gap 0.09 / 0.09 mm, smallest via 0.25 mm pad / 0.15 mm hole,
                    ENIG, via-in-pad filled with epoxy and capped (under the 0.4 mm-pitch BGA)
  holes             the *-NPTH.drl file holds NON-plated holes (some viewers show them as plated)
Assembly
  parts placed      435 on 146 BOM lines, both sides (282 top, 191 bottom) - including DNP positions in the CPL
  finest packages   FCCSP-565 with 0.40 mm ball pitch, BGA-200 (0.65 x 0.8 mm), BGA-153 (0.5 mm), QFN 0.35 mm
  part numbers      LCSC numbers are given where one was chosen; passives are values and packages only
Files
  *.gbr / *.g*      copper, solder mask, paste, silkscreen, outline
  *.drl             plated and non-plated holes, millimetres, absolute origin
  ../../bom/commander_mainboard_revA1_bom_jlc.csv          parts list
  ../../position/commander_mainboard_revA1_cpl_jlc.csv     placement (rotations follow KiCad; JLCPCB will want some corrected)

Known risks of this first build
  - the memory bus (RK3566 to LPDDR4) is not the chip vendor's reference layout: equal lengths, strobe / clock
    pairs matched to about 1 ps, but delay spreads of up to 45 ps inside a group - bring the memory up at reduced
    speed first
  - the copy of the reference schematic has not been reviewed by a second person
  - the Ethernet head keeps 2.0 mm between line side and everything else (checked by script, copper to copper on
    every layer); the RJ45 (HCTL HC-RJ45-055-4) is on the BOTTOM face in a board cut-out
  - routed by script, not reviewed by a layout engineer
