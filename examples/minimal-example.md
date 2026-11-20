# Minimal example (real output of the tool on FICTIONAL papers)

`papers/*.md` are four invented papers written for this example: their findings, numbers, DOIs and the dataset name are not real. Everything below is the output of the commands (long lines shortened with `...`). `example_output/` holds the files `export` wrote. Nothing here is a result of a platform case.

## Paper A: `paper_a_cnn_cracks`
```bash
python3 scripts/kgb.py prepare papers/paper_a_cnn_cracks.md --work Wa
python3 scripts/kgb.py ingest Wa kg_paper_a.txt
python3 scripts/kgb.py add Wa --graph G
```
```text
{"ok": true, "work": "W/paper_a_cnn_cracks", "file": "paper_a_cnn_cracks.md", "format": "md", "lang": "en", "pages": null, "units": 7, "citable_units": 6, "sections": 5, "words": 96, "references_parsed": 1, "abbreviations": 1, "parser_status": null, "source_found": {"doi": "10.9999/jice.2023.011", "title": "Crack Detection in Co
abbreviations defined in the paper: CNN = Convolutional Neural Network
Next: `outline`, `candidates`, `atoms W <anchors>` (decomposition hints), write entities and edges, `ingest`, then `add W --graph G`.

stored 7 entities (ok 7 | warn 0 | ERROR 0), 7 edges (ok 7 | warn 0 | ERROR 0) | accepted in total: 7 entities, 7 edges
edge ids: X1 X2 X3 X4 X5 X6 X7   (* = failing; resubmit with id=<id>)

paper Pbbfba05c Crack Detection in Concrete with Convolutional Neural Networks
nodes: 7 new, 0 merged into existing | edges: 7 new, 0 extended with more evidence | skipped: 0
```

## Paper B: `paper_b_edge_devices`
```bash
python3 scripts/kgb.py prepare papers/paper_b_edge_devices.md --work Wb
python3 scripts/kgb.py ingest Wb kg_paper_b.txt
python3 scripts/kgb.py add Wb --graph G
```
```text
{"ok": true, "work": "W/paper_b_edge_devices", "file": "paper_b_edge_devices.md", "format": "md", "lang": "en", "pages": null, "units": 6, "citable_units": 5, "sections": 4, "words": 81, "references_parsed": 1, "abbreviations": 0, "parser_status": null, "source_found": {"doi": "10.9999/jies.2024.027", "title": "Low-Light Crack D
Next: `outline`, `candidates`, `atoms W <anchors>` (decomposition hints), write entities and edges, `ingest`, then `add W --graph G`.

stored 9 entities (ok 9 | warn 0 | ERROR 0), 4 edges (ok 4 | warn 0 | ERROR 0) | accepted in total: 9 entities, 4 edges
edge ids: X1 X2 X3 X4   (* = failing; resubmit with id=<id>)

paper P18f95842 Low-Light Crack Detection on Edge Devices
nodes: 4 new, 5 merged into existing | edges: 4 new, 0 extended with more evidence | skipped: 0
  MERGED 'CNN' -> N376eed59 'Convolutional Neural Network' [acronym_defined_elsewhere] 'CNN' known as an alias / abbreviation of 'Convolutional Neural Network'
  MERGED 'ConcreteCracks 5k' -> Nce746fe0 'ConcreteCracks-5k' [exact_normalized] 'ConcreteCracks 5k' = 'ConcreteCracks-5k' after normalising case / hyphens / plurals (surface differs)
  MERGED 'convolutional neural networks' -> N376eed59 'Convolutional Neural Network' [exact_normalized] 'convolutional neural networks' = 'Convolutional Neural Network' after normalising case / hyphens / plurals (surface differs)
  MERGED 'F1' -> Nb746875b 'F1' [exact_normalized] 'F1' = 'F1' after normalising case / hyphens / plurals
  MERGED 'Otsu thresholding' -> Ne4bc1182 'Otsu thresholding' [exact_normalized] 'Otsu thresholding' = 'Otsu thresholding' after normalising case / hyphens / plurals
  FLAG acronym_unverified_here: 'CNN' is merged into 'Convolutional Neural Network' because Pbbfba05c defines it as 'Convolutional Neural Network'; this paper does not define the acronym: check that it means the same here
  CONFLICT reversed_comparison: Convolutional Neural Network -outperforms-> Otsu thresholding versus Otsu thresholding -outperforms-> Convolutional Neural Network; conditions differ: ConcreteCracks 5k; under low light; by 0.08 F1 | ConcreteCracks-5k; b
```

