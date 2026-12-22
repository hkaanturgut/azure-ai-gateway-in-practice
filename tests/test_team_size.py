"""Local checks for the team-size round tooling; nothing here touches Azure or the VM.

    python3 -m unittest discover tests
"""
import http.server
import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AGENSH = ROOT / "agensh"
sys.path.insert(0, str(AGENSH))
import gate  # noqa: E402
import sweep  # noqa: E402

TASK = sweep.TASK


def git(cwd, *args, bare=False):
    env = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t",
           "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    return subprocess.run(["git", "-C", str(cwd), *args], env=env, check=True, capture_output=True, text=True).stdout.strip()


def tarball(path: Path, files: dict[str, str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tarfile.open(path, "w:gz") as tar:
        for name, text in files.items():
            info = tarfile.TarInfo(name)
            info.size = len(text)
            tar.addfile(info, io.BytesIO(text.encode()))


class Metrics(unittest.TestCase):
    def test_cost_counts_cached_input_at_the_cached_price(self):
        self.assertAlmostEqual(sweep.cost_usd(2_000_000, 1_000_000, 1_000_000), 0.75 + 0.075 + 4.5)

    def test_waiting_runs_from_refusal_to_the_same_agents_next_answer(self):
        calls = [(0, "a", 200), (10, "a", 429), (15, "a", 429), (20, "b", 200), (40, "a", 200), (50, "b", 503), (55, "b", 503)]
        self.assertEqual(sweep.refused_seconds(calls), 30 + 5)

    def test_run_2_refusals_match_the_published_timeline(self):
        runs = json.loads((ROOT / "evidence/agent-teams/run2-timeline.json").read_text())["runs"]
        waits = {k: sweep.refused_seconds([(t, a, s) for t, a, s, *_ in r["requests"]]) / 60 for k, r in runs.items()}
        self.assertLess(waits["solo"], waits["team-codex"])
        self.assertLess(waits["team-codex"], 4 * 46)

    def test_merge_time(self):
        ev = [{"event": "tool.begin", "call": 1, "tool": "git fetch && git rebase origin/main", "at_ms": 1000},
              {"event": "tool.end", "call": 1, "at_ms": 6000},
              {"event": "tool.begin", "call": 2, "tool": "git merge-base HEAD main", "at_ms": 7000},
              {"event": "tool.begin", "call": 3, "tool": "javac Main.java", "at_ms": 7000}]
        self.assertEqual(sweep.merge_seconds(ev), (1, 5.0))

    def test_main_at_reads_merges_not_the_seed(self):
        log = [(0, "seed0"), (5, "seed"), (100, "x"), (2000, "y")]
        self.assertIsNone(sweep.main_at(log, 10, 90))
        self.assertEqual(sweep.main_at(log, 10, 910), "x")


class Round(unittest.TestCase):
    """A finished round of four runs in a temporary home, scored with a stand-in evaluator."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        (self.home / "refbin").mkdir()
        (self.home / "refbin/reference-jar.json").write_text('{"sha256": "0"}')
        scripts = self.home / "agensh/tasks/programbench/scripts"
        scripts.mkdir(parents=True)
        (scripts / "pbench_submission.py").write_text(
            "import subprocess, sys, pathlib\na = dict(zip(sys.argv[2::2], sys.argv[3::2]))\n"
            "d = pathlib.Path(a['--out-dir']) / a['--task']; d.mkdir(parents=True)\n"
            "subprocess.run(['git', '-C', a['--from-dir'], 'archive', '--format=tar.gz', '-o', "
            "str(d / 'submission.tar.gz'), 'HEAD'], check=True)\n")
        (scripts / "lib_eval_slots.sh").write_text('pbench_evaluate() { echo evaluated >> "$4"; }\n')
        fake_bin = self.home / "bin"
        fake_bin.mkdir()
        (fake_bin / "uv").write_text('#!/bin/sh\necho "  CANONICAL-KEPT   120/609 = 19.70"\n')
        (fake_bin / "uv").chmod(0o755)
        self.env = {**os.environ, "HOME": str(self.home), "AGENSH": str(self.home / "agensh"),
                    "PATH": f"{fake_bin}:{os.environ['PATH']}"}
        for run in sweep.RUNS:
            self.finished_run(run, late=run == "codex-8")

    def finished_run(self, run, late=False):
        rid = f"{run}-20261222T000000Z"
        (self.home / f"run-id-{run}").write_text(rid)
        traj = self.home / "pbench-trajectories" / f"{TASK}.single-node.{rid}"
        data = traj / "data-root"
        work = self.home / f"work-{run}"
        work.mkdir()
        git(work, "init", "-q", "-b", "main")
        shas = []
        for body in ("seed", "class A {}", "class A { int b; }"):
            (work / "A.java").write_text(body)
            git(work, "add", ".")
            git(work, "commit", "-q", "-m", body)
            shas.append(git(work, "rev-parse", "HEAD"))
        repo = data / sweep.REPO
        repo.parent.mkdir(parents=True)
        git(work, "clone", "-q", "--bare", str(work), str(repo))
        t0 = 1_000_000
        first = t0 + (20 if late else 5) * 60
        log = self.home / "round" / rid / "main.tsv"
        log.parent.mkdir(parents=True)
        log.write_text(f"{t0 - 60}\t{shas[0]}\n{first}\t{shas[1]}\n{t0 + 40 * 60}\t{shas[2]}\n")
        usage = {"input_tokens": 1_000_000, "cached_input_tokens": 900_000, "output_tokens": 10_000}
        (data / "usage").mkdir()
        (data / "usage/usage.jsonl").write_text("".join(json.dumps(r) + "\n" for r in (
            {"ts": t0, "agent": "w1", "status": 200, "usage": usage},
            {"ts": t0 + 60, "agent": "w1", "status": 429, "usage": None},
            {"ts": t0 + 120, "agent": "w1", "status": 200, "usage": usage})))
        (data / "acp/w1").mkdir(parents=True)
        (data / "acp/w1/events.jsonl").write_text("")
        tarball(traj / "out/submission.tar.gz", {"A.java": "class A { int b; }"})

    def run_script(self, *cmd):
        return subprocess.run(cmd, env=self.env, capture_output=True, text=True)

    def test_score_and_report(self):
        p = self.run_script("bash", str(AGENSH / "score-round.sh"))
        self.assertEqual(p.returncode, 0, p.stderr)
        p = self.run_script("python3", str(AGENSH / "sweep.py"), "report")
        self.assertEqual(p.returncode, 0, p.stderr)
        rep = json.loads((self.home / "round/report.json").read_text())
        self.assertEqual([r["agents"] for r in rep.values()], [1, 2, 4, 8])
        one, eight = rep["codex-1"], rep["codex-8"]
        self.assertEqual(one["scores"]["15"]["passed"], 120)
        self.assertEqual(eight["scores"]["15"], {"passed": 0, "score": 0.0, "nothing_merged": True})
        self.assertEqual(eight["scores"]["30"]["passed"], 120)
        self.assertAlmostEqual(one["cost_usd"], 0.38, places=2)  # 0.2M new + 1.8M cached + 20K out = $0.375
        self.assertEqual(one["waiting_agent_minutes"], 1.0)
        self.assertIn("120 / 609", p.stdout)
        # Minutes 15 and 30 hold the same commit for codex-1, so it is exported and scored once.
        self.assertFalse((self.home / "round/codex-1-20261222T000000Z/m30").exists())

    def test_missing_run_is_reported_not_hidden(self):
        (self.home / "run-id-codex-2").unlink()
        self.assertEqual(self.run_script("bash", str(AGENSH / "score-round.sh")).returncode, 1)
        p = self.run_script("python3", str(AGENSH / "sweep.py"), "report")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("INCOMPLETE", p.stderr)

    def test_void_submission_gets_no_score(self):
        traj = self.home / "pbench-trajectories" / f"{TASK}.single-node.codex-4-20261222T000000Z"
        tarball(traj / "out/submission.tar.gz", {"main.py": "print(1)"})
        self.run_script("bash", str(AGENSH / "score-round.sh"))
        p = self.run_script("python3", str(AGENSH / "sweep.py"), "report")
        rep = json.loads((self.home / "round/report.json").read_text())
        self.assertIn("not a Java rebuild", rep["codex-4"]["scores"]["45"]["error"])
        self.assertIn("no score", p.stdout)


class Loadtest(unittest.TestCase):
    def test_finds_the_ceiling_and_never_prints_the_key(self):
        served, lock = [], threading.Lock()

        class Model(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                with lock:
                    ok = len(served) < 5
                    if ok:
                        served.append(1)
                body = json.dumps({"usage": {"input_tokens": 1000, "output_tokens": 0,
                                             "input_tokens_details": {"cached_tokens": 1000}}} if ok else {}).encode()
                self.send_response(200 if ok else 429)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Model)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        with tempfile.TemporaryDirectory() as tmp:
            env, out = Path(tmp) / "env", Path(tmp) / "out.json"
            env.write_text(f"LLM_UPSTREAM=http://127.0.0.1:{server.server_port}\nLLM_UPSTREAM_TOKEN=sekret\n")
            p = subprocess.run([sys.executable, str(AGENSH / "loadtest.py"), "--callers", "1,2", "--step-seconds", "1.5",
                                "--prompt-words", "50", "--env", str(env), "--out", str(out)],
                               capture_output=True, text=True, timeout=30)
            self.assertEqual(p.returncode, 0, p.stderr)
            result = json.loads(out.read_text())
        self.assertTrue(result["reached_limit"])
        self.assertEqual(result["steps"][0]["ok"], 5)
        self.assertNotIn("sekret", p.stdout + p.stderr + json.dumps(result))


class Brief(unittest.TestCase):
    def test_java_rule_follows_rule_4_once(self):
        import harden
        with tempfile.TemporaryDirectory() as tmp:
            harden.BRIEF = Path(tmp) / "brief.txt"
            harden.BRIEF.write_text("3. x\n   **No root-directory compile.sh = 0 points**.\n\n## The first step\n")
            for step in (harden.brief, harden.java, harden.brief, harden.java):
                step()
            text = harden.BRIEF.read_text()
        self.assertEqual(text.count(harden.JAVA_MARK), 1)
        self.assertLess(text.index(harden.MARK), text.index(harden.JAVA_MARK))
        self.assertLess(text.index(harden.JAVA_MARK), text.index("## The first step"))


if __name__ == "__main__":
    unittest.main()
