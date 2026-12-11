# Chess Coach shadow bot

A separate uv project, like `backend/maia_export/` and `backend/ml/`. Nothing here goes into the API image: `backend/.dockerignore` leaves it out and CI checks that `/app/shadow` is absent. It never imports `backend/ml`, `maia2`, `einops` or `onnxruntime`, and a test pins that. The lock is hashed and covers Linux x86-64 and macOS arm64. torch 2.15.0 comes from PyPI on macOS and from the PyTorch CPU index on Linux (marked `explicit`), so no NVIDIA libraries are locked.

## Checks

```
cd backend/shadow
uv sync --locked
uv run ruff check . && uv run ruff format --check .
uv run mypy .
uv run pytest --cov
uv audit --locked --preview-features audit-command
```

The tests use tiny random weights and download nothing. The package puts `backend/` on the path, so it can import `app.maia_encoding`, `app.judging` and `app.vocab`, the same modules `backend/ml` uses. A test pins that list.

## Maia-2's model code

`shadow/maia2_model.py` holds the six model classes of `maia2/main.py` from <https://github.com/CSSLab/maia2> at commit `230d982b1d5dece7d6c94945a5b9a09b3f4246c9` (tag v0.11.0), under the MIT license in `LICENSE-maia2` and at the top of the file. The only change is the two `rearrange` calls, now `reshape` and `permute`. To see that, compare the file from `class BasicBlock` on with lines 304 to 521 of upstream's `maia2/main.py` at that commit. Its `main.py` is byte for byte the one on upstream's main on Dec 2, 2026.

Weights load through `load_model` with `load_state_dict(..., strict=True)` from safetensors files. Nothing calls `torch.load`, `from_pretrained` or gdown. `tests/fixtures/state_keys.json` lists the 114 keys, shapes and types of the released weights, and CI checks the model's state dict against it.

## Weights

The two safetensors files are the Hugging Face copies `backend/maia_export/README.md` pins, with the same commits and SHA-256. A test checks that the pins here equal the ones in `backend/Dockerfile`. Put them outside the repo, in a folder that holds nothing else:

```
uv run python -m shadow.weights ~/maia2-weights
```

The script refuses a folder inside the repo or any other git checkout (it looks for a `.git` entry in the folder and each parent, so a differently cased path or a second clone is caught too), stops a download over 200 MB, keeps a file only when its SHA-256 equals the pin, and checks a file that is already there instead of downloading it again.

## Parity with the official model

```
uv run python -m shadow.parity ~/maia2-weights
```

It checks both files' SHA-256, loads them into the vendored model, and runs every position of `backend/tests/fixtures/maia2_reference.json` through `app.maia_encoding`. Each must give the fixture's top 3 moves in the same order, with chances within 1e-4 (the fixture holds four decimals, so 5e-5 is the most a correct model can differ). It uses 2 threads. It exits with an error on any difference. CI does not run it, because it needs the 186 MB of weights. It runs in the review of the pull request that changes the model code, and at the start of every stage 1 run.

## Stage 1 experiment

