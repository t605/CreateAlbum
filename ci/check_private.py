"""Fails when a file of the repository holds a path on someone's own computer or an e-mail address."""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PATTERNS = {
    "a user folder": re.compile(r"[A-Za-z]:\\+Users\\+[A-Za-z0-9._-]+"),
    "a path on a data drive": re.compile(r"\b[D-Z]:\\+[A-Za-z_]"),
    "an e-mail address": re.compile(r"(?<![\w.+-])(?!noreply@)[\w.+-]+@(?!users\.noreply\.)[\w-]+(\.[\w-]+)*\.[A-Za-z]{2,}"),
}
SKIP = ("licenses/",)   # third-party licence texts


def tracked() -> list[str]:
    out = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, check=True, capture_output=True).stdout
    return [name for name in out.decode("utf-8").split("\0") if name and not name.startswith(SKIP)]


found = []
for name in tracked():
    data = (ROOT / name).read_bytes()
    if b"\0" in data:   # pictures and other binary files
        continue
    for number, line in enumerate(data.decode("utf-8", "replace").splitlines(), start=1):
        found += [f"{name}:{number}: {kind}" for kind, pattern in PATTERNS.items() if pattern.search(line)]
if found:
    sys.exit("Personal data in the repository:\n" + "\n".join(found))
print("No personal paths or e-mail addresses in the repository.")