## Paper C: `paper_c_news`
```bash
python3 scripts/kgb.py prepare papers/paper_c_news.md --work Wc
python3 scripts/kgb.py ingest Wc kg_paper_c.txt
python3 scripts/kgb.py add Wc --graph G
```
```text
{"ok": true, "work": "W/paper_c_news", "file": "paper_c_news.md", "format": "md", "lang": "en", "pages": null, "units": 4, "citable_units": 4, "sections": 2, "words": 52, "references_parsed": 0, "abbreviations": 1, "parser_status": null, "source_found": {"doi": "10.9999/jims.2022.003", "title": "Television Coverage of Infrastruc
abbreviations defined in the paper: CNN = Cable News Network
Next: `outline`, `candidates`, `atoms W <anchors>` (decomposition hints), write entities and edges, `ingest`, then `add W --graph G`.

stored 2 entities (ok 0 | warn 2 | ERROR 0), 1 edges (ok 0 | warn 1 | ERROR 0) | accepted in total: 2 entities, 1 edges
edge ids: X1   (* = failing; resubmit with id=<id>)

paper P2150be6a Television Coverage of Infrastructure Failures
nodes: 2 new, 0 merged into existing | edges: 1 new, 0 extended with more evidence | skipped: 0
  FLAG homonym: 'CNN' also names 1 node(s) of another type (Method): kept apart
```

## Paper D: `paper_d_followup`
```bash
python3 scripts/kgb.py prepare papers/paper_d_followup.md --work Wd
python3 scripts/kgb.py ingest Wd kg_paper_d.txt
python3 scripts/kgb.py add Wd --graph G
```
```text
{"ok": true, "work": "W/paper_d_followup", "file": "paper_d_followup.md", "format": "md", "lang": "en", "pages": null, "units": 4, "citable_units": 4, "sections": 2, "words": 65, "references_parsed": 0, "abbreviations": 1, "parser_status": null, "source_found": {"doi": "10.9999/jice.2025.019", "title": "Crack Detection Revisited
abbreviations defined in the paper: CNN = Convolutional Neural Network
Next: `outline`, `candidates`, `atoms W <anchors>` (decomposition hints), write entities and edges, `ingest`, then `add W --graph G`.

stored 4 entities (ok 4 | warn 0 | ERROR 0), 2 edges (ok 2 | warn 0 | ERROR 0) | accepted in total: 4 entities, 2 edges
edge ids: X1 X2   (* = failing; resubmit with id=<id>)

paper P345b6c52 Crack Detection Revisited: A Follow-up Evaluation
nodes: 0 new, 4 merged into existing | edges: 1 new, 1 extended with more evidence | skipped: 0
  MERGED 'bridge decks' -> Nb4ba62bb 'bridge decks' [exact_normalized] 'bridge decks' = 'bridge decks' after normalising case / hyphens / plurals
  MERGED 'ConcreteCracks-5k' -> Nce746fe0 'ConcreteCracks-5k' [exact_normalized] 'ConcreteCracks-5k' = 'ConcreteCracks-5k' after normalising case / hyphens / plurals
  MERGED 'Convolutional Neural Network' -> N376eed59 'Convolutional Neural Network' [exact_normalized] 'Convolutional Neural Network' = 'Convolutional Neural Network' after normalising case / hyphens / plurals
  MERGED 'Otsu thresholding' -> Ne4bc1182 'Otsu thresholding' [exact_normalized] 'Otsu thresholding' = 'Otsu thresholding' after normalising case / hyphens / plurals
  CONFLICT reversed_comparison: Convolutional Neural Network -outperforms-> Otsu thresholding versus Otsu thresholding -outperforms-> Convolutional Neural Network; conditions differ: ConcreteCracks 5k; under low light; by 0.08 F1 | ConcreteCracks-5k; b
```

