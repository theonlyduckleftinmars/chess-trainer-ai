import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
CI = BACKEND.parent / ".github" / "workflows" / "ci.yml"
SHA256 = re.compile(r"[0-9a-f]{64}")
DIGEST = re.compile(r"@sha256:[0-9a-f]{64}")
FIXTURE_PATH = "tests/fixtures/maia2_reference.json"
MARKER = "/tmp/maia-checked"  # noqa: S108
WEIGHTS = {
    "blitz": (
        "a23cec36f08807dbd022d08c55a4dda0019f260a",
        "9c9d885ea7e5f035a5127faa948282127ef2bd233fd30082e2c3bb179495e96c",
    ),
    "rapid": (
        "76c5d88b6d3606b06a69a5b0896e9a45caca6b97",
        "88ef1bc05b27b6a2197d4d17b01c6f03a351fb103c49bb8b2376245b1f76c43f",
    ),
}


def stage(name: str) -> str:
    return dockerfile().split(f" AS {name}\n", 1)[1].split("\nFROM ", 1)[0]


def runtime_stage() -> str:
    return stage("runtime")


def check_stage() -> str:
    return stage("maia_check")


def last_stage() -> str:
    return dockerfile().rsplit("\nFROM ", 1)[1]


def final_stage() -> str:
    return runtime_stage() + "\n" + last_stage()


def export_stage() -> str:
    return stage("maia_export")


def dockerfile() -> str:
    return (BACKEND / "Dockerfile").read_text()


def ignored_lines() -> list[str]:
    return [
        line.strip()
        for line in (BACKEND / ".dockerignore").read_text().splitlines()
        if line.strip() and not line.startswith("#")
    ]


def test_the_image_checks_stockfish_against_the_hash_ci_uses() -> None:
    [ci_hash] = re.findall(r"STOCKFISH_SHA256: (\w+)", CI.read_text())
    [image_hash] = re.findall(r"--checksum=sha256:(\w+) \S+stockfish", dockerfile())

    assert SHA256.fullmatch(ci_hash)
    assert image_hash == ci_hash
    assert "stockfish-linux-x86-64-universal.tar.gz" in dockerfile()


def test_every_image_the_build_starts_from_is_pinned_by_digest() -> None:
    text = dockerfile()
    stages = set(re.findall(r" AS (\w+)$", text, re.M))
    sources = re.findall(r"^FROM (\S+)", text, re.M)
    sources += re.findall(r"^COPY --from=(\S+)", text, re.M)
    external = [source for source in sources if source not in stages]

    assert len(external) >= 2
    assert all(DIGEST.search(source) for source in external), external


def test_the_image_installs_locked_runtime_packages_and_runs_as_non_root() -> None:
    text = dockerfile()

    assert "uv sync --locked --no-dev" in text
    user = re.findall(r"^USER (\S+)", text, re.M)
    assert user and user[-1] not in ("root", "0")


def test_only_the_app_and_the_certificate_are_copied_into_the_final_image() -> None:
    final = final_stage()
    copied = re.findall(r"^COPY (?!--from)(\S+) ", final, re.M)

    assert sorted(copied) == ["app/", "certs/"]
    assert not any(src in (".", "./", "*") for src in copied)
    assert not any(
        src.startswith(("tests", "stack_tests", "scripts", ".env", "shadow"))
        for src in copied
    )


def test_the_build_context_is_an_allow_list_that_leaves_out_everything_else() -> None:
    lines = ignored_lines()

    assert lines[0] == "*"
    allowed = {line.removeprefix("!") for line in lines if line.startswith("!")}
    assert allowed == {
        "pyproject.toml",
        "uv.lock",
        ".python-version",
        "app/",
        "certs/",
        "maia_export/",
        FIXTURE_PATH,
    }
    for name in ("tests", "stack_tests", "scripts", ".env", "shadow"):
        assert not any(
            name in allowed_path for allowed_path in allowed - {FIXTURE_PATH}
        )
    assert "shadow" not in dockerfile()


def test_the_certificate_has_a_named_place_the_build_requires() -> None:
    assert "certs/supabase-ca.pem" in dockerfile()
    assert (BACKEND / "certs" / ".gitkeep").is_file()


def test_stockfish_is_extracted_as_the_building_user_not_the_archives_owner() -> None:
    [extract] = re.findall(r"^RUN tar .*$", dockerfile(), re.M)

    assert "--no-same-owner" in extract


def test_the_certificate_check_runs_as_the_app_user() -> None:
    text = dockerfile()
    check = text.index("RUN test -s certs/supabase-ca.pem")

    assert text.rindex("USER app", 0, check) > text.index("COPY certs/")
    assert not re.search(r"^USER root", text[:check], re.M)


def test_the_weights_are_pinned_by_commit_and_checked_against_their_hashes() -> None:
    stage = export_stage()

    for name, (commit, digest) in WEIGHTS.items():
        assert (
            f"ADD --checksum=sha256:{digest} https://huggingface.co/shermansiu/"
            f"maia2-{name}/resolve/{commit}/model.safetensors "
            f"/weights/{name}.safetensors"
        ) in stage
    assert stage.count("ADD ") == 2
    assert "torch.load" not in (BACKEND / "maia_export" / "export.py").read_text()


