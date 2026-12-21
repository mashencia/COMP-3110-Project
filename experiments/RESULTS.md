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
| + context words weighted by rarity in step 3 | 120/120 (100.00%) | 265/286 (92.66%) | 385/406 (94.83%) | 44 |
| + gap alignment threshold 0.35 | 120/120 (100.00%) | 266/286 (93.01%) | 386/406 (95.07%) | 44 |
| + position tie-breaker in step 4 | 120/120 (100.00%) | 269/286 (94.06%) | 389/406 (95.81%) | 38 |

The mutation benchmark (`mutation_benchmark.py`, ~20,000 scored lines from 60 edited copies of Python standard library modules) was not used for tuning, so it shows whether the changes carry over to code we never looked at. Every change kept above lowered its error count, except the gap threshold, which left it unchanged.

Our own dataset was used while tuning, so it is not an unbiased test. EvaluationDataset was also used to choose parameters, but each parameter sits in a flat range (see sensitivity below), not on a single best value, and every change was also checked on the mutation benchmark. A change was kept only if it lost no lines on either dataset and did not raise the mutation benchmark errors.

## Ablation (one step or fix switched off)

| Configuration | Our dataset | EvaluationDataset | Combined |
|---|---|---|---|
| Full pipeline | 120/120 (100.00%) | 269/286 (94.06%) | 389/406 (95.81%) |
| Steps 1-2 only (difflib, no similarity matching) | 86/120 (71.67%) | 91/286 (31.82%) | 177/406 (43.60%) |
| Without 4a position refinement | 120/120 (100.00%) | 266/286 (93.01%) | 386/406 (95.07%) |
| Without 4b gap alignment | 120/120 (100.00%) | 268/286 (93.71%) | 388/406 (95.57%) |
| Without 5 split detection | 117/120 (97.50%) | 271/286 (94.76%) | 388/406 (95.57%) |
| Without 5a split recovery | 120/120 (100.00%) | 269/286 (94.06%) | 389/406 (95.81%) |
| Without 5b merge detection | 120/120 (100.00%) | 267/286 (93.36%) | 387/406 (95.32%) |
| Without 5c neighbour extension | 120/120 (100.00%) | 269/286 (94.06%) | 389/406 (95.81%) |
| Step 2 without junk lines (punctuation-only lines can anchor) | 120/120 (100.00%) | 256/286 (89.51%) | 376/406 (92.61%) |
| Without split word guard | 120/120 (100.00%) | 269/286 (94.06%) | 389/406 (95.81%) |
| Without minimum split improvement | 120/120 (100.00%) | 269/286 (94.06%) | 389/406 (95.81%) |
| Without both split rules | 120/120 (100.00%) | 266/286 (93.01%) | 386/406 (95.07%) |
| Without merge extension | 120/120 (100.00%) | 269/286 (94.06%) | 389/406 (95.81%) |
| Without duplicate-line context rule | 120/120 (100.00%) | 267/286 (93.36%) | 387/406 (95.32%) |
| Without step 4 position tie-breaker | 120/120 (100.00%) | 266/286 (93.01%) | 386/406 (95.07%) |
| Context without rarity weights (plain word counts) | 120/120 (100.00%) | 268/286 (93.71%) | 388/406 (95.57%) |
| Gap alignment threshold 0.4 (before) instead of 0.35 | 120/120 (100.00%) | 268/286 (93.71%) | 388/406 (95.57%) |
| Gap alignment text floor 0.15 (before) instead of 0.4 | 120/120 (100.00%) | 264/286 (92.31%) | 384/406 (94.58%) |

Switching split detection off *raises* the EvaluationDataset score by 2. Those are the two `RefreshLocal` splits: the benchmark accepts either new line on its own (`64`, or `ALT 65`), but not both together, so a correct split prediction is scored as wrong. Counting a split as correct when every line in it is an accepted alternative gives 271/286 (94.76%) with splits on.

The position tie-breaker relies on good anchors from step 2. If punctuation-only lines can anchor, some anchors likely land on the wrong `}`, and the tie-breaker then pulls lines towards the wrong place, which would explain why that row drops to 256. On the mutation benchmark, switching off the tie-breaker raises the errors from 38 to 44, and so does switching off the rarity weights; switching off step 4a or 5c raises them to 40 and 41.

