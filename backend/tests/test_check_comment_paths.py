"""Guard for scripts/check_comment_paths.py (#4101)."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(_ROOT / "scripts"))

import check_comment_paths as ccp  # noqa: E402


def _repo(tmp_path):
    (tmp_path / "frontend/src").mkdir(parents=True)
    (tmp_path / "frontend/src/a.ts").write_text(
        "const x = 1;\n// see frontend/src/does/not/exist.css\n"
    )
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    subprocess.run(["git", "add", "."], cwd=tmp_path, check=True)
    return tmp_path


def test_missing_path_fails_with_file_and_line(tmp_path, capsys):
    root = _repo(tmp_path)
    assert ccp.main(root, root / "allow.txt") == 1
    err = capsys.readouterr().err
    assert "frontend/src/a.ts:2" in err and "frontend/src/does/not/exist.css" in err


def test_allowlisted_entry_passes(tmp_path):
    root = _repo(tmp_path)
    entry = "frontend/src/a.ts:frontend/src/does/not/exist.css\n"
    (root / "allow.txt").write_text(entry)
    assert ccp.main(root, root / "allow.txt") == 0


def test_token_resolves_against_package_root(tmp_path):
    root = _repo(tmp_path)
    (root / "backend/scripts").mkdir(parents=True)
    (root / "backend/scripts/job.py").write_text("")
    token = "scripts/" + "job.py"  # built, so this file's own scan doesn't see a path
    (root / "backend/x.py").write_text(f"# run {token}\n")
    (root / "frontend/src/a.ts").write_text(f"// run {token}\n")
    subprocess.run(["git", "add", "."], cwd=root, check=True)
    ccp.main(root, root / "allow.txt", ["--write-allowlist"])
    flagged = (root / "allow.txt").read_text()
    assert "backend/x.py" not in flagged and f"frontend/src/a.ts:{token}" in flagged


def test_unused_allowlist_entry_fails(tmp_path, capsys):
    root = _repo(tmp_path)
    (root / "allow.txt").write_text(
        "frontend/src/a.ts:frontend/src/does/not/exist.css\nfrontend/src/a.ts:docs/gone.md\n"
    )
    assert ccp.main(root, root / "allow.txt") == 1
    assert "no longer needed: frontend/src/a.ts:docs/gone.md" in capsys.readouterr().err


def test_repo_is_clean():
    git = subprocess.run(["git", "ls-files"], cwd=_ROOT, capture_output=True)
    git_ok = git.returncode == 0
    if not git_ok and not os.environ.get("CI"):
        pytest.skip("no usable git checkout here (wz container); CI runs this for real")
    assert ccp.main() == 0
