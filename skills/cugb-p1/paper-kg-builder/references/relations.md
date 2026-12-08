# Relation vocabulary (`p:`)

Each relation has a direction (subject acts on / is better than / uses the object), a definition and, where useful, a type signature (allowed entity types of subject and object; a mismatch is a warning `type_signature`, never a veto).
A `closeMatch` to the OBO Relation Ontology is given only where one is close in meaning; each id was looked up in the EBI OLS service on 2026-11-20 and its label is recorded. `closeMatch` is not `exactMatch`.

| term | reads as | directional | definition | subject types -> object types | closeMatch |
|---|---|---|---|---|---|
| `increases` | subject increases object | yes | subject raises the level / rate / amount / frequency of the object | - | obo:RO_0002213 (positively regulates) |
| `decreases` | subject decreases object | yes | subject lowers the level / rate / amount / frequency of the object | - | obo:RO_0002212 (negatively regulates) |
| `activates` | subject activates object | yes | subject switches on or triggers the object (pathway, enzyme, process) | - | obo:RO_0002213 (positively regulates) |
| `inhibits` | subject inhibits object | yes | subject blocks or switches off the object | - | obo:RO_0002212 (negatively regulates) |
| `regulates` | subject regulates object | yes | subject controls the object without a stated direction of effect | - | obo:RO_0002211 (regulates) |
| `causes` | subject causes object | yes | subject brings about the object (a causal claim, not a mere association) | - | obo:RO_0002410 (causally related to) |
| `prevents` | subject prevents object | yes | subject stops the object from occurring | - | - |
| `treats` | subject treats object | yes | subject (drug, intervention) is used to treat or ameliorate the object (condition) | - | obo:RO_0002606 (is substance that treats) |
| `associated_with` | subject is associated with object | no | subject and object co-occur / covary; no direction or causation claimed | - | obo:RO_0002610 (correlated with) |
| `interacts_with` | subject interacts with object | no | subject and object physically or functionally interact | - | obo:RO_0002434 (interacts with) |
| `part_of` | subject is part of object | yes | subject is a component of the object | - | obo:BFO_0000050 (part of) |
| `located_in` | subject is located in object | yes | subject is found in / localised to the object (place, tissue, compartment, population) | - | obo:RO_0001025 (located in) |
| `has_phenotype` | subject has phenotype object | yes | subject (organism, genotype) shows the object phenotype | - | obo:RO_0002200 (has phenotype) |
| `has_value` | subject has value object | yes | subject quantity / property has the numeric value or range given as object (add value:/unit:) | Metric/Result/Material/Method/Concept/Tool -> any non-person | - |
| `outperforms` | subject outperforms object | yes | subject (method, treatment) does better than the object on a stated measure (condition names the measure and data) | any non-person -> any non-person | - |
| `consistent_with` | subject is consistent with object | no | subject (observation, result, model) agrees with the object (prediction, theory, earlier result); use polarity=negative for 'inconsistent with' | - | - |
| `supports` | subject supports object | yes | subject (result, evidence) lends support to the object (conclusion, claim, hypothesis) | Result/Concept/Method -> Conclusion/Concept/Result | - |
| `contradicts` | subject contradicts object | yes | subject (result, claim) conflicts with the object (claim, earlier result) | Result/Conclusion/Concept -> Result/Conclusion/Concept | - |
| `compares_with` | subject is compared with object | no | subject is compared against the object without a stated winner (the outcome, if any, goes to `outperforms`) | any non-person -> any non-person | - |
| `applies_to` | subject is applied to object | yes | subject (method, tool) is applied to the object (task, material, problem) | Method/Tool/Concept -> Task/Material/Concept | - |
| `measured_by` | subject is measured by object | yes | subject (task, method, result) is assessed with the object (metric) | any non-person -> Metric | - |
| `proposed_by` | subject was proposed by object | yes | subject (method, dataset, tool, concept) was introduced by the object (researcher, organization) - only when the text says so | Method/Tool/Dataset/Concept/Material -> Researcher/Organization | - |
| `differs_from` | subject differs from object | no | subject and object differ on a stated property | - | - |
| `uses` | subject uses object | yes | subject (study, method) employs the object (tool, dataset, technique, material) | any non-person -> any non-person | - |
| `evaluated_on` | subject is evaluated on object | yes | subject (method, model) is tested on the object (dataset, cohort, benchmark) | Method/Tool/Task/Dataset/Material/Result/Conclusion/Concept -> any non-person | - |
| `trained_on` | subject is trained on object | yes | subject (model) is fitted on the object (data) | Method/Tool -> Dataset/Material | - |
| `produces` | subject produces object | yes | subject process / device yields the object | Method/Tool/Material -> Material/Result/Dataset/Concept | obo:RO_0002234 (has output) |
| `requires` | subject requires object | yes | subject needs the object as condition or input | - | - |
| `enables` | subject enables object | yes | subject makes the object possible | - | - |
| `predicts` | subject predicts object | yes | subject (variable, model) predicts or forecasts the object | - | - |
| `detects` | subject detects object | yes | subject (instrument, assay, analysis) detects / identifies the object | - | - |
| `is_a` | subject is a object | yes | subject is an instance or subclass of the object (definition / classification) | - | - |
| `derived_from` | subject is derived from object | yes | subject is obtained from / extends the object | Method/Tool/Dataset/Material/Concept -> Method/Tool/Dataset/Material/Concept | - |
| `other` | subject other relation object | no | no term above fits; the free-text relation is kept in `p_label` and the claim is flagged for review | - | - |

