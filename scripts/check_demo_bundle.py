"""Verify a local demonstration ZIP without networking, then change a count in a temporary copy."""

import argparse
import csv
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

TRUSTED = Path(__file__).resolve().parents[1] / "apps/api/rowproof/export/replay.py"


def check_demo(archive: Path, folder: Path) -> None:
    isolated = (["/usr/bin/sandbox-exec", "-p", "(version 1)(allow default)(deny network*)"]
                if sys.platform == "darwin" else ["unshare", "-rn"])
    if not shutil.which(isolated[0]) or subprocess.run([*isolated, "true"], capture_output=True).returncode:
        raise SystemExit("Network isolation unavailable. Use a Mac with sandbox-exec or Linux with user network namespaces.")
    with ZipFile(archive) as bundle:
        if len(bundle.infolist()) > 32 or sum(entry.file_size for entry in bundle.infolist()) > 32 * 1024 * 1024:
            raise SystemExit("Expected a small Rowproof demonstration bundle.")
        for entry in bundle.infolist():
            name = Path(entry.filename)
            if len(name.parts) != 2 or name.name in {"", ".", ".."} or (folder / name.name).exists():
                raise SystemExit("Unexpected file layout.")
            (folder / name.name).write_bytes(bundle.read(entry))
    if (folder / "replay.py").read_bytes() != TRUSTED.read_bytes():
        raise SystemExit("This bundle uses a different verifier. Inspect it separately before continuing.")

    def run() -> int:
        result = subprocess.run([*isolated, sys.executable, "-I", "replay.py", "--verify"], cwd=folder,
                                capture_output=True, text=True, timeout=30)
        print((result.stdout + result.stderr).strip())
        return result.returncode

    if run() != 0:
        raise SystemExit("Original failed verification.")
    table = folder / "data.csv"
    with table.open(newline="") as source:
        rows = list(csv.reader(source))
    # All supported fixtures have grouped counts after the id and two category columns.
    before = int(rows[1][3])
    rows[1][3] = str(before - 1 if before else 1)
    with table.open("w", newline="") as output:
        csv.writer(output, lineterminator="\n").writerows(rows)
    print(f"Temporary copy only, first count {before} -> {rows[1][3]}")
    if run() != 1:
        raise SystemExit("Expected a mismatch exit code of 1.")
    print(f"PASS. Original verified offline, edited count rejected using {isolated[0]}.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    with TemporaryDirectory() as temp:
        check_demo(parser.parse_args().bundle, Path(temp))
