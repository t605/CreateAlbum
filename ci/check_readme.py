"""Fails when the README points to a file that is not in the repository, such as a missing picture.

Run on a fresh checkout: a file that only exists on one computer is then missing here too.
"""
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
text = (ROOT / "README.md").read_text(encoding="utf-8")
targets = re.findall(r"\]\((?!https?:|#|mailto:)([^)#]+)", text)
missing = [target for target in targets if not (ROOT / target).exists()]
if missing:
    sys.exit("README.md points to files that are not in the repository: " + ", ".join(missing))
print(f"README.md: all {len(targets)} linked files are present")
