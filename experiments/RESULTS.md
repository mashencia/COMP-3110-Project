# Experiment results

Numbers for the report's evaluation section. Scoring is the same as `evaluation/evaluate.py`: exact match against the XML ground truth, and `-1` is correct only when the ground truth is `-1`. Reproduce with:

```
python evaluation/evaluate.py --custom dataset --eclipse EvaluationDataset --tracker team_tracker:track_lines --out evaluation/results/final
python experiments/ablation.py
python experiments/mutation_benchmark.py
```

## How accuracy developed

| Version | Our dataset | EvaluationDataset | Combined | Mutation benchmark errors |
|---|---|---|---|---|
| Steps 1-5, first integration | 111/120 (92.50%) | 247/286 (86.36%) | 358/406 (88.18%) | 166 |
| + gap alignment, merges, threshold 0.5 | 120/120 (100.00%) | 255/286 (89.16%) | 375/406 (92.36%) | 129 |
| + split word guard, gap text floor, duplicate-line rule, position refinement, merge extension, split recovery | 120/120 (100.00%) | 262/286 (91.61%) | 382/406 (94.09%) | 52 |
| + punctuation-only lines as junk in step 2, neighbour extension (5c) | 120/120 (100.00%) | 264/286 (92.31%) | 384/406 (94.58%) | 49 |

The mutation benchmark (`mutation_benchmark.py`, ~20,000 scored lines from 60 edited copies of Python standard library modules) was not used for tuning, so it shows whether the changes carry over to code we never looked at. Every change kept above lowered its error count.

Our own dataset was used while tuning, so it is not an unbiased test. EvaluationDataset was also used to choose parameters, but each parameter sits in a flat range (see sensitivity below), not on a single best value, and every change was also checked on the mutation benchmark.

## Ablation (one step or fix switched off)

| Configuration | Our dataset | EvaluationDataset | Combined |
|---|---|---|---|
| Full pipeline | 120/120 (100.00%) | 264/286 (92.31%) | 384/406 (94.58%) |
| Steps 1-2 only (difflib, no similarity matching) | 86/120 (71.67%) | 91/286 (31.82%) | 177/406 (43.60%) |
| Without 4a position refinement | 120/120 (100.00%) | 260/286 (90.91%) | 380/406 (93.60%) |
| Without 4b gap alignment | 120/120 (100.00%) | 263/286 (91.96%) | 383/406 (94.33%) |
| Without 5 split detection | 117/120 (97.50%) | 266/286 (93.01%) | 383/406 (94.33%) |
| Without 5a split recovery | 120/120 (100.00%) | 264/286 (92.31%) | 384/406 (94.58%) |
| Without 5b merge detection | 120/120 (100.00%) | 262/286 (91.61%) | 382/406 (94.09%) |
| Without 5c neighbour extension | 120/120 (100.00%) | 264/286 (92.31%) | 384/406 (94.58%) |
| Step 2 without junk lines (punctuation-only lines can anchor) | 120/120 (100.00%) | 263/286 (91.96%) | 383/406 (94.33%) |
| Without split word guard | 120/120 (100.00%) | 264/286 (92.31%) | 384/406 (94.58%) |
| Without minimum split improvement | 120/120 (100.00%) | 264/286 (92.31%) | 384/406 (94.58%) |
| Without both split rules | 120/120 (100.00%) | 261/286 (91.26%) | 381/406 (93.84%) |
| Without merge extension | 120/120 (100.00%) | 264/286 (92.31%) | 384/406 (94.58%) |
| Without duplicate-line context rule | 120/120 (100.00%) | 263/286 (91.96%) | 383/406 (94.33%) |
| Gap alignment text floor 0.15 (before) instead of 0.4 | 120/120 (100.00%) | 260/286 (90.91%) | 380/406 (93.60%) |

Switching split detection off *raises* the EvaluationDataset score by 2. Those are the two `RefreshLocal` splits: the benchmark accepts either new line on its own (`64`, or `ALT 65`), but not both together, so a correct split prediction is scored as wrong. Counting a split as correct when every line in it is an accepted alternative gives 266/286 (93.01%) with splits on.

Some steps do not change these two datasets but fix cases they happen not to contain: split recovery (5a, a line split into pieces too small to match on their own), merge extension (a merge where step 4 already matched one piece) and neighbour extension (5c). 5c lowers the mutation benchmark errors from 51 to 49; on EvaluationDataset its one fix (ASTResolving line 130) is also found once step 2 treats punctuation-only lines as junk. The split word guard and the minimum split improvement block the same bad split extensions: removing either one alone changes nothing, removing both costs 3 lines.

