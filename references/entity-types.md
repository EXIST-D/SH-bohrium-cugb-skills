# Entity types

An entity is a thing **the paper itself names**. Its surface form must occur in the paper's text (not only in references / acknowledgements); concepts supplied from common knowledge are rejected.

| type | what it is |
|---|---|
| `Researcher` | a person named as author, inventor or proposer |
| `Organization` | lab, company, consortium, institution, collaboration |
| `Method` | algorithm, model, architecture, technique, protocol, theory, experimental procedure |
| `Tool` | software, library, instrument, apparatus, platform |
| `Task` | problem or task a method addresses (translation, classification, parsing, detection ...) |
| `Dataset` | named corpus, benchmark, cohort, sample collection, data release |
| `Material` | substance, compound, sample, organism, specimen, object studied |
| `Metric` | measure used to assess (accuracy, F1, BLEU, error rate, p-value, yield ...) |
| `Result` | a measured outcome or finding stated by the paper (with its numbers / direction) |
| `Conclusion` | what the authors conclude or claim from results |
| `Concept` | any other scientific term or phenomenon that the paper itself names |

If a type is not declared, it is guessed from cue words in the name (Metric: accuracy, F1, BLEU ...; Dataset: dataset, corpus, benchmark ...; Task: translation, classification ...; Method: model, network, algorithm ...;
Tool: software, instrument ...; Material: alloy, protein, cells ...; Researcher: personal-name shape; else Concept) and reported as `guessed from the name`: declare the type with `=== entity` when it matters.

Researchers are entities only when the paper names them (an author line, "et al.", "introduced by X"). Authorship of the paper itself is source metadata (`meta`), not an edge.
