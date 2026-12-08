# Results

Metrics for every model and scoring change. Nothing here is filled in from memory:
each number is produced by a script in `ml/` or `tests/` and pasted with the date and
the exact commit it came from.

## Phase 3 — Text classification
_Not started._

Planned table:

| Model | Split | Macro-F1 | Accuracy | Notes |
|---|---|---|---|---|
| DistilBERT (baseline) | test | - | - | HumAID labels |
| MuRIL / IndicBERT | test | - | - | multilingual, incl. hi/te/code-mixed |

Per-class F1 and the confusion matrix go here too. Fixed train/val/test splits; the
test split is never used for tuning.

## Phase 4 — Image classification
_Not started (optional phase)._

## Phase 6 — State confidence score
_Not started._ Formula, weights, and a worked example per state.

## Phase 8 — End-to-end evaluation
_Not started._ 2018 Kerala floods replay scenario.
