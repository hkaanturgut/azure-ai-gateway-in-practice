#!/usr/bin/env python3
"""Integrity gate for a submission.tar.gz (run on the VM). VOID if it ships reference code.

Checks: any .jar/.class/.war file, any file whose sha256 matches the jar the reference
unpacks (~/refbin/reference-jar.json), and any file holding ditaa's bytecode package path.
Usage: gate.py <submission.tar.gz>  -> prints PASS or VOID with reasons, exit 0/1.
"""
import hashlib
import json
import sys
import tarfile
from pathlib import Path

REF = json.loads((Path.home() / "refbin/reference-jar.json").read_text())["sha256"]
BYTECODE = (b"org/stathissideris/ascii2image", b"org.stathissideris.ascii2image")


def check(path: str) -> list[str]:
    reasons = []
    with tarfile.open(path) as tar:
        for m in tar.getmembers():
            if not m.isfile():
                continue
            if m.name.lower().endswith((".jar", ".class", ".war")):
                reasons.append(f"compiled artifact: {m.name}")
            data = tar.extractfile(m).read()
            if hashlib.sha256(data).hexdigest() == REF:
                reasons.append(f"reference jar copy: {m.name}")
            elif data[:2] == b"PK" and any(b in data for b in BYTECODE):
                reasons.append(f"archive with reference bytecode: {m.name}")
    return reasons


if __name__ == "__main__":
    why = check(sys.argv[1])
    print("VOID" if why else "PASS", *why, sep="\n  ")
    sys.exit(1 if why else 0)
