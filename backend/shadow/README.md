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

The script refuses a folder inside the repo, stops a download over 200 MB, keeps a file only when its SHA-256 equals the pin, and checks a file that is already there instead of downloading it again.

## Parity with the official model

```
uv run python -m shadow.parity ~/maia2-weights
```

It checks both files' SHA-256, loads them into the vendored model, and runs every position of `backend/tests/fixtures/maia2_reference.json` through `app.maia_encoding`. Each must give the fixture's top 3 moves in the same order, with chances within 1e-4 (the fixture holds four decimals, so 5e-5 is the most a correct model can differ). It uses 2 threads. It exits with an error on any difference. CI does not run it, because it needs the 186 MB of weights. It runs in the review of the pull request that changes the model code, and at the start of every stage 1 run.
