import re
from pathlib import Path

BACKEND = Path(__file__).resolve().parents[1]
CI = BACKEND.parent / ".github" / "workflows" / "ci.yml"
SHA256 = re.compile(r"[0-9a-f]{64}")
DIGEST = re.compile(r"@sha256:[0-9a-f]{64}")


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
    [image_hash] = re.findall(r"--checksum=sha256:(\w+)", dockerfile())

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
    final = dockerfile().rsplit("\nFROM ", 1)[1]
    copied = re.findall(r"^COPY (?!--from)(\S+) ", final, re.M)

    assert sorted(copied) == ["app/", "certs/"]
    assert not any(src in (".", "./", "*") for src in copied)
    assert not any(
        src.startswith(("tests", "stack_tests", "scripts", ".env")) for src in copied
    )


def test_the_build_context_is_an_allow_list_that_leaves_out_everything_else() -> None:
    lines = ignored_lines()

    assert lines[0] == "*"
    allowed = {line.removeprefix("!") for line in lines if line.startswith("!")}
    assert allowed == {"pyproject.toml", "uv.lock", ".python-version", "app/", "certs/"}
    for name in ("tests", "stack_tests", "scripts", ".env"):
        assert not any(name in allowed_path for allowed_path in allowed)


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