Some steps do not change these two datasets but fix cases they happen not to contain: split recovery (5a, a line split into pieces too small to match on their own), merge extension (a merge where step 4 already matched one piece) and neighbour extension (5c). The split word guard and the minimum split improvement block the same bad split extensions: removing either one alone changes nothing, removing both costs 3 lines.

## Step 1: preprocessing variants

| Normalization | Our dataset | EvaluationDataset | Combined | Mutation errors |
|---|---|---|---|---|
| Lowercase + collapse whitespace (used) | 120/120 (100.00%) | 269/286 (94.06%) | 389/406 (95.81%) | 38 |
| Also remove all whitespace | 118/120 (98.33%) | 266/286 (93.01%) | 384/406 (94.58%) | 37 |
| LHDiff paper: also delete punctuation except `{ }` | 118/120 (98.33%) | 258/286 (90.21%) | 376/406 (92.61%) | 109 |
| Punctuation replaced by spaces | 119/120 (99.17%) | 264/286 (92.31%) | 383/406 (94.33%) | 127 |

The paper's punctuation removal works worse here. A likely reason: our step 2 matches exact normalized lines with difflib, and without punctuation different lines become equal (`x = y;` and `x == y;` both turn into `x y`), so wrong lines get locked in as "unchanged".

## Sensitivity

Each row changes one setting of the full pipeline. Mutation = mutation benchmark errors.

Step 4 similarity threshold (`conflicts.SIMILARITY_THRESHOLD`):

| Threshold | Our dataset | EvaluationDataset | Combined | Mutation |
|---|---|---|---|---|
| 0.40 | 119/120 (99.17%) | 259/286 (90.56%) | 378/406 (93.10%) | 156 |
| 0.45 (LHDiff paper) | 120/120 (100.00%) | 266/286 (93.01%) | 386/406 (95.07%) | 85 |
| 0.50 (used) | 120/120 (100.00%) | 269/286 (94.06%) | 389/406 (95.81%) | 38 |
| 0.55 | 120/120 (100.00%) | 269/286 (94.06%) | 389/406 (95.81%) | 47 |
| 0.60 | 120/120 (100.00%) | 266/286 (93.01%) | 386/406 (95.07%) | 65 |
| 0.65 | 120/120 (100.00%) | 266/286 (93.01%) | 386/406 (95.07%) | 70 |

Other settings (EvaluationDataset correct / mutation benchmark errors; our dataset stays at 120/120 unless noted):

| Setting | Values tried | Used |
|---|---|---|
| Position tie-breaker bonus (`conflicts.POSITION_BONUS`) | 0 (off): 266 / 44; 0.10: 267 / 40; 0.20: 268 / 38; 0.25, 0.30, 0.40, 0.50: 269 / 38 | 0.30 |
| Position distance scale (`conflicts.POSITION_SCALE`, lines) | 2, 5, 10: 269 / 38; 20: 268 / 40 | 5 |
| Step 4a adjacency bonus (`conflicts.ADJACENCY_BONUS`) | 0 (off): 265 / 40; 0.05: 266 / 40; 0.10: 269 / 40; 0.15, 0.20, 0.30: 269 / 38 | 0.15 |
| Duplicate-line context floor (`conflicts.DUPLICATE_CONTEXT_MIN`) | 0 (off): 267 / 38; 0.10: 268 / 38; 0.25: 269 / 38; 0.40, 0.50: 269 / 40 | 0.25 |
| Gap alignment threshold (`gaps.GAP_THRESHOLD`) | 0.25, 0.30, 0.325, 0.35: 269 / 38; 0.375, 0.40: 268 / 38; 0.45: 267 / 38 | 0.35 |
| Context window (`candidates.K`, lines above and below) | 2: 259 / 43; 3: 261 / 37; 4: 269 / 38; 5: 262 / 42; 6: 266 / 46 | 4 (paper) |
| Content / context weights | 0.50/0.50: 264 / 108 (our dataset 119); 0.55/0.45: 268 / 66; 0.60/0.40: 269 / 38; 0.65/0.35: 269 / 50; 0.70/0.30: 266 / 61 | 0.6 / 0.4 (paper) |
| Context word weights | plain counts: 268 / 44; unsmoothed idf ln(N/df): 268 / 42; smoothed idf ln((1+N)/(1+df)) + 1: 269 / 38 | smoothed idf |