## Alignment review
```bash
python3 scripts/kgb.py align G
```
```text
graph W/G: 13 nodes, 13 edges, 4 papers

MERGE CANDIDATES (similar, NOT merged: 0)

MERGED ACROSS PAPERS (5 nodes occur in more than one paper)
  Nb4ba62bb 'bridge decks' [Material] aliases: - | papers Pbbfba05c,P345b6c52
  Nce746fe0 'ConcreteCracks-5k' [Dataset] aliases: - | papers Pbbfba05c,P18f95842,P345b6c52
  N376eed59 'Convolutional Neural Network' [Method] aliases: CNN | papers Pbbfba05c,P18f95842,P345b6c52
  Nb746875b 'F1' [Metric] aliases: - | papers Pbbfba05c,P18f95842
  Ne4bc1182 'Otsu thresholding' [Method] aliases: - | papers Pbbfba05c,P18f95842,P345b6c52

HOMONYMS / SAME NAME KEPT APART
  'cnn': N376eed59 'Convolutional Neural Network' Method (Pbbfba05c,P18f95842,P345b6c52); N69ada8f2 'CNN' Organization (P2150be6a)

DECISIONS: 0 manual merge(s), 0 keep-separate; redirects: 0
CONFLICTS (1)
  reversed_comparison: Convolutional Neural Network -outperforms-> Otsu thresholding versus Otsu thresholding -outperforms-> Convolutional Neural Network; conditions differ: ConcreteCracks 5k; under low light; by 0.08 F1 | ConcreteCracks-5k; b
```

## Query 1: Which methods outperform Otsu thresholding, and is that settled? (edges + conflict)
```bash
python3 scripts/kgb.py query G edges --rel outperforms --o 'Otsu thresholding'
```
```text
### Query: edges rel=outperforms s=None o=Otsu thresholding
status: **answered**
- `Xee104d3a19` **Convolutional Neural Network** -outperforms-> **Otsu thresholding** [strong]  conditions: ConcreteCracks-5k; by 0.10 F1; in daylight | ConcreteCracks-5k; by 0.12 F1; daylight images
    - Pbbfba05c (Crack Detection in Concrete with Convolutional Neural Networks, Abstract): "The CNN reaches an F1 score of 0.91 ||| It outperforms Otsu thresholding on ConcreteCracks-5k by 0.12 F1"
    - P345b6c52 (Crack Detection Revisited: A Follow-up Evaluation, Abstract): "The CNN outperforms Otsu thresholding on the ConcreteCracks-5k dataset by 0.10 F1 in daylight"
undetermined:
- Convolutional Neural Network -outperforms-> Otsu thresholding: conflicting edge in the graph: Convolutional Neural Network -outperforms-> Otsu thresholding versus Otsu thresholding -outperforms-> Convolutional Neural Network; conditions differ: ConcreteCracks 5k; under low light; by 0.08 F1 | ; ho
```