def test_nothing_in_the_build_takes_an_argument_or_a_secret() -> None:
    text = dockerfile()

    assert not re.search(r"^ARG ", text, re.M)
    assert "type=secret" not in text
    assert "--secret" not in text
    assert "--mount" not in text


def test_the_export_stage_has_its_own_locked_environment_and_only_models_leave() -> (
    None
):
    stage = export_stage()
    final = final_stage()

    assert "uv sync --locked" in stage
    assert "COPY maia_export/pyproject.toml maia_export/uv.lock ./" in stage
    assert re.findall(r"^COPY --from=maia_export (\S+) (\S+)$", final, re.M) == [
        ("/models", "/app/models")
    ]
    assert "maia_export" not in final.replace("--from=maia_export", "")
    assert "RUN /export/.venv/bin/python export.py /weights /models" in stage


def test_the_final_image_pins_the_math_threads() -> None:
    assert re.search(
        r"^ENV .*OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1", final_stage(), re.M
    )


def test_the_models_are_checked_in_a_stage_the_final_image_depends_on() -> None:
    text = dockerfile()
    check = check_stage()
    last = last_stage()

    assert text.count("FROM runtime AS maia_check\n") == 1
    assert text.index("FROM runtime AS maia_check") < text.rindex("\nFROM runtime\n")
    assert f"COPY {FIXTURE_PATH} /tmp/maia2_reference.json\n" in check
    assert (
        f"RUN python -m app.maia_check /tmp/maia2_reference.json && touch {MARKER}"
    ) in check
    assert not re.search(r"^(USER|ENV|WORKDIR) ", check, re.M)
    assert re.findall(r"^COPY --from=maia_check (\S+) (\S+)$", last, re.M) == [
        (MARKER, MARKER)
    ]
    assert "USER app" in runtime_stage()
    assert "maia2_reference" not in runtime_stage() + last
    assert text.count(FIXTURE_PATH) == 1


def test_the_export_lock_is_hashed_for_linux_and_takes_torch_from_the_cpu_index() -> (
    None
):
    folder = BACKEND / "maia_export"
    lock = (folder / "uv.lock").read_text()
    project = (folder / "pyproject.toml").read_text()

    wheels = re.findall(r"\{ url = [^}]*\}", lock)
    assert wheels
    assert all(re.search(r'hash = "sha256:[0-9a-f]{64}"', entry) for entry in wheels)
    assert 'name = "pytorch-cpu"' in project
    assert "explicit = true" in project
    assert 'torch = { index = "pytorch-cpu" }' in project
    assert re.search(r'name = "torch"\nversion = "2\.8\.0\+cpu"', lock)
    assert "nvidia" not in lock
    assert (folder / "export.py").is_file() and (folder / "make_fixture.py").is_file()
    assert not (folder / ".venv").exists() or "maia_export/.venv" in ignored_lines()


def test_ci_checks_the_models_and_that_the_export_tools_are_not_in_the_image() -> None:
    ci = CI.read_text()

    for needed in (
        "/app/models/blitz.onnx",
        "/app/models/rapid.onnx",
        "/app/models/LICENSE-maia2",
        "! -e /app/maia_export",
        "! -e /app/shadow",
        "[ -e /tmp/maia-checked ]",
        '-name "maia2_reference*"',
        "-name torch -o -name maia2 -o -name onnx -o -name safetensors",
        "--entrypoint sha256sum chess-coach-api:ci /app/models/blitz.onnx "
        "/app/models/rapid.onnx",
    ):
        assert needed in ci, needed
    assert ci.count("uv audit") == 1


def test_the_opening_files_sit_inside_the_app_folder_which_the_image_copies_whole() -> (
    None
):
    folder = BACKEND / "app" / "openings_data"

    assert sorted(path.name for path in folder.iterdir()) == [
        "NOTICE.txt",
        "a.tsv",
        "b.tsv",
        "c.tsv",
        "d.tsv",
        "e.tsv",
    ]
    assert "!app/" in ignored_lines()
    assert not [line for line in ignored_lines() if "openings" in line or "tsv" in line]


def test_the_ci_image_check_builds_the_opening_lookup_inside_the_image() -> None:
    check = CI.read_text().split("The image holds only what it should", 1)[1]
    check = check.split("/health answers", 1)[0]

    assert 'python -c "from app.openings import book; book()"' in check
    assert "/app/app/openings_data/NOTICE.txt" in check


def test_the_final_image_turns_onnx_runtimes_telemetry_off_for_every_process() -> None:
    assert re.search(r"^ENV .*\bORT_DISABLE_TELEMETRY=1\b", runtime_stage(), re.M)
    assert "FROM runtime AS maia_check" in dockerfile()
    assert not re.search(r"^ENV ", check_stage(), re.M)
