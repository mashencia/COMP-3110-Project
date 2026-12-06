# COMP 3110 — 25 synthetic old/new file pairs

This dataset is a **draft for human verification**, NOT a finished manually verified ground-truth contribution.

## Contents
- `dataset/`: **25** old/new Python source-file pairs plus suggested `mappings.xml` for each pair.
- `dataset_index.csv`: descriptions and types of changes for all pairs.
- `manual_verification_checklist.csv`: **120** old-line mappings awaiting independent student review.
- `evaluate_example.py`: minimal scoring example for this XML schema; can be adapted to your teammate's tool.
- `build_dataset.py`: generator that documents how the files and proposed mappings were constructed.

## Important integrity rule
The professor requires group-verified ground-truth mappings, not mappings determined by a line-tracking tool.
These example mappings were produced from manually authored line-identity labels in the generator; **that is not a substitute for manual verification**. Open both source files side by side, check each correspondence, and write the reviewer's name and verification status in the checklist. Correct any ambiguity. Report honestly that files were synthetically authored/generated and independently manually annotated/verified after review.

## XML schema (for this contributed dataset)
Each `mappings.xml` contains one `<mapping old="N" new="M"/>` for each old source line.
- `new="-1"`: deleted/unmatched old line.
- `new="4,5"`: one old line splits across new lines 4 and 5.
- Added new lines do not appear as old-line mappings because they have no corresponding old line.
- 1-based line numbering, matching the professor's specification.
- The instructor's provided Eclipse benchmark uses a **different XML schema**; write a separate parser for it.

## Suggested manual review workflow
1. Open `dataset/pair_01_shopping_cart/old.py` and `new.py` side by side with line numbers visible.
2. Check every row in the matching `mappings.xml` against the actual files.
3. Mark each line in `manual_verification_checklist.csv` and have another member spot-check difficult pairs.
4. If a mapping is uncertain, discuss it and document your choice. Particular attention: split lines and modified statements.
5. Only after the review call the corrected XML values ground truth.

## Run evaluation example
`python evaluate_example.py dataset/pair_01_shopping_cart/mappings.xml`
This reads the XML and evaluates an illustrative sample prediction (it does not run the team's actual algorithm).

## Suggested citation in report
Explain that the group constructed 25 synthetic Python file-version pairs that intentionally cover insertion, deletion, modification, renaming, reordering, line splitting, and mixed edits. Specify how group members verified their ground-truth mapping labels. Do not claim these are real-world commits or independent benchmark data.

## Corrections and review notes (December 2026)
- Pair 19 classification is **insertion**, not reordering (a comment was inserted). Its old/new source files and line mappings require no changes.
- Pairs 13, 14, 15 use comma-separated new-line targets such as `2,3` to denote a split; the example scorer now normalizes both scalar and multiple line targets. Keep a consistent representation with the team's final tool. The professor's supplied benchmark has another XML schema and may require a different parser.
- Pair 06 mapping `old 3 -> new 5` is intentional: both are the `return False` tied to the original `if "@" not in address` check. New line 3 is part of the newly introduced `isinstance` guard.
- Ground truth still requires the group's **independent manual verification**. The example evaluator's self-check is not an actual model evaluation.
