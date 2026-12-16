"""make_release refuses a release file its own .gitignore hides, before the clone is touched (2.0.2, 2026-11-27:
release/gitignore's *.csv hid archipelago/item_short_names.csv, and promote stopped at `git add` after it had replaced
every file in the public clone)."""
import importlib.util
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

REPO = Path(__file__).resolve().parent.parent
MAKE_RELEASE = REPO / "scripts" / "make_release.py"

# a release leaves out make_release.py (release/allowlist.txt)
pytestmark = pytest.mark.skipif(not MAKE_RELEASE.exists(), reason="no release scripts here")


@pytest.fixture
def make_release(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> ModuleType:
    monkeypatch.syspath_prepend(str(REPO))
    spec = importlib.util.spec_from_file_location("make_release_for_ignored", MAKE_RELEASE)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, spec.name, module)
    spec.loader.exec_module(module)
    monkeypatch.setattr(module, "RELEASE_LOG", tmp_path / "published.log")
    return module


def tree_with(root: Path, files: dict[str, str]) -> Path:
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    return root


def test_a_file_the_gitignore_hides_is_found_and_an_exception_clears_it(make_release: ModuleType,
                                                                       tmp_path: Path) -> None:
    files = {".gitignore": "*.csv\n!docs/flag-names.csv\ntemp/\n", "archipelago/item_short_names.csv": "a",
             "docs/flag-names.csv": "b", "sub/.gitignore": "*.txt\n", "sub/notes.txt": "c", "README.md": "d"}
    tree = tree_with(tmp_path / "tree", files)
    assert make_release.ignored_release_files(tree) == ["archipelago/item_short_names.csv", "sub/notes.txt"]
    assert not make_release.check_ignored(tree).passed
    (tree / ".gitignore").write_text("*.csv\n!docs/flag-names.csv\n!archipelago/item_short_names.csv\n")
    (tree / "sub" / ".gitignore").write_text("*.log\n")
    assert make_release.ignored_release_files(tree) == [] and make_release.check_ignored(tree).passed


def test_publish_refuses_before_the_clone_is_touched(make_release: ModuleType, tmp_path: Path) -> None:
    tree = tree_with(tmp_path / "tree", {".gitignore": "*.csv\n", "names.csv": "a", "README.md": "new"})
    clone = tree_with(tmp_path / "clone", {"README.md": "old"})
    subprocess.run(["git", "init", "-q"], cwd=clone, check=True)
    with pytest.raises(SystemExit, match="names.csv"):
        make_release.publish(tree, clone, "0" * 40, "2026-11-27")
    assert (clone / "README.md").read_text() == "old" and not (clone / "names.csv").exists()
    assert not make_release.RELEASE_LOG.exists()


def test_the_release_template_hides_no_released_file(make_release: ModuleType, tmp_path: Path) -> None:
    """release/gitignore as the public .gitignore, over every path HEAD's release would carry."""
    tracked = subprocess.run(["git", "ls-tree", "-r", "--name-only", "HEAD"], cwd=REPO, capture_output=True,
                             text=True, check=True).stdout.splitlines()
    released = make_release.selected(tracked, make_release.read_allowlist())      # release path -> its source
    tree = tmp_path / "tree"
    for target, source in released.items():
        (tree / target).parent.mkdir(parents=True, exist_ok=True)
        # only the .gitignore files' text matters; release/gitignore becomes the release's own .gitignore
        (tree / target).write_text((REPO / source).read_text() if Path(target).name == ".gitignore" else "")
    assert "*.csv" in (tree / ".gitignore").read_text()
    assert make_release.ignored_release_files(tree) == []
