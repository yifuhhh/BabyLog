# BabyLog v3 — Hardware Design Files

Hardware-only release for the next board revision, based on the ZECTRIX NOTE4 development kit (PCB V1.0).

- **`Schematics/`** — editable EasyEDA Pro and KiCad schematics, PDF drawings, and ERC results
- **`BOM/`** — bill of materials: 168-item CSV list and a 6-sheet Excel workbook (summary, full detail, resistor/capacitor value derivation, merged purchasing list, peripherals, GPIO mapping). `BOM/README.md` documents the component-value derivations and pre-fabrication verification items.

### Editable schematic

Open [BabyLog-v3.epro2](Schematics/BabyLog-v3.epro2) in EasyEDA Pro. The [two-sheet PDF](Schematics/BabyLog-v3.pdf) is a vector rendering of that project. The Power and Function modules sheets include per-module component values. Each device retains its recommended value, assembly status, sourcing information where available, and the confidence recorded in the v3 BOM.

The redrawing follows the ZECTRIX NOTE4 V1.0 reference. AC0 is a two-terminal PCB antenna between NFC LA and LB. Its resonant capacitor C66 requires tuning, and R30 retains both screen-dependent candidate values. The revised design binds 159 of the 168 references to 24 footprints. Nine references are on hold pending package or layout information.

The [self-contained KiCad project](Schematics/BabyLog-v3-KiCad.zip) passes default ERC in KiCad 9.0.8 and 10.99.0. Extract the complete archive and open `BabyLog-v3.kicad_pro`. All 113 nets match the reference. See the [verification report](Schematics/DRC/README.md) for the sourcing changes, remaining layout holds, and limitations of a fresh EasyEDA-to-KiCad import.