## Choosing a term

- **Direction**: the subject is the one that is better (`outperforms`), that uses (`uses`), that is measured (`measured_by`: task / method -> metric), that was proposed (`proposed_by`: method -> researcher). "B is worse than A" = `A outperforms B`.
- **Negation** is `polarity: negative` ("requires no training data" -> `requires` + negative): a negative edge says the paper denies the relation; it is never read as the positive relation.
- **Association is not causation**: `associated_with` for correlations; `causes`, `prevents`, `treats`, `increases`, `decreases` only when the evidence states the effect (the checker rejects them when the only wording is an association).
- **Co-occurrence is not an edge**: two entities in one sentence without any wording that connects them are rejected (`cooccurrence_only`).
- **Cited vs own**: a relation the authors report from other work is `origin: cited` (strength `weak`); the reference is attached.
- `other` keeps the free text and flags the edge; prefer a controlled term.

Aliases accepted for `p:` (case and punctuation insensitive): agrees_with -> consistent_with, applies -> uses, benchmarked_on -> evaluated_on, better_than -> outperforms, binds -> interacts_with, binds_to -> interacts_with, blocks -> inhibits, builds_on -> derived_from, compared_to -> compares_with, composed_of -> part_of, contains -> part_of, correlated_with -> associated_with, correlates_with -> associated_with, defined_as -> is_a, depends_on -> requires, downregulates -> decreases, employs -> uses, enhances -> increases, equals -> has_value, expressed_in -> located_in, extends -> derived_from, found_in -> located_in, generates -> produces, improves -> increases, induces -> increases, introduced_by -> proposed_by, is -> is_a, is_better_than -> outperforms, is_consistent_with -> consistent_with, is_defined_as -> is_a, is_evaluated_on -> evaluated_on, leads_to -> causes, lowers -> decreases, matches -> consistent_with, measured_as -> has_value, measured_with -> measured_by, needs -> requires, observes -> detects, promotes -> increases, reduces -> decreases, reports -> detects, shows -> detects, superior_to -> outperforms, supported_by -> supports, suppresses -> decreases, tested_on -> evaluated_on, upregulates -> increases, used_for -> applies_to, yields -> produces.
