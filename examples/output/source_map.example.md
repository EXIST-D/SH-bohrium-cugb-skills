# Source map

Every drawn entity, relation, mark and claim with the source text it was drawn from.

- **node wnx7  [protein] 'Wnx7'**
  - `E002.1` (p.1): The ligand Wnx7 is secreted into the extracellular space and binds the membrane receptor Frzl2.
- **node frzl2  [protein] 'Frzl2'**
  - `E002.1` (p.1): The ligand Wnx7 is secreted into the extracellular space and binds the membrane receptor Frzl2.
- **node dvlx  [protein] 'Dvlx'**
  - `E002.2` (p.1): Binding of Wnx7 to Frzl2 activates the cytoplasmic adaptor Dvlx.
- **node axn  [complex] 'Axn-GSK'**
  - `E003.1` (p.1): Active Dvlx inhibits the destruction complex Axn-GSK.
- **node bcat1  [protein] 'Bcat1'**
  - `E003.2` (p.1): Because the destruction complex is inhibited, the transcription factor Bcat1 is no longer phosphorylated and accumulates in the cytoplasm.
- **node tcf9  [protein] 'Tcf9'**
  - `E004.1` (p.1): Accumulated Bcat1 translocates into the nucleus, where it binds the transcription factor Tcf9 and activates the target gene MYCX.
- **node mycx  [gene] 'MYCX'**
  - `E004.1` (p.1): Accumulated Bcat1 translocates into the nucleus, where it binds the transcription factor Tcf9 and activates the target gene MYCX.
- **node dkkn1  [protein] 'Dkkn1'**
  - `E004.2` (p.1): Expression of the inhibitor Dkkn1 is induced by Bcat1-Tcf9 and Dkkn1 blocks Frzl2 at the membrane, closing a negative feedback loop.
- **edge e1  wnx7 -binds-> frzl2**
  - `E002.1` (p.1): The ligand Wnx7 is secreted into the extracellular space and binds the membrane receptor Frzl2.
- **edge e2  frzl2 -activates-> dvlx**
  - `E002.2` (p.1): Binding of Wnx7 to Frzl2 activates the cytoplasmic adaptor Dvlx.
- **edge e3  dvlx -inhibits-> axn**
  - `E003.1` (p.1): Active Dvlx inhibits the destruction complex Axn-GSK.
- **edge e4  axn -inhibits-> bcat1**
  - `E003.2` (p.1): Because the destruction complex is inhibited, the transcription factor Bcat1 is no longer phosphorylated and accumulates in the cytoplasm.
- **edge e5  bcat1 -binds-> tcf9**
  - `E004.1` (p.1): Accumulated Bcat1 translocates into the nucleus, where it binds the transcription factor Tcf9 and activates the target gene MYCX.
- **edge e6  tcf9 -activates-> mycx**
  - `E004.1` (p.1): Accumulated Bcat1 translocates into the nucleus, where it binds the transcription factor Tcf9 and activates the target gene MYCX.
- **edge e7  tcf9 -activates-> dkkn1**  FLAGS: warn UPSTREAM_BELOW
  - `E004.2` (p.1): Expression of the inhibitor Dkkn1 is induced by Bcat1-Tcf9 and Dkkn1 blocks Frzl2 at the membrane, closing a negative feedback loop.
- **edge e8  dkkn1 -inhibits-> frzl2**
  - `E004.2` (p.1): Expression of the inhibitor Dkkn1 is induced by Bcat1-Tcf9 and Dkkn1 blocks Frzl2 at the membrane, closing a negative feedback loop.
- **group extra**
- **group mem**
- **group cyto**
- **group nuc**
