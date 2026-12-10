# Chess Coach move-prediction data and training

A separate uv project, like `backend/maia_export/`. Nothing here goes into the API image.

## Checks

```
cd backend/ml
uv sync --locked --group train --group eval
uv run ruff check . && uv run ruff format --check .
uv run mypy .
uv run pytest --cov
uv audit --locked --preview-features audit-command
```

The tests put `backend/` on the path and import five modules from `backend/app/`:
`maia_encoding`, `judging`, `game_check`, `limits` and `vocab`. A test pins that list.

torch lives in the `train` dependency group and `onnx` and `onnxruntime` in the `eval`
group. The data job never imports torch, a test checks that, and the data notebook runs a
plain `uv sync --locked` that leaves both groups out.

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

## Export and evaluation

`python -m ml.export` and `python -m ml.evaluate` are run in Colab by
`notebooks/eval.ipynb`, on a CPU runtime. Run its cells in order, after the pull request
is merged and the zip is built as for the other jobs.

1. **Export.** `best.pt` of the training run becomes `blitz.onnx` and `rapid.onnx` in
   the export folder, with the time class baked in. The signature is Maia-2's: `boards`,
   `elo_self` and `elo_oppo` in, `logits` out, dynamic batch, opset 17. The legal mask
   stays outside. The checkpoint is loaded with `weights_only=True`. The job checks the
   signature, then runs the 61 positions of `maia2_reference.json` through PyTorch and
   ONNX Runtime: the same top three moves in the same order, chances within 1e-4.
   Nothing reaches Drive unless both files pass. `export.json` records the hashes, the
   checkpoint and the parity numbers.
2. **Maia-2's files.** The notebook downloads the pinned weights, checks each SHA-256 (the
   values in `backend/Dockerfile`, which a test compares) and runs
   `backend/maia_export/export.py` in that project's own locked environment.
3. **Stockfish.** The notebook downloads the Stockfish 19 release the Dockerfile uses,
   checks its SHA-256 before writing anything, and the job refuses an engine that does
   not call itself Stockfish 19. D27's settings: 250,000 nodes, one thread, 64 MB hash.
   Each position is a new game, so the answers do not depend on order.
4. **Scoring.** The job refuses to start unless our files are the ones `export.json`
   lists and Maia-2's two files give the fixture's top three within 1e-4. Only then does
   it open the test shards (the train and validation shards are never opened). One
   function scores both models, through `app.maia_encoding`: top-1, top-3 and log-loss,
   macro over the 11 rating groups per time class, per cell, and for positions where the
   mover's and the opponent's groups are 2 or more apart. Blitz files score blitz rows
   and rapid files rapid rows.
5. **Subsample.** `PER_CELL` (at least 10,000) takes that many positions from each of
   the 22 cells, in a seeded shuffle, the same positions for both models. `None` scores
   the whole split. Stockfish plays the first 500 of each cell's shuffle, so it is
   compared on positions both models also scored.
6. **Report.** `report.txt` in the report folder has the numbers and one verdict per time
   class, in exactly "beats", "within a point" or "worse" (rules in the report itself).
   Only "beats" qualifies for replacing Maia-2 (D73). The test split is scored once: a
   report folder that already holds a report is refused. The benchmark games are scored
   only if `benchmark_games.json` is in the Drive folder, and are never part of a
   verdict. The report is the only text to bring back, and none of it is committed.

## torch in the lock

`torch` is pinned exactly in the `train` dependency group of `pyproject.toml` and comes
from PyPI, with no extra index. It is one lock with no conflicting groups: a plain
`uv sync --locked` (the data job) leaves torch out, and `uv sync --locked --group train`
(training, tests and CI) adds it. On a Mac the wheel is CPU only. On Linux, which is
Colab and CI, it is the CUDA 13.2 build, which also runs on a CPU, so CI checks the
packages Colab installs. The PyTorch index also has a CUDA 13.4 build (cu134) and a
CPU build for this release, which the lock does not use. `uv audit` covers every
group, so it checks torch too.