## Query 2: What is known about CNN? (ambiguous name: two nodes)
```bash
python3 scripts/kgb.py query G node CNN
```
```text
### Query: node CNN
status: **answered** - ambiguous name: 2 nodes (N376eed59 Method; N69ada8f2 Organization)
- node `N376eed59` **Convolutional Neural Network** (Method) aliases: CNN; papers: Pbbfba05c, P18f95842, P345b6c52
- node `N69ada8f2` **CNN** (Organization) aliases: Cable News Network; papers: P2150be6a
- `X6e4ee1fc4f` **Convolutional Neural Network** -evaluated_on-> **ConcreteCracks-5k** [strong]
    - Pbbfba05c (Crack Detection in Concrete with Convolutional Neural Networks, Abstract): "The CNN reaches an F1 score of 0.91 on the ConcreteCracks-5k dataset"
- `Xe728fbdfea` **Convolutional Neural Network** -measured_by-> **F1** [strong]  conditions: F1 0.91 on ConcreteCracks-5k
    - Pbbfba05c (Crack Detection in Concrete with Convolutional Neural Networks, Abstract): "The CNN reaches an F1 score of 0.91"
- `Xee104d3a19` **Convolutional Neural Network** -outperforms-> **Otsu thresholding** [strong]  conditions: ConcreteCracks-5k; by 0.10 F1; in daylight | ConcreteCracks-5k; by 0.12 F1; daylight images
    - Pbbfba05c (Crack Detection in Concrete with Convolutional Neural Networks, Abstract): "The CNN reaches an F1 score of 0.91 ||| It outperforms Otsu thresholding on ConcreteCracks-5k by 0.12 F1"
    - P345b6c52 (Crack Detection Revisited: A Follow-up Evaluation, Abstract): "The CNN outperforms Otsu thresholding on the ConcreteCracks-5k dataset by 0.10 F1 in daylight"
- `X4085763de1` **Convolutional Neural Network** -trained_on-> **ConcreteCracks-5k** [strong]
    - Pbbfba05c (Crack Detection in Concrete with Convolutional Neural Networks, Methods): "We trained the CNN on the ConcreteCracks-5k dataset"
- `Xcafd25c0f1` **Convolutional Neural Network** -applies_to-> **crack detection** [strong]
    - Pbbfba05c (Crack Detection in Concrete with Convolutional Neural Networks, Abstract): "We propose a Convolutional Neural Network (CNN) for crack detection in concrete surfaces"
- `X31622aecfd` **Convolutional Neural Network** -applies_to-> **bridge decks** [moderate]
    - Pbbfba05c (Crack Detection in Concrete with Convolutional Neural Networks, Discussion): "The CNN may generalise to bridge decks"
- `Xdb0c1e43d1` **Otsu thresholding** -outperforms-> **Convolutional Neural Network** [strong]  conditions: ConcreteCracks 5k; under low light; by 0.08 F1
    - P18f95842 (Low-Light Crack Detection on Edge Devices, Abstract): "Otsu thresholding outperforms the CNN on the ConcreteCracks 5k dataset under low light by 0.08 F1"
- `X5d96786f5a` **Convolutional Neural Network** -requires-> **labelled images** [strong]
    - P18f95842 (Low-Light Crack Detection on Edge Devices, Methods): "The CNN requires labelled images"
- `X28e9e02d6e` **CNN** -outperforms-> **other network** [strong]  conditions: number of failures reported; in the authors' sample
    - P2150be6a (Television Coverage of Infrastructure Failures, Abstract): "CNN reported more failures than any other network in our sample"
- `Xc5ad47a2c8` **Convolutional Neural Network** -evaluated_on-> **bridge decks** [strong]  conditions: F1 0.84
    - P345b6c52 (Crack Detection Revisited: A Follow-up Evaluation, Abstract): "We also evaluate the CNN on bridge decks"
undetermined:
- Convolutional Neural Network -outperforms-> Otsu thresholding: conflicting edge in the graph: Convolutional Neural Network -outperforms-> Otsu thresholding versus Otsu thresholding -outperforms-> Convolutional Neural Network; conditions differ: ConcreteCracks 5k; under low light; by 0.08 F1 | ; ho
- Otsu thresholding -outperforms-> Convolutional Neural Network: conflicting edge in the graph: Convolutional Neural Network -outperforms-> Otsu thresholding versus Otsu thresholding -outperforms-> Convolutional Neural Network; conditions differ: ConcreteCracks 5k; under low light; by 0.08 F1 |
```

