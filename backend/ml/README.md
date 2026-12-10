# Chess Coach move-prediction data and training

A separate uv project, like `backend/maia_export/`. Nothing here goes into the API image.

## Checks

```
cd backend/ml
uv sync --locked
uv run ruff check . && uv run ruff format --check .
uv run mypy .
uv run pytest --cov
uv audit --locked --preview-features audit-command
```

The tests put `backend/` on the path and import five modules from `backend/app/`:
`maia_encoding`, `judging`, `game_check`, `limits` and `vocab`. A test pins that list.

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
