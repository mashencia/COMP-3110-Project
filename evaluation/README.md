# COMP 3110 — Evaluation (Linh)

This folder contains the evaluation code and **preliminary** results. Dataset files are in the repository-root `dataset/` folder. The dataset contains 25 synthetic old/new pairs and 120 proposed XML ground-truth mappings; group manual verification is pending.

## Run from repository root

```powershell
python evaluation/test_evaluator.py
python evaluation/evaluate.py --custom dataset --self-test --out evaluation/results/self_test
```

To include the instructor benchmark locally, extract it as `eclipseTest/` in the repository root and run:

```powershell
python evaluation/evaluate.py --custom dataset --eclipse eclipseTest --self-test --out evaluation/results/self_test
```

The 100% self-test **does not** measure tool accuracy. `test_evaluator.py` only runs the Eclipse-specific checks when a local `eclipseTest/` folder exists; those checks are expected to be skipped in a clone without it.

## Evaluate the team's current tool (after the team code is present)

```powershell
python evaluation/evaluate.py --custom dataset --eclipse eclipseTest --tracker team_tracker:track_lines --out evaluation/results/final
```

The `team_tracker.py` adapter supports a root-level `lhdiff` Python package or Yousif's root-level `lhdiff(1)` folder from the earlier snapshot. It may require updating if the final team API changes. `eclipseTest/` must be present locally for that command.

## Important

- `evaluation/results/preliminary/` contains **baseline** results from an incomplete algorithm snapshot (86/120 on custom, 90/286 on Eclipse). Do not describe these as final results.
- All 120 synthetic mappings are proposals until the group independently verifies them. The `dataset/manual_verification_checklist.csv` tracks that work.
- Before final submission, rerun evaluation with the fully integrated algorithm and record its version/commit.
- Professor's benchmark files and teammates' implementation are **not included** here; do not replace the team's existing files.
