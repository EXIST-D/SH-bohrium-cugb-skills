# Source map

Every drawn entity, relation, mark and claim with the source text it was drawn from.

- **node wnx7  [protein] 'Wnx7'**
  - `E002.1` (p.1): The ligand Wnx7 is secreted into the extracellular space and binds the membrane receptor Frzl2.
- **node frzl2  [protein] 'Frzl2'**
  - `E002.1` (p.1): The ligand Wnx7 is secreted into the extracellular space and binds the membrane receptor Frzl2.
- **node dvlx  [protein] 'Dvlx'**
  - `E002.2` (p.1): Binding of Wnx7 to Frzl2 activates the cytoplasmic adaptor Dvlx.
- **edge e1  wnx7 -binds-> frzl2**
  - `E002.1` (p.1): The ligand Wnx7 is secreted into the extracellular space and binds the membrane receptor Frzl2.
- **edge e2  frzl2 -activates-> dvlx**
  - `E002.2` (p.1): Binding of Wnx7 to Frzl2 activates the cytoplasmic adaptor Dvlx.
- **mark mark-c1-0-0  A549 / Vehicle = 100 % +- 4.1 (sd)**
  - cells: D:viability#r1cViability
- **mark mark-c1-0-1  A549 / Drug Q1 = 82 % +- 5.2 (sd)**
  - cells: D:viability#r2cViability
- **mark mark-c1-0-2  A549 / Drug Q2 = 47 % +- 6.0 (sd)**
  - cells: D:viability#r3cViability
- **mark mark-c1-0-3  A549 / Drug Q3 = 21 % +- 3.3 (sd)**
  - cells: D:viability#r4cViability
- **mark mark-c1-1-0  HeLa / Vehicle = 100 % +- 3.8 (sd)**
  - cells: D:viability#r5cViability
- **mark mark-c1-1-1  HeLa / Drug Q1 = 90 % +- 4.4 (sd)**
  - cells: D:viability#r6cViability
- **mark mark-c1-1-2  HeLa / Drug Q2 = 63 % +- 5.1 (sd)**
  - cells: D:viability#r7cViability
- **mark mark-c1-1-3  HeLa / Drug Q3 = 35 % +- 4.9 (sd)**
  - cells: D:viability#r8cViability
- **claim Wnx7 binds the membrane receptor Frzl2 a**
  - `E002.1` (p.1): The ligand Wnx7 is secreted into the extracellular space and binds the membrane receptor Frzl2.
  - `E002.2` (p.1): Binding of Wnx7 to Frzl2 activates the cytoplasmic adaptor Dvlx.
- **claim Dvlx inhibits the destruction complex Ax**
  - `E003.1` (p.1): Active Dvlx inhibits the destruction complex Axn-GSK.
  - `E003.2` (p.1): Because the destruction complex is inhibited, the transcription factor Bcat1 is no longer phosphorylated and accumulates in the cytoplasm.
- **claim Bcat1 enters the nucleus and activates M**
  - `E004.1` (p.1): Accumulated Bcat1 translocates into the nucleus, where it binds the transcription factor Tcf9 and activates the target gene MYCX.
- **claim 47**
  - `D:viability#r3cViability` (p.None): 47
