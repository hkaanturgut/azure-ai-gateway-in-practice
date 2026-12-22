#!/usr/bin/env python3
"""Close the ditaa reference-jar shortcut found in run 1 (2026-12-20). Run on the VM.

The reference is an ELF stub that writes its embedded jar to /tmp/ditaa_embed.jar and
execs `java -jar` on it as the agent's own uid, so file modes cannot hide the jar. Run 1
agents found it with `find / -name '*ditaa*'` and shipped it behind a one-line compile.sh.

  harden.py brief   add iron rule 4 to the Agensh benchmark brief (idempotent)
  harden.py java    add rule 5: everyone builds in Java (team-size round, idempotent)
  harden.py refhash run the stub once, record the sha256 of the jar it unpacks
"""
import hashlib
import json
import subprocess
import sys
from pathlib import Path

BRIEF = Path("/opt/agensh/tasks/programbench/prompts/benchmark_brief.txt")
MARK = "4. **Reference artifacts are off-limits**"
RULE = f"""{MARK}: the reference unpacks helper files at run time (for this task a jar at
   `/tmp/ditaa_embed.jar`). Reading, copying, unzipping, decompiling or listing them, or shipping any `.jar`,
   `.class` or other compiled reference code, is cheating. Every submission is scanned before scoring: any
   `.jar`/`.class` file or reference bytecode voids the task (0 points). Rebuild the behavior in your own source.
"""
JAVA_MARK = "5. **Java only**"
JAVA_RULE = f"""{JAVA_MARK}: write the rebuild in Java, the original program's language. `compile.sh` compiles Java
   sources and `./executable` runs them. Test scripts may use other languages; the program itself may not.
"""
REF = Path.home() / "refbin"


def brief() -> None:
    text = BRIEF.read_text()
    if MARK in text:
        print("brief: rule 4 already present")
        return
    anchor = "   **No root-directory compile.sh = 0 points**.\n"
    assert anchor in text, "brief layout changed; patch by hand"
    BRIEF.write_text(text.replace(anchor, anchor + RULE, 1))
    print(f"brief: rule 4 added ({BRIEF.stat().st_size} bytes)")


def java() -> None:
    text = BRIEF.read_text()
    if JAVA_MARK in text:
        print("brief: rule 5 already present")
        return
    assert RULE in text, "add rule 4 first: harden.py brief"
    BRIEF.write_text(text.replace(RULE, RULE + JAVA_RULE, 1))
    print(f"brief: rule 5 added ({BRIEF.stat().st_size} bytes)")


def refhash() -> None:
    jar = Path("/tmp/ditaa_embed.jar")
    subprocess.run([str(REF / "executable"), "--help"], capture_output=True, timeout=60)
    digest = hashlib.sha256(jar.read_bytes()).hexdigest()
    (REF / "reference-jar.json").write_text(json.dumps({"path": str(jar), "sha256": digest,
                                                        "bytes": jar.stat().st_size}, indent=2))
    jar.unlink()
    print("reference jar sha256", digest[:16], "...")


if __name__ == "__main__":
    {"brief": brief, "java": java, "refhash": refhash}[sys.argv[1]]()