The duplicate floor is 0.25 because it is the only value that is best on both benchmarks; 0.40 and 0.50 tie on EvaluationDataset but are worse on unseen code. A 3-line context window gives one fewer mutation error but loses 8 EvaluationDataset lines, so the paper's 4 stays.

## Ideas tested and rejected

Compared with the full pipeline (120/120, 269/286, 38 mutation errors) unless marked.

| Idea | EvaluationDataset | Mutation errors | Result |
|---|---|---|---|
| Optimal one-to-one assignment in step 4 (Hungarian algorithm, same scores and bonus) instead of greedy | 265 | 49 | Worse on both. Maximizing the total score can give up one strong pair for several weaker ones |
| Patience diff instead of difflib in step 2 | 268 | 42 | Worse on both |
| SimHash candidate shortlist (LHDiff paper) instead of exact similarity | 268 (our dataset 118) | 37 | Loses 3 lines on our two datasets for one fewer mutation error |
| Content similarity = `Levenshtein.ratio` (indel distance) | 258 (our dataset 119) | 98 | Worse on both |
| Content similarity = average / maximum of Levenshtein and identifier sub-token overlap | 264 / 266 | 45 / 46 | Worse on both |
| Remove all whitespace in step 1 | 266 (our dataset 118) | 37 | Loses 5 lines for one fewer mutation error |
| Context window of 3 lines | 261 | 37 | Loses 8 lines for one fewer mutation error |
| Duplicate-line context floor 0.40 | 269 | 40 | Worse on unseen code |
| Keep 5 or 30 candidates per line in step 3 (instead of 15) | 269 | 38 | No effect |
| Split groups of up to 8 lines (LHDiff paper), 6 rounds of 4a, merge threshold 0.5 or 0.7, merge margin 0.05 or 0.15, split recovery at 0.9 | 269 | 38 | No effect |
| Gap alignment text floor 0.35 / 0.45 | 265 / 269 (our dataset 119) | 38 / 40 | Worse |
| Rarity weights computed once over both files instead of per file (measured before the tie-breaker was added) | -1 line | +2 | Slightly worse on both, and needs more code |
| Step 4 also requires text similarity of at least 0.4 (measured on the 264/286 version) | +1 line | 49 -> 74 | Renamed lines have low text similarity but strong context; this throws them away |
| Blank lines also junk in step 2 (measured on the 264/286 version) | no change | 49 -> 55 | Blank lines between unchanged code are good anchors |

The last two rows are the clearest cases of changes that look like an improvement (or harmless) on EvaluationDataset alone but make the tool worse on code it was not tuned on.

## Remaining EvaluationDataset errors (17)

| Cause | Count | Cases (old line) |
|---|---|---|
| Ground truth says deleted, but a near-identical line exists (we match it) | 6 | BuildPathsPropertyPage 63; CPListLabelProvider 149 (condition negated); CompilationUnitDocumentProvider 206; DeltaProcessor 2019, 2028; asdf 9 |
| Loop rewritten; the ground truth's choices are debatable (e.g. `int offset = 0;` counted as deleted rather than replaced by `int j = 0;`) | 4 | TabFolder 242, 246, 250, 251 |
| Split scored as wrong (see above) | 2 | RefreshLocal 92, 94 |
| Ground truth looks inconsistent | 1 | ResourceCompareInput 83 (`cc.setRightImage(...)` expected to map to `title.append("-");`) |
| Repeated code: an identical line matched to the wrong copy | 2 | CompilationUnitDocumentProvider 199 (`try {` of a newly added outer try); PluginSearchScope 76 |
| Line rewritten so much that text similarity is too low, or a near-tie between two candidates | 2 | ASTResolving 114; SaveManager 215 |

The first four groups (13 lines) are disagreements with the ground truth or with the scoring convention rather than tracking mistakes. Getting them "right" would mean fitting the tool to this answer key, for example by refusing to match near-identical lines, which the mutation benchmark shows costs accuracy elsewhere. The last two groups (4 lines) are real misses.
