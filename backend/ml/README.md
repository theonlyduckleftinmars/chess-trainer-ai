# Chess Coach move-prediction data and training

A separate uv project, like `backend/maia_export/`. Nothing here goes into the API image.

## Checks

```
cd backend/ml
uv sync --locked --group train
uv run ruff check . && uv run ruff format --check .
uv run mypy .
uv run pytest --cov
uv audit --locked --preview-features audit-command
```

The tests put `backend/` on the path and import five modules from `backend/app/`:
`maia_encoding`, `judging`, `game_check`, `limits` and `vocab`. A test pins that list.

torch lives in the `train` dependency group. The data job never imports it, a test checks
that, and the data notebook runs a plain `uv sync --locked` that leaves torch out.

## Data job

`python -m ml.data` turns the Lichess 2026-11 file into balanced Parquet shards. It is
run in Colab by `notebooks/data.ipynb`.

1. On the Mac, after the pull request is merged to `main`:
   `python3 -m ml.make_zip --out-dir ~/Desktop` (from `backend/ml`). It prints the zip's
   path, named `chess-ml-<short SHA>.zip`.
2. Put the zip in the Drive folder `chess-coach-ml`. Unzip a copy on the Mac and open its
   `backend/ml/notebooks/data.ipynb` in Colab.
3. Set `ZIP_NAME` in the first cell. Run all cells with `DRY_RUN = True` for one shard.
   Read the data card it prints. Then set `DRY_RUN = False` and run again to the end.
4. A stopped session loses nothing but the shard in progress: run the notebook again.
   Interrupting the job cell stops the job. A session that died leaves `run.lock` in the
   data folder; set `BREAK_LOCK = True` for one run when no other notebook is using it.
5. The job refuses a folder made by another zip or month, and a folder whose listed shard
   files are missing or have other row counts. After any code fix, make a new zip and use
   a new `DRIVE_FOLDER`.

The job writes `train/`, `validation/` and `test/` folders, `manifest.json` and
`data_card.txt` to `chess-coach-ml/data/` on Drive. None of it is committed.

## Training job

`python -m ml.train` trains our move-prediction network on the data folder the data job
wrote. It is run in Colab by `notebooks/train.ipynb`, on a T4 runtime.

- **Model:** a residual CNN, 6 blocks of 64 channels (plan `a`, 1,429,880 parameters),
  with Maia-2's 18 planes and 1,880 moves. The mover's bucket, the opponent's bucket and
  the time class enter as learned vectors. Plan `b`, 10 blocks of 128 channels
  (3,961,592 parameters), is chosen only from validation numbers.
- **Settings:** the named constants are in `ml/config.py`. The run file records them.
- **Data:** it refuses a folder whose card says PARTIAL, or whose train or validation
  shards differ from the manifest. The test split is never opened.
- **Loss:** masked cross-entropy in float32. The mask is in the loss only, so the model
  gives plain logits. Mixed precision is used on a GPU only.
- **Checkpoints:** every 30 minutes and after every epoch, the last two kept, in the
  output folder. Run the same notebook again after a stopped session and it resumes. A
  folder from other settings, data, code or device (CPU or GPU) is refused: use a new
  folder. A validation loss that is not a finite number stops the run.
- **Output folder:** `checkpoint-*.pt`, `best.pt` (the epoch with the lowest validation
  loss) and `run.json`. The run file is the only text to bring back. One run holds the
  folder at a time (`run.lock`, the same lock as the data job): a second run is refused,
  and a lock left by a dead session needs `BREAK_LOCK = True` for one run. Interrupting
  the job cell stops the job.

Run it the same way as the data job: build the zip after the pull request is merged,
put it in the `chess-coach-ml` Drive folder, set `ZIP_NAME` and run all cells. The
notebook runs `uv sync --locked --group train`, which installs about 3 GB of CUDA
libraries each session, so that cell takes a few minutes. Use a new `RUN_NAME` after any
change to the zip or the plan.

## torch in the lock

`torch` is pinned exactly in the `train` dependency group of `pyproject.toml` and comes
from PyPI, with no extra index. It is one lock with no conflicting groups: a plain
`uv sync --locked` (the data job) leaves torch out, and `uv sync --locked --group train`
(training, tests and CI) adds it. On a Mac the wheel is CPU only. On Linux, which is
Colab and CI, it is the CUDA 13.2 build, which also runs on a CPU, so CI checks the
packages Colab installs. The PyTorch index also has a CUDA 13.4 build (cu134) and a
CPU build for this release, which the lock does not use. `uv audit` covers every
group, so it checks torch too.