`shadow/experiment.py` tries two ways to make Maia-2 fit one player's moves, and measures the better of them once on that player's newest games (D121 to D126, and the ruling's conditions 46 to 57). Both start from stock Maia-2 and change nothing in its network:

- **R** picks the one of Maia-2's 11 rating groups that gives the player's training moves the lowest log-loss.
- **E** learns one 128-number vector in place of the self rating embedding, starting from R's group: Adam, a small L2 pull toward the start, and an early stop on the inner validation log-loss. The opponent half is always Maia-2's group for the real opponent, as in the app.

The baseline is plain Maia-2 with the player's own group in each game. The export file, the weights folder and the report folder are all outside the repo. The run is one process on the CPU with two threads (`parity.THREADS`).

### Commands for the owner's Mac

Once, after the pull request is merged:

```
cd ~/projects/chess-trainer-ai/backend/shadow
git switch main && git pull
uv sync --locked
uv run python -m shadow.weights ~/maia2-weights
```

In the app, Settings, "Download my data". The file lands in `~/Downloads` as `chess-coach-export-YYYY-MM-DD.json`. Keep it there: the command refuses a path inside any git checkout, for the export and for the report folder.

First, count only. It reads the export, prints counts, loads no weights and fits nothing:

```
uv run --locked python -m shadow.experiment ~/Downloads/chess-coach-export-YYYY-MM-DD.json --count-only
```

It prints, for `blitz` (bullet and blitz games) and `rapid` (rapid, classical and correspondence): the games, the positions from half-move 11, whether the family meets the 150-game floor, and the games and positions the newest 20% would hold out. Only a family with 150 games or more is fitted. The floor is not lowered.

Then, only when a family meets the floor:

```
uv run --locked python -m shadow.experiment ~/Downloads/chess-coach-export-YYYY-MM-DD.json --weights ~/maia2-weights --out ~/shadow-stage1
```

It does these in order:

1. Checks both weight files against their SHA-256 and the official answers in `backend/tests/fixtures/maia2_reference.json` (`parity.verify`, through `parity.require_agreement`). On any difference it stops before it reads the export.
2. Reads `games` from the export. A row that is not a whole game of the app's shape with legal moves, or that has no user move from half-move 11, is counted as not usable and never read further.
3. Per family, splits by date: the newest 20% of games are held out, the newest 10% of the rest are inner validation, the rest train. Below 150 games it prints "Not enough games yet". If the held-out games are under 30 or hold under 1,000 positions it prints "too few games to tell". Neither case fits anything or takes a look.
4. Fits R on the training games and E on them, lets the inner validation games choose (the lower log-loss, R on a tie), and scores the chosen shadow and the baseline on the held-out games.
5. Writes `~/shadow-stage1/report.json`, prints the same JSON, and writes one `look-FAMILY-KEY.json` file per family it scored.

Progress goes to stderr. Only the printed report goes back to the chat.

### One look

The key of a `look-*.json` file is a hash of the family, the held-out games and the code version (a hash of `shadow/*.py`). A run whose key already has a file prints the stored report and scores nothing. The file is written only after the held-out figures exist. Do not delete one. New games change the held-out set, and any change to the code under `shadow/` changes the code version, so each starts a new look, as the ruling's condition 56 says. If a `look-*.json` file cannot be read, the run stops and names it.

### The report

All of it is aggregates. It holds no username, game ID, date or move.

| Field | Meaning |
| --- | --- |
| `code_version`, `settings` | The code hash (12 characters) and every fixed constant, including E's Adam settings |
| `unusable_rows` | Rows of the export's `games` that could not be used |
| `families.<family>.games` | `usable`, `train`, `inner`, `held_out` |
| `families.<family>.positions` | `train`, `inner`, `held_out` (from half-move 11) and `held_out_from_first_move` |
| `verdict` | `Not enough games yet`, `too few games to tell`, `better` or `not shown to be better` |
| `chosen`, `rating_group` | `rating` or `embedding`, and R's group, 0 (under 1100) to 10 |
| `inner_validation` | Both methods' inner log-loss, E's updates run and the update of its best vector. These are the only figures of the method that was not chosen |
| `held_out` | From half-move 11: `positions`, `baseline` and `shadow` (`top1` and `top3` in percent, `log_loss` in nats), and `difference` (shadow minus baseline) for each, as `mean`, `low` and `high` |
| `held_out_from_first_move` | The same figures with the player's first 10 half-moves included. No verdict rests on them |

The interval is 95%, paired, with the game as the unit: each game contributes the sum of its differences, the mean is over positions, the variance is the cluster-robust one over games, and the width uses Student's t with games minus one degrees of freedom. The shadow is `better` only if there are at least 30 held-out games and 1,000 positions, the low end of the top-1 difference is above zero, and the top-3 difference is not below zero. Otherwise it is `not shown to be better`.

### Fixed settings

They are constants in `shadow/fit.py`, fixed before any run and never tuned on any player's held-out games: Adam with a learning rate of 0.01, an L2 pull of 0.001 on the squared distance from the start, batches of 256 training positions, 100 to 400 updates, an inner validation check every 20 updates, a stop after 60 updates without a better check (not before update 100), and seed 0.
