# ml/

Training and evaluation for the text (Phase 3) and image (Phase 4) models.

Kept out of the backend image on purpose: the API and collector containers do not need
torch installed to fetch an RSS feed. Install separately:

    .venv/Scripts/python -m pip install -r ml/requirements.txt

`notebooks/` holds Colab notebooks for GPU training. Trained weights land in
`ml/models/` (gitignored) and are loaded by the backend at inference time.

Rules that apply here (from CLAUDE.md):
- Fixed train/val/test splits. Never tune on test.
- Every metric goes in `docs/results.md` with the date and commit.
