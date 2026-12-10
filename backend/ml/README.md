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

The tests put `backend/` on the path and import six modules from `backend/app/`:
`maia_encoding`, `history_encoding`, `judging`, `game_check`, `limits` and `vocab`. A
test pins that list.

torch lives in the `train` dependency group and `onnx` and `onnxruntime` in the `eval`
group. The data job never imports torch, a test checks that, and the data notebook runs a
plain `uv sync --locked` that leaves both groups out.

## Data job

`python -m ml.data` turns the Lichess 2026-11 file into balanced Parquet shards. It is
run in Colab by `notebooks/data.ipynb`.

Two rules read the same games in the same order, and both count the game-sides of every
split. D86's rule (210 positions per cell in every 20,000 games, at most 1,000,000 per
cell) writes the validation and test rows only. The train rule (1,050 and 5,000,000, five
times as much) writes the train rows, for train games only. `--frozen-from` names the
finished D86 folder (`FROZEN_FROM` in the notebook, which must stay where it is). Before
a shard is published its validation and test rows must equal D86's shard of the same
number on D86's 8 fields, no game may sit in two splits, and a failure stops the job and
leaves the folder PARTIAL, naming the split and shard only. The checks run in the dry run
too, and at the end both folders must hold the same number of shards.

1. On the Mac, after the pull request is merged to `main`:
   `python3 -m ml.make_zip --out-dir ~/Desktop` (from `backend/ml`). It prints the zip's
   path, named `chess-ml-<short SHA>.zip`.
2. Put the zip in the Drive folder `chess-coach-ml`. Unzip a copy on the Mac and open its
   `backend/ml/notebooks/data.ipynb` in Colab.
3. Set `ZIP_NAME` in the first cell. The job writes to `DATA_FOLDER` (`data-c`) and reads
   `FROZEN_FROM` (`data`). Run all cells with `DRY_RUN = True` for one shard. Read the
   data card it prints. Then set `DRY_RUN = False` and run again to the end.
4. A stopped session loses nothing but the shard in progress: run the notebook again.
   Interrupting the job cell stops the job. A session that died leaves `run.lock` in the
   data folder; set `BREAK_LOCK = True` for one run when no other notebook is using it.
5. The job refuses a folder made by another zip, month or frozen folder, and a folder
   whose listed shard files are missing or have other row counts. After any code fix,
   make a new zip and use a new `DATA_FOLDER`.

The job writes `train/`, `validation/` and `test/` folders, `manifest.json` and
`data_card.txt` to `chess-coach-ml/data-c/` on Drive. None of it is committed.

`manifest.json` keeps, for each rule, the positions it took in each cell, written or not,
so a stopped run resumes with the same totals. It also holds the train cap, the D86
card's SHA-256 and commit, D86's row counts, and a hash of every validation and test
shard's 8 D86 fields.

Every row has 10 fields. The last two are `history`, the 8 half-moves before the position
in UCI, oldest first, and `history_captures`, a byte whose bit i is set when the i-th of
those moves captured (en passant included; bit 0 is the oldest). Positions start at
half-move 11, so there are always 8, and fewer is an error, never padding. `manifest.json`
says `version` 2 for such folders, and a version 2 manifest without the train rule's
fields is refused. The only other readable version is 1: the D86 folder has only the
first 8 fields and stays readable for models without history. This code never adds shards
to a version 1 folder, and any other version is refused.

## Training job

`python -m ml.train` trains our move-prediction network on the data folder the data job
wrote. It is run in Colab by `notebooks/train.ipynb`, on a T4 runtime.

- **Model:** a residual CNN, 6 blocks of 64 channels (plan `a`, 1,429,880 parameters),
  with Maia-2's 18 planes and 1,880 moves. The mover's bucket, the opponent's bucket and
  the time class enter as learned vectors. Plan `b`, 10 blocks of 128 channels
  (3,961,592 parameters), is chosen only from validation numbers.
- **Trial plans (plan C, D5′):** `b-gate` adds a squeeze-and-excitation gate to every
  block, written from Hu et al., "Squeeze-and-Excitation Networks", with the rating and
  time class vector joined to the squeezed channels (4,093,112 parameters). `b-head`
  widens the policy head from 8 to 32 channels (6,852,392). `b-both` has both
  (6,983,912). Plans `a` and `b` keep their state-dict names, so an older `best.pt`
  still loads and exports.
