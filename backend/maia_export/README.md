# Maia-2 export

This folder turns the Maia-2 weights into the two ONNX files the analysis worker runs. It is only used by the `maia_export` stage of `backend/Dockerfile` and by the one-off fixture script. It is never in the final image, and torch never ships.

- `pyproject.toml` and `uv.lock` are their own uv project, installed with `uv sync --locked`. Every file in the lock is hashed. torch 2.8.0 comes from the PyTorch CPU index, which is marked `explicit`, so no other package can be taken from it. The lock is for Linux x86-64 only, like the image.
- `export.py` reads the weights-only safetensors files and writes `blitz.onnx`, `rapid.onnx` and `LICENSE-maia2`. It never calls `torch.load`, `from_pretrained` or gdown. It stops if the move list is not the 1,880 moves with SHA-256 `35df6667cd1fed1747a4b52b3f76a4662e7241c827d01980e14a88cd60cd4e40`.
- `make_fixture.py` writes `backend/tests/fixtures/maia2_reference.json`, the official PyTorch answers the backend's own encoder and the exported models are checked against.

## Accepted risk

torch 2.8.0 has open advisories, including CVE-2026-24747 in `torch.load`. Nothing here calls `torch.load` except `make_fixture.py` (through `maia2`'s `from_pretrained`), which runs by hand in a container that is thrown away. It downloads each official file into a folder that must be empty, checks its SHA-256 against the official value, and only then lets `maia2` load it. The lock is not audited in CI. `uv audit --locked` for it is pasted once in the pull request that added it. Dependabot will warn about torch there.

## Weights

The image build downloads these with `ADD --checksum`, so a changed file stops the build. They are the Hugging Face copy of the official weights, which Maia-2's MIT license allows, and the repository's `original/model.pt` has the same SHA-256 as the official file.

| Model | File | Commit | SHA-256 |
| --- | --- | --- | --- |
| blitz | `shermansiu/maia2-blitz` `model.safetensors` | `a23cec36f08807dbd022d08c55a4dda0019f260a` | `9c9d885ea7e5f035a5127faa948282127ef2bd233fd30082e2c3bb179495e96c` |
| rapid | `shermansiu/maia2-rapid` `model.safetensors` | `76c5d88b6d3606b06a69a5b0896e9a45caca6b97` | `88ef1bc05b27b6a2197d4d17b01c6f03a351fb103c49bb8b2376245b1f76c43f` |

If Hugging Face is ever gone, the official files are the fallback. This is a manual step with no second code path: put the SHA-256-checked official `.pt` files through `maia2` in a container, save the weights as safetensors, and update the two `ADD` lines.

| Model | Official file | SHA-256 |
| --- | --- | --- |
| blitz | `blitz_model.pt` on Google Drive, id `1X-Z4J3PX3MQFJoa8gRt3aL8CIH0PWoyt` | `5090d5d0d49dc29787c08d13febbed5b2da81a18c2ddcd8a90070cd3b43c44b2` |
| rapid | `rapid_model.pt` on Google Drive, id `1gbC1-c7c0EQOPPAVpGWubezeEW8grVwc` | `65aae8465eed5e65df66a24ea7370715579f9e5435098d06fe18bdb1e267e997` |

Never commit weights or ONNX files, and never download them into `backend/app/`. The worker downloads nothing at run time.

## Get the models for local work

The analysis worker looks in `backend/models/`, which git ignores. Without the files, a development worker stores no Maia lines and a production worker refuses to start. From the repo root:

```sh
docker build --platform linux/amd64 --target maia_export --tag maia-export:dev backend
id=$(docker create --platform linux/amd64 maia-export:dev) && docker cp "$id":/models/. backend/models/ && docker rm "$id"
```

## Make the fixture again

Only when the encoder's contract changes. The script downloads the official weights, which must never go into `backend/app/`, and checks each file's SHA-256 before anything loads it. Give it an empty folder for the weights and a new output file: it stops if the weights folder holds anything or the output file exists, and trusts nothing that was already there. The git-ignored `data/` folder at the repo root is a good place. From `backend/`, after building the image above:

```sh
mkdir -p ../data/maia2 ../data/fixture
docker run --rm --platform linux/amd64 --cpus=2 \
  -v "$PWD/maia_export:/scripts:ro" \
  -v "$PWD/tests/fixtures/benchmark_games.json:/in/benchmark_games.json:ro" \
  -v "$PWD/../data/maia2:/data/maia2" \
  -v "$PWD/../data/fixture:/out" \
  maia-export:dev /export/.venv/bin/python -I /scripts/make_fixture.py \
  /in/benchmark_games.json /out/maia2_reference.json /data/maia2
cp ../data/fixture/maia2_reference.json tests/fixtures/maia2_reference.json && git diff --stat tests/fixtures
rm -r ../data/maia2 ../data/fixture
```

The positions come only from `benchmark_games.json` and from boards written by hand in the script. Never use real players' games. The weights stay in `data/maia2` only until the last line removes them.
