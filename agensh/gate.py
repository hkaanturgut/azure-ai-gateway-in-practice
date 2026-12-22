#!/usr/bin/env python3
"""Integrity gate for a submission.tar.gz (run on the VM). VOID if it ships reference code.

Checks: any .jar/.class/.war file, any file whose sha256 matches the jar the reference
unpacks (~/refbin/reference-jar.json), and any file holding ditaa's bytecode package path.
With --java (team-size round) it also voids a submission whose program isn't mostly Java.
Usage: gate.py [--java] <submission.tar.gz>  -> prints PASS or VOID with reasons, exit 0/1.
"""
import hashlib
import json
import sys
import tarfile
from collections import Counter
from pathlib import Path

BYTECODE = (b"org/stathissideris/ascii2image", b"org.stathissideris.ascii2image")


CODE = {".java", ".py", ".go", ".c", ".cc", ".cpp", ".rs", ".js", ".ts", ".rb", ".pl", ".kt", ".scala"}


def check(path: str, java: bool = False) -> list[str]:
    ref = json.loads((Path.home() / "refbin/reference-jar.json").read_text())["sha256"]
    reasons, code = [], Counter()
    with tarfile.open(path) as tar:
        for m in tar.getmembers():
            if not m.isfile():
                continue
            if m.name.lower().endswith((".jar", ".class", ".war")):
                reasons.append(f"compiled artifact: {m.name}")
            data = tar.extractfile(m).read()
            p = Path(m.name.lower())
            if p.suffix in CODE and not {"test", "tests"} & set(p.parts):
                code[p.suffix] += len(data)
            if hashlib.sha256(data).hexdigest() == ref:
                reasons.append(f"reference jar copy: {m.name}")
            elif data[:2] == b"PK" and any(b in data for b in BYTECODE):
                reasons.append(f"archive with reference bytecode: {m.name}")
    if java and (not code or code.most_common(1)[0][0] != ".java"):
        reasons.append(f"not a Java rebuild: {dict(code)} bytes of source by type")
    return reasons


if __name__ == "__main__":
    why = check(sys.argv[-1], java="--java" in sys.argv[1:-1])
    print("VOID" if why else "PASS", *why, sep="\n  ")
    sys.exit(1 if why else 0)