- **One-epoch trials:** `--stop-after-epoch 1` (`STOP_AFTER_EPOCH` in the notebook) stops
  the run after that epoch and writes its line in `run.json`. The schedule still covers
  every epoch, so the learning rate follows the long run's path. The run can be taken on
  to the end later in the same folder. `--workers` (`WORKERS`) sets the loader
  processes. It is not part of the run's signature, so it can change on a resume. The notebook prints the wall time
  of the session and one `nvidia-smi` reading, taken 10 minutes into the job.
- **Averaged weights (D5′.3):** every run keeps an exponential moving average of the
  weights, from torch's `AveragedModel`, updated after every optimizer step with decay
  0.9999 (`EMA_DECAY`, recorded in `run.json` under `settings`). Batch norm's running
  mean and variance are averaged with the weights, so no recalibration pass is needed;
  torch's EMA function would cut the integer step counters down to 1, so those are
  copied. After each epoch both the raw and the averaged weights are validated.
  `epochs` in `run.json` holds both: `validation_loss` and `validation_top1` are the
  raw weights', `averaged_loss` and `averaged_top1` the averaged weights'. Checkpoints
  hold the average, so a resume is exact.
- **Settings:** the named constants are in `ml/config.py`. The run file records them.
- **Data:** it refuses a folder whose card says PARTIAL, or whose train or validation
  shards differ from the manifest. The test split is never opened.
- **Loss:** masked cross-entropy in float32. The mask is in the loss only, so the model
  gives plain logits. Mixed precision is used on a GPU only.
- **Checkpoints:** every 30 minutes and after every epoch, the last two kept, in the
  output folder. Run the same notebook again after a stopped session and it resumes. A
  folder from other settings, data, code or device (CPU or GPU) is refused: use a new
  folder. A validation loss that is not a finite number stops the run.
- **Output folder:** `checkpoint-*.pt`, `best.pt` and `run.json`. `best.pt` holds the
  weights with the lowest validation loss over every epoch and both weight sets (a tie
  goes to the raw weights, then to the earlier epoch). Its `weights` field says `raw` or
  `averaged`, and its `epoch`, `validation_loss` and `validation_top1` are those of the
  weights it holds. `run.json` repeats this under `best`. The run file is the only text
  to bring back. One run holds the folder at a time (`run.lock`, the same lock as the
  data job): a second run is refused, and a lock left by a dead session needs
  `BREAK_LOCK = True` for one run. Interrupting the job cell stops the job.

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
   checkpoint and the parity numbers. A folder that already holds an export of the same
   checkpoint (its SHA-256 equals the one in `export.json`, and both files are the ones
   the record lists and passed parity) is left as it is, so a new session does not make
   the files again.
2. **Maia-2's files.** The notebook downloads the pinned weights, checks each SHA-256 (the
   values in `backend/Dockerfile`, which a test compares) and runs
   `backend/maia_export/export.py` in that project's own locked environment. Maia-2's
   export is not byte for byte the same twice (the same weights gave two different pairs
   of hashes, both passing the fixture), and saved scores are bound to the file's bytes.
   So the two files and `LICENSE-maia2` are exported once and kept in one Drive folder
   (`maia2`), each copied under a temporary name and renamed, the licence last. Every
   later session reuses them when all three are there, and neither downloads nor
   exports. The fixture check still runs every time.
3. **Stockfish.** The notebook downloads the Stockfish 19 release the Dockerfile uses,
   checks its SHA-256 before writing anything, and the job refuses an engine that does
   not call itself Stockfish 19. D27's settings: 250,000 nodes, one thread, 64 MB hash,
   and a time guard of 30 seconds a position. Each position is a new game, numbered
   across the run, so the answers do not depend on order. Stockfish plays first, before
   either model is scored, because its choices depend only on the fixed subsample and
   these settings. The job saves them in the report folder as it goes
   (`stockfish_results.json`, written then renamed every 250 positions), with the
   engine, node limit, thread and hash settings, the subsample seed and a hash of the
   test shards. A rerun in that folder continues from them and refuses a file that does
   not match. It prints the rate and the minutes left every 30 seconds.