## Step 1: preprocessing variants

| Normalization | Our dataset | EvaluationDataset | Combined |
|---|---|---|---|
| Lowercase + collapse whitespace (used) | 120/120 (100.00%) | 264/286 (92.31%) | 384/406 (94.58%) |
| Also remove all whitespace | 117/120 (97.50%) | 260/286 (90.91%) | 377/406 (92.86%) |
| LHDiff paper: also delete punctuation except `{ }` | 117/120 (97.50%) | 257/286 (89.86%) | 374/406 (92.12%) |
| Punctuation replaced by spaces | 119/120 (99.17%) | 259/286 (90.56%) | 378/406 (93.10%) |

The paper's punctuation removal works worse here. A likely reason: our step 2 matches exact normalized lines with difflib, and without punctuation different lines become equal (`x = y;` and `x == y;` both turn into `x y`), so wrong lines get locked in as "unchanged".

## Sensitivity

Step 4 similarity threshold (`conflicts.SIMILARITY_THRESHOLD`):

| Threshold | Our dataset | EvaluationDataset | Combined |
|---|---|---|---|
| 0.40 | 119/120 (99.17%) | 252/286 (88.11%) | 371/406 (91.38%) |
| 0.45 (LHDiff paper) | 120/120 (100.00%) | 260/286 (90.91%) | 380/406 (93.60%) |
| 0.50 (used) | 120/120 (100.00%) | 264/286 (92.31%) | 384/406 (94.58%) |
| 0.55 | 120/120 (100.00%) | 264/286 (92.31%) | 384/406 (94.58%) |
| 0.60 | 120/120 (100.00%) | 263/286 (91.96%) | 383/406 (94.33%) |
| 0.65 | 120/120 (100.00%) | 259/286 (90.56%) | 379/406 (93.35%) |

Step 4a adjacency bonus (`conflicts.ADJACENCY_BONUS`): 0.00 gives 260/286 and 0.05 gives 261; every value from 0.10 to 0.30 gives 264/286. We use 0.15.

Duplicate-line context floor (`conflicts.DUPLICATE_CONTEXT_MIN`): off gives 263/286; 0.10-0.25 give 264; 0.40 gives 265 and 0.50 gives 266, but 0.50 raises the mutation benchmark errors from 49 to 52 (0.40 leaves them at 49). We use 0.25, the middle of the range that is safe on both benchmarks, rather than the value that scores best on EvaluationDataset.

## Ideas tested and rejected

| Idea (compared with the full pipeline) | EvaluationDataset | Mutation benchmark errors | Why rejected |
|---|---|---|---|
| Step 4 also requires text similarity of at least 0.4 | +1 line | 49 -> 74 | Renamed lines have low text similarity but strong context; this throws them away |
| Duplicate-line context floor 0.50 | +2 lines | 49 -> 52 | Worse on unseen code |
| Blank lines also junk in step 2 | no change | 49 -> 55 | Blank lines between unchanged code are good anchors |
| LHDiff paper's punctuation removal in step 1 | -7 lines | | See step 1 above |

The first row is the clearest case of a change that would look like an improvement on EvaluationDataset alone but makes the tool worse on code it was not tuned on.

## Remaining EvaluationDataset errors (22)

| Cause | Count | Cases (old line) |
|---|---|---|
| Ground truth says deleted, but a near-identical line exists (we match it) | 6 | BuildPathsPropertyPage 63; CPListLabelProvider 149 (condition negated); CompilationUnitDocumentProvider 206; DeltaProcessor 2019, 2028; asdf 9 |
| Repeated code: an identical line matched to the wrong copy, or where the ground truth says deleted | 5 | CompilationUnitDocumentProvider 199 (`try {` of a newly added outer try); CPListLabelProvider 153 and DeltaProcessor 2023 (a lone `}`); PluginSearchScope 76; TabFolder 248 |
| Loop body rewritten with merges and deletions | 5 | TabFolder 242, 244, 246, 250, 251 |
| Line rewritten so much that text similarity is too low, or a near-tie between two candidates | 3 | ASTResolving 114; SaveManager 215, 218 |
| Split scored as wrong (see above) | 2 | RefreshLocal 92, 94 |
| Ground truth looks inconsistent | 1 | ResourceCompareInput 83 (`cc.setRightImage(...)` expected to map to `title.append("-");`) |
