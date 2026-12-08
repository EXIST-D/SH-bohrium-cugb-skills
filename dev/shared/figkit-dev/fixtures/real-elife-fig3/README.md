Real-paper test for p2-01 (relationship schematic behind a named figure).
Source: eLife article 46831 (CC BY), available from https://elifesciences.org/articles/46831. This fixture contains the figure work order and synthetic source text. Download the article PDF separately and copy it into an input folder with case.json and
artifacts/figure-workorder.json {"workorder":"editable_relationship_schematic","figure":"figure03"}).
Flow used: prepare -> cites 3 -> read E031 E035 E039 -> spec < spec.txt (the last 3 lines were a second call fixing a label the verifier refused) -> make.
Result on 2026-11-30: 7 nodes, 8 relations, 0 errors after the alias fix; parallel groups Cerebellum / Cerebrum side by side.