4. **Before the test split is opened,** the job checks everything that can fail: that
   our files are the ones `export.json` lists, the benchmark file (it must say Stockfish
   19 at 250,000 nodes), that Maia-2's two files give the fixture's top three within 1e-4,
   and that the engine starts and has the right name. Only then does it open the test
   shards (the train and validation shards are never opened). Then, before the engine
   plays, every saved file (Stockfish's and the four passes) is checked against this
   run, and each one that does not belong is named in one message.
5. **Scoring.** One function scores both models, through `app.maia_encoding`: top-1,
   top-3 and log-loss, macro over the 11 rating groups per time class, per cell, for
   positions where the mover's and the opponent's groups are 2 or more apart, and pooled
   by half-move band and by clock band. Blitz files score blitz rows and rapid files
   rapid rows. It prints the positions done, the rate and the time left every 30
   seconds. Each model's scores on each time class are saved in the report folder
   (`scores-ours-blitz.json` and so on) when that pass ends, with the model file's hash,
   the code zip and the subsample, so a rerun redoes only the passes that did not end.
6. **The whole test split** is scored by default, the same positions for both models.
   `PER_CELL` (at least 10,000) is only for a run that will not fit a session: it takes
   that many positions from each of the 22 cells in a seeded shuffle. Stockfish plays
   the first 500 of each cell's shuffle, so it is compared on positions both models also
   scored.
7. **Report.** `report.txt` in the report folder has the numbers and one verdict per time
   class, in exactly "beats", "within a point" or "worse" (rules in the report itself).
   Only "beats" qualifies for replacing Maia-2 (D73), and it needs the lower end of the
   95% interval of the macro top-1 difference above zero, so a gap that chance could
   have made is not a win. The interval uses paired differences on the same positions,
   with the game as the unit within each rating group. Each class also says whether our
   model meets the accuracy target: macro top-1 of at least 48% and no rating group
   below 44%. The benchmark games (`benchmark_games.json`, in the zip) are never part of
   a verdict. The report is the only text to bring back, and none of it is committed.
8. **Scored once.** A report folder that already holds a report is refused, and so is an
   export that has been scored (the run writes `scored.json` into the export folder
   after the report), and so is exporting into a folder whose export was scored. A
   refusal leaves no folder behind, and the check runs once more just before the report
   is written. A run that died wrote no report and can use its folder again, and
   continues from what it saved there: that is the same scoring, not a second one,
   because the report and `scored.json` still come once, at the end, and saved results
   are used only when they match this run. Saved results never cross folders, and once a
   scoring has finished, no folder can continue an unfinished one. A new export and
   report name are only for a new export from a new training run.

## Validation scoring

`python -m ml.validate` scores Maia-2 and one of our exports on the whole validation
split and reports paired differences (D99). It is run in Colab by
`notebooks/validate.ipynb`, on a CPU runtime, before the test split is ever scored. It
needs no torch (the notebook's export cell does), no Stockfish and no test shard.

- **ONNX files only.** Our export must pass `read_record`, and Maia-2's two files must
  pass the fixture first.
- **Validation is a constant in the code.** No argument names a split, a shard, a
  subsample or a filter. `check_validation` in `ml/folder.py` lists the shards.
- **Order.** Our export is checked, then the validation rows are counted by time class,
  rating group and half-move band and must equal the manifest's `validation|...` counts
  exactly (read from three columns, before any model opens). Then Maia-2's files must
  pass the fixture, and only then are positions read, checked against the counts again,
  and scored. `ml.evaluate`'s helpers do the scoring, saving and resuming.
- **Its own files.** Every name starts with `validation`: `validation-report.txt`, the
  four `validation-scores-*.json` passes (identity: split, shard bytes, model file, zip,
  commit) and `validation.lock`. It writes only in its output folder, never `scored.json`,
  and refuses an output or work folder that overlaps the export, Maia-2 or data folder,
  or an output folder that holds `report.txt`,
  `stockfish_results.json` or `scores-*.json`. A rerun after a dropped session continues
  from the saved passes.
- **The report** says it is the validation split and not a verdict. It prints D84's
  quantities per time class (macro top-1 and top-3 with paired intervals, the lowest
  group, the far positions' macro top-1 with its interval), tables by rating group and
  by half-move band (pooled) with n, both top-1s, the difference and its interval, the
  facts that identify the run, and aggregates only. It prints no verdict words and no
  accuracy-target line.

## torch in the lock

`torch` is pinned exactly in the `train` dependency group of `pyproject.toml` and comes
from PyPI, with no extra index. It is one lock with no conflicting groups: a plain
`uv sync --locked` (the data job) leaves torch out, and `uv sync --locked --group train`
(training, tests and CI) adds it. On a Mac the wheel is CPU only. On Linux, which is
Colab and CI, it is the CUDA 13.2 build, which also runs on a CPU, so CI checks the
packages Colab installs. The PyTorch index also has a CUDA 13.4 build (cu134) and a
CPU build for this release, which the lock does not use. `uv audit` covers every
group, so it checks torch too.
