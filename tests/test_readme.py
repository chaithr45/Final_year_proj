"""The README results table is generated from the committed result files and must be up to date."""
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]


def test_readme_results_table_up_to_date():
    r = subprocess.run([sys.executable, str(REPO / "scripts/make_readme.py"), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_readme_links_exist():
    import re
    txt = (REPO / "README.md").read_text()
    for target in re.findall(r"\]\(([^)#]+)\)", txt):
        if target.startswith("http"):
            continue
        assert (REPO / target).exists(), target