## Query 3: How are the Jetson-X board and Convolutional Neural Network connected?
```bash
python3 scripts/kgb.py query G path 'Jetson-X board' 'ConcreteCracks-5k' --max-len 4
```
```text
### Query: path Jetson-X board -> ConcreteCracks-5k (<= 4 hops)
status: **no_result** - no path of <= 4 hops between the nodes in this graph (strength >= speculative): the link is undetermined, not refuted
```

## Query 4: Where does the claim about the dataset's author come from? (provenance + strength)
```bash
python3 scripts/kgb.py query G edges --rel proposed_by
```
```text
### Query: edges rel=proposed_by s=None o=None
status: **answered**
- `Xa1de554550` **ConcreteCracks-5k** -proposed_by-> **Adeyemi** [weak]
    - Pbbfba05c (Crack Detection in Concrete with Convolutional Neural Networks, Methods): "which was introduced by Adeyemi and Moreau [1]"
undetermined:
- ConcreteCracks-5k -proposed_by-> Adeyemi: strength=weak (reported by the authors from cited work)
```

## Query 5: What is undetermined?
```bash
python3 scripts/kgb.py query G undetermined
```
```text
### Query: undetermined
status: **answered** - 3 edge(s) are weak, speculative, conflicting or condition-dependent; 0 merge candidate(s) await a decision
undetermined:
- Convolutional Neural Network -outperforms-> Otsu thresholding: conflicting edge in the graph: Convolutional Neural Network -outperforms-> Otsu thresholding versus Otsu thresholding -outperforms-> Convolutional Neural Network; conditions differ: ConcreteCracks 5k; under low light; by 0.08 F1 | ; ho
- ConcreteCracks-5k -proposed_by-> Adeyemi: strength=weak (reported by the authors from cited work)
- Otsu thresholding -outperforms-> Convolutional Neural Network: conflicting edge in the graph: Convolutional Neural Network -outperforms-> Otsu thresholding versus Otsu thresholding -outperforms-> Convolutional Neural Network; conditions differ: ConcreteCracks 5k; under low light; by 0.08 F1 |
```

## Export and integrity check
```bash
python3 scripts/kgb.py export G --out example_output
python3 scripts/kgb.py validate G
```
```text
{"written": "example_output", "status": "success", "papers": 4, "nodes": 13, "edges": 13, "queries": 5, "integrity_ok": true, "candidates": 0, "conflicts": 1, "unfilled_contract_fields": [], "contract_found": false}
{"ok": true, "nodes": 13, "edges": 13, "papers": 4, "errors": [], "warnings": []}
```

## Mermaid sub-graph of the strongest edges (`example_output/graph.mmd`)
```mermaid
flowchart LR
  n0["Convolutional Neural Network<br/><i>Method</i>"]
  n1["Otsu thresholding<br/><i>Method</i>"]
  n2["ConcreteCracks-5k<br/><i>Dataset</i>"]
  n3["F1<br/><i>Metric</i>"]
  n4["crack detection<br/><i>Task</i>"]
  n5["quantised CNN<br/><i>Method</i>"]
  n6["Jetson-X board<br/><i>Tool</i>"]
  n7["labelled images<br/><i>Material</i>"]
  n8["training data<br/><i>Material</i>"]
  n9["CNN<br/><i>Organization</i>"]
  n10["other network<br/><i>Organization</i>"]
  n11["bridge decks<br/><i>Material</i>"]
  n12["Adeyemi<br/><i>Researcher</i>"]
  n0 -->|"outperforms [strong]"| n1
  n0 -->|"evaluated_on [strong]"| n2
  n0 -->|"measured_by [strong]"| n3
  n0 -->|"trained_on [strong]"| n2
  n0 -->|"applies_to [strong]"| n4
  n1 -->|"outperforms [strong]"| n0
  n5 -->|"evaluated_on [strong]"| n6
  n0 -->|"requires [strong]"| n7
  n1 -->|"NOT requires [strong]"| n8
  n9 -->|"outperforms [strong]"| n10
  n0 -->|"evaluated_on [strong]"| n11
  n0 -->|"applies_to [moderate]"| n11
  n2 -.->|"proposed_by [weak]"| n12
```
