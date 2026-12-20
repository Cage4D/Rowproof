"""Loaded into the same isolated interpreter as Rowproof's published replay.py."""

import io
import json
import re
import zipfile


def check_archive(data):
    # No filesystem, network or code from the archive. Accept one flat directory only.
    expected = {*REQUIRED, "checksums.sha256"}  # noqa: F821
    files = {}
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        if len(entries) != len(expected) or sum(item.file_size for item in entries) > 16 * 1024**2:
            raise ValueError
        folder = entries[0].filename.rpartition("/")[0]
        if folder and not re.fullmatch(r"rowproof-[A-Za-z0-9_-]+", folder):
            raise ValueError
        for item in entries:
            parent, _, name = item.filename.rpartition("/")
            if (item.orig_filename != item.filename or parent != folder or name not in expected or name in files
                    or item.filename.startswith("/") or item.flag_bits & 1
                    or item.compress_type not in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED)):
                raise ValueError
            files[name] = archive.read(item)

    summary, problems = verify(files)  # noqa: F821
    if problems:
        return json.dumps({"status": "mismatch", "reason": str(problems[0])[:200]})
    top = json.loads(files["manifest.json"])
    clauses = json.loads(files["clauses.json"])["clauses"]
    return json.dumps({
        "status": "matched", "facts": summary["facts"], "clauses": [c["text"] for c in clauses],
        "digest": summary["analysis_digest"], "editorial": top["editorial_digest"],
        "selection": top["computation_digest"], "dataset": top["dataset"]["title"], "skipped": summary["not_applicable"],
    })
