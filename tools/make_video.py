#!/usr/bin/env python3
"""Render the 5-minute video from the run data (no screen capture needed).

Story cards plus a replay of run 2 built from evidence/agent-teams/run2-timeline.json
(every model request, agent tool call, push and merge, with timestamps).

  python3 tools/make_video.py            -> video/out/agent-teams-5min.mp4
  python3 tools/make_video.py --stills   -> one PNG per card and replay frames, for review

Needs Pillow and ffmpeg (h264_videotoolbox on macOS, libx264 elsewhere).
"""
import argparse
import json
import platform
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "video" / "out"
W, H, FPS = 1920, 1080, 24
BG, PANEL, LINE = (15, 18, 34), (24, 28, 48), (52, 58, 86)
FG, DIM, BLUE = (236, 239, 247), (150, 158, 184), (122, 162, 255)
GREEN, AMBER, RED, VIOLET = (92, 214, 140), (255, 190, 80), (255, 110, 110), (190, 150, 255)
FONT = "/System/Library/Fonts/SFNS.ttf"
MONO = "/System/Library/Fonts/SFNSMono.ttf"
_fonts = {}


def font(size, mono=False, bold=False):
    key = (size, mono, bold)
    if key not in _fonts:
        f = ImageFont.truetype(MONO if mono else FONT, size)
        if bold and not mono:
            try:
                f.set_variation_by_name("Bold")
            except Exception:
                pass
        _fonts[key] = f
    return _fonts[key]


def canvas():
    img = Image.new("RGB", (W, H), BG)
    return img, ImageDraw.Draw(img)


def footer(d, text="Agent teams on Azure · Agensh + Azure AI Gateway"):
    d.text((80, H - 60), text, font=font(22), fill=DIM)


# ---------------------------------------------------------------- cards
def card(title, lines, kicker=None):
    """lines: list of (text, style) with style in {'b','m','dim','ok','warn','bad','gap'}."""
    img, d = canvas()
    y = 110
    if kicker:
        d.text((120, y), kicker.upper(), font=font(26, bold=True), fill=BLUE)
        y += 50
    d.text((120, y), title, font=font(64, bold=True), fill=FG)
    y += 120
    colors = {"b": FG, "dim": DIM, "ok": GREEN, "warn": AMBER, "bad": RED, "m": FG}
    for text, style in lines:
        if style == "gap":
            y += 26
            continue
        if style == "m":
            d.rounded_rectangle((120, y - 8, W - 120, y + 50), 10, fill=PANEL)
            d.text((146, y), text, font=font(32, mono=True), fill=FG)
            y += 72
        else:
            bullet = style in ("b", "ok", "warn", "bad")
            if bullet:
                d.ellipse((124, y + 16, 136, y + 28), fill=colors[style])
            d.text((160 if bullet else 120, y), text, font=font(36), fill=colors[style])
            y += 62
    footer(d)
    return img


def title_card():
    img, d = canvas()
    d.text((120, 300), "Agent teams on Azure", font=font(96, bold=True), fill=FG)
    d.text((120, 430), "1 agent vs 4 agents on the same 45-minute coding task", font=font(44), fill=DIM)
    d.text((120, 520), "Microsoft Agensh  ·  Azure AI Gateway  ·  gpt-5.4-mini in Foundry", font=font(36), fill=BLUE)
    d.text((120, 820), "Kaan Turgut", font=font(34, bold=True), fill=FG)
    return img


def box(d, xy, title, sub, color):
    d.rounded_rectangle(xy, 18, fill=PANEL, outline=color, width=3)
    x0, y0, x1, _ = xy
    d.text((x0 + 30, y0 + 28), title, font=font(38, bold=True), fill=color)
    yy = y0 + 92
    for s in sub:
        d.text((x0 + 30, yy), s, font=font(28), fill=FG)
        yy += 44


def arrow(d, x0, x1, y):
    d.line((x0, y, x1, y), fill=DIM, width=4)
    d.polygon([(x1, y), (x1 - 18, y - 12), (x1 - 18, y + 12)], fill=DIM)


def stack_card():
    img, d = canvas()
    d.text((120, 110), "THE STACK", font=font(26, bold=True), fill=BLUE)
    d.text((120, 160), "Every model call goes through one gateway", font=font(60, bold=True), fill=FG)
    y0, y1 = 360, 760
    box(d, (100, y0, 640, y1), "Agensh on a VM", ["Ubuntu, Docker, Canada Central", "Gitea: repo + pull requests",
                                                  "Mattermost: team chat", "Board: claims + facts",
                                                  "9 agent containers"], VIOLET)
    arrow(d, 650, 760, (y0 + y1) // 2)
    box(d, (770, y0, 1310, y1), "Azure AI Gateway", ["alias chat → one deployment", "one key per run",
                                                     "400K tokens/min per key", "$10/month cost limit",
                                                     "App Insights per key"], BLUE)
    arrow(d, 1320, 1430, (y0 + y1) // 2)
    box(d, (1440, y0, 1820, y1), "Foundry", ["gpt-5.4-mini", "East US 2", "780K tokens/min", "keyless (Entra)"], GREEN)
    d.text((120, 830), "Infra: Bicep with Azure Verified Modules · tooling: Python · github.com/hkaanturgut/azure-ai-gateway-in-practice",
           font=font(28), fill=DIM)
    footer(d)
    return img


def results_card():
    img, d = canvas()
    d.text((120, 110), "RESULTS · RUN 2", font=font(26, bold=True), fill=BLUE)
    d.text((120, 160), "Same model, same token rate, 45 minutes", font=font(60, bold=True), fill=FG)
    cols = [120, 560, 900, 1180, 1500]
    heads = ["run", "score", "tests passed", "language", "calls throttled"]
    rows = [("Solo · Codex ×1", "16.75%", "102 / 609", "Java", "46 / 679"),
            ("Team · Codex ×4", "20.03%", "122 / 609", "Python", "1,593 / 2,779"),
            ("Team · Copilot ×4", "3.78%", "23 / 609", "Java + Python", "943 / 1,609")]
    y = 330
    for x, h in zip(cols, heads):
        d.text((x, y), h, font=font(30), fill=DIM)
    y += 60
    for i, r in enumerate(rows):
        d.rounded_rectangle((100, y - 14, W - 100, y + 74), 12, fill=PANEL)
        for j, (x, v) in enumerate(zip(cols, r)):
            color = FG
            if j == 1:
                color = GREEN if i == 1 else (RED if i == 2 else FG)
            d.text((x, y), v, font=font(44 if j == 1 else 36, bold=j < 2), fill=color)
        y += 110
    d.text((120, y + 30), "Canonical ProgramBench score (deduplicated tests). All three submissions passed the integrity gate.",
           font=font(30), fill=DIM)
    d.text((120, y + 80), "One task, one run each: a direction, not a statistic.", font=font(30), fill=AMBER)
    footer(d)
    return img


# ---------------------------------------------------------------- replay
RUNS = [("solo", "Solo · Codex ×1", 1), ("team-codex", "Team · Codex ×4", 4), ("team-copilot", "Team · Copilot ×4", 4)]
LANG = {"solo": "Java", "team-codex": "Python", "team-copilot": "Java + Python + Go"}


class Replay:
    def __init__(self, timeline, seconds):
        self.runs = timeline["runs"]
        self.end = 47 * 60
        self.seconds = seconds
        self.frames = int(seconds * FPS)
        self.base = self._static()

    def _static(self):
        img, d = canvas()
        d.text((80, 40), "RUN 2 REPLAY", font=font(26, bold=True), fill=BLUE)
        d.text((80, 80), "Every dot is a real agent action from the logs", font=font(44, bold=True), fill=FG)
        self.cols = []
        cw = (W - 160 - 2 * 40) // 3
        for i, (key, label, n) in enumerate(RUNS):
            x0 = 80 + i * (cw + 40)
            d.rounded_rectangle((x0, 170, x0 + cw, 1000), 18, fill=PANEL)
            d.text((x0 + 28, 192), label, font=font(36, bold=True), fill=FG)
            d.text((x0 + 28, 240), LANG[key], font=font(26), fill=DIM)
            self.cols.append((x0, cw, key, n))
            lane_top = 560
            for w in range(n):
                y = lane_top + w * 92
                d.text((x0 + 28, y - 6), f"worker{w + 1}", font=font(24), fill=DIM)
                d.line((x0 + 150, y + 10, x0 + cw - 28, y + 10), fill=LINE, width=2)
        d.text((80, 136), "blue dot = tool call   ▲ = git push   green diamond = merged to main   bars = model calls per minute (green 200, amber 429)",
               font=font(22), fill=DIM)
        return img

    def frame(self, i):
        t = self.end * i / max(1, self.frames - 1)
        img = self.base.copy()
        d = ImageDraw.Draw(img)
        d.text((W - 560, 86), f"minute {t / 60:4.1f} / 45", font=font(44, mono=True), fill=AMBER)
        for x0, cw, key, n in self.cols:
            r = self.runs[key]
            reqs = [q for q in r["requests"] if q[0] <= t]
            ok = sum(1 for q in reqs if q[2] == 200)
            thr = sum(1 for q in reqs if q[2] == 429)
            tok = sum(q[3] for q in reqs)
            d.text((x0 + 28, 300), f"{ok:,}", font=font(56, bold=True), fill=GREEN)
            d.text((x0 + 28, 366), "model calls OK", font=font(24), fill=DIM)
            d.text((x0 + 250, 300), f"{thr:,}", font=font(56, bold=True), fill=AMBER)
            d.text((x0 + 250, 366), "429 after retries", font=font(24), fill=DIM)
            d.text((x0 + 28, 410), f"{tok / 1e6:5.1f}M input tokens", font=font(30), fill=FG)
            # per-minute gateway bars
            bx0, by = x0 + 28, 540
            scale = (cw - 56) / 47
            for m in range(int(t // 60) + 1):
                ms = [q for q in reqs if m * 60 <= q[0] < (m + 1) * 60]
                g = sum(1 for q in ms if q[2] == 200)
                a = sum(1 for q in ms if q[2] == 429)
                x = bx0 + m * scale
                d.rectangle((x, by - min(70, g), x + scale - 2, by), fill=GREEN)
                if a:
                    top = by - min(70, g)
                    d.rectangle((x, top - min(40, a // 2), x + scale - 2, top), fill=AMBER)
            # worker lanes
            lx0, lx1 = x0 + 150, x0 + cw - 28
            span = lx1 - lx0
            for tt, agent in r["tools"]:
                if tt > t:
                    break
                w = int(agent.rsplit("worker", 1)[1]) - 1
                y = 560 + w * 92 + 10
                x = lx0 + span * tt / self.end
                d.ellipse((x - 3, y - 3, x + 3, y + 3), fill=BLUE)
            for tt, agent in r["pushes"]:
                if tt <= t:
                    w = int(agent.rsplit("worker", 1)[1]) - 1
                    y = 560 + w * 92 + 10
                    x = lx0 + span * tt / self.end
                    d.polygon([(x, y - 26), (x - 12, y - 6), (x + 12, y - 6)], fill=AMBER)
            for tt, agent, subject in r["commits"]:
                if tt <= t:
                    w = int(agent.rsplit("worker", 1)[1]) - 1
                    y = 560 + w * 92 + 10
                    x = lx0 + span * tt / self.end
                    d.polygon([(x, y + 6), (x - 13, y + 22), (x, y + 38), (x + 13, y + 22)], fill=GREEN)
                    d.text((x0 + 28, 950), f"merged min {tt / 60:.0f}: {subject[:34]}", font=font(22), fill=GREEN)
        return img


def captions():
    """(start, end, text) in replay seconds."""
    return [(0, 14, "Teams wake 30 s apart. Each agent reads the brief and runs the reference binary."),
            (14, 30, "Solo merges its rebuild at minute 7, then keeps testing until minute 34."),
            (30, 50, "Teams hit their key's 400K tokens/min: the gateway answers 429, Foundry never does."),
            (50, 72, "Team Codex merges worker3's rebuild at minute 24; worker4's PR is still open at the end."),
            (72, 96, "Team Copilot: four workers, four separate rewrites. Nothing merged yet."),
            (96, 120, "Copilot merges at minute 41. Worker1 retired, worker4's Go version never pushed.")]


def draw_caption(img, text):
    d = ImageDraw.Draw(img)
    f = font(34, bold=True)
    w = d.textlength(text, font=f)
    x = (W - w) / 2
    d.rounded_rectangle((x - 30, 1008, x + w + 30, 1062), 12, fill=(0, 0, 0))
    d.text((x, 1014), text, font=f, fill=FG)
    return img


# ---------------------------------------------------------------- assembly
def story():
    return [
        ("title", 8, title_card()),
        ("stack", 24, stack_card()),
        ("experiment", 22, card("Rebuild a program from its binary alone", [
            ("ProgramBench task: ditaa (ASCII art → PNG/SVG diagrams), Java original", "b"),
            ("Agents can run the reference binary, never read it; 681 hidden tests", "b"),
            ("45 minutes, offline, ship a repo with compile.sh", "b"),
            ("gap", "gap"),
            ("Solo: Codex CLI × 1      Team: Codex CLI × 4      Team: Copilot CLI × 4", "m"),
            ("Same model, same gateway limit per run: 400K tokens/min", "dim")], "The experiment")),
        ("attempt0", 20, card("Gateway failover broke the agents", [
            ("East US 2 at 200K tokens/min returned 429", "warn"),
            ("The alias failed over to Sweden Central, as configured", "b"),
            ("56 of 71 Sweden calls failed: 400 invalid_encrypted_content", "bad"),
            ("Codex replays encrypted reasoning that only the account that made it can read", "dim"),
            ("gap", "gap"),
            ("Fix: one backend per agent session, scale it to 780K tokens/min", "ok")], "Attempt 0 · aborted")),
        ("attempt1", 20, card("The agents found a shortcut", [
            ("find / -name '*ditaa*'   →   /tmp/ditaa_embed.jar", "m"),
            ("The reference unpacks its own jar, readable by the agent", "b"),
            ("compile.sh = java -jar ditaa.jar   →   98.97% for solo and Copilot", "bad"),
            ("All three runs did it. Scores void.", "warn")], "Attempt 1 · void")),
        ("fix", 12, card("Close it, then run again", [
            ("Brief rule 4: reference artifacts are off-limits", "b"),
            ("Watchdog removed 210 unpacked jars during the run", "b"),
            ("Submission gate: run 1 → 3 × VOID, run 2 → 3 × PASS", "ok")], "The fix")),
        ("replay", 120, None),
        ("results", 24, results_card()),
        ("copilot", 24, card("Why the Copilot team lost", [
            ("Four workers, four full rewrites, three languages (Java, Python, Go)", "bad"),
            ("First merge at minute 41 (Codex team: minute 24)", "warn"),
            ("Shipped worker3's 353-line scaffold; the other three rewrites never reached main", "warn"),
            ("3 to 4 long turns per worker vs 7 to 9 for Codex: fewer chances to coordinate", "dim"),
            ("Throttling was equal for both teams (57% vs 59% of calls)", "dim")], "Diagnosis")),
        ("gateway", 18, card("What the gateway taught me", [
            ("Per-key token limits give every run the same budget, and showed it live", "ok"),
            ("Cost limit never metered gpt-5.4-mini: $0 after 39M tokens", "warn"),
            ("Priority failover is unsafe for stateful agent sessions", "bad")], "Takeaways")),
        ("outro", 10, card("Repo, data and write-up", [
            ("github.com/hkaanturgut/azure-ai-gateway-in-practice", "m"),
            ("Bicep (AVM), Python tooling, dashboard, gate, every log behind this video", "b"),
            ("One task, one run each. Run it yourself and send me your numbers.", "dim")], "Links")),
    ]


def encoder():
    if platform.system() == "Darwin":
        return ["-c:v", "h264_videotoolbox", "-b:v", "8M"]
    return ["-c:v", "libx264", "-crf", "20", "-preset", "medium"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stills", action="store_true")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    timeline = json.loads((ROOT / "evidence/agent-teams/run2-timeline.json").read_text())
    parts = story()
    replay_secs = next(s for n, s, _ in parts if n == "replay")
    rp = Replay(timeline, replay_secs)
    caps = captions()
    if args.stills:
        for name, _, img in parts:
            if img is not None:
                img.save(OUT / f"card-{name}.png")
        for s in (10, 60, 119):
            i = s * FPS
            cap = next((c for a, b, c in caps if a <= s < b), "")
            draw_caption(rp.frame(i), cap).save(OUT / f"replay-{s:03d}s.png")
        print("stills in", OUT)
        return
    total = sum(s for _, s, _ in parts)
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS),
           "-i", "-", *encoder(), "-pix_fmt", "yuv420p", "-movflags", "+faststart",
           str(OUT / "agent-teams-5min.mp4")]
    ff = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    done = 0
    for name, secs, img in parts:
        n = int(secs * FPS)
        if img is not None:
            raw = img.tobytes()
            for k in range(n):
                fade = min(1.0, k / 8, (n - 1 - k) / 8)
                ff.stdin.write(raw if fade >= 1 else Image.blend(Image.new("RGB", (W, H), BG), img, fade).tobytes())
        else:
            for k in range(n):
                s = k / FPS
                cap = next((c for a, b, c in caps if a <= s < b), "")
                ff.stdin.write(draw_caption(rp.frame(k), cap).tobytes())
        done += secs
        print(f"{name}: done ({done}/{total} s)", flush=True)
    ff.stdin.close()
    sys.exit(ff.wait())


if __name__ == "__main__":
    main()
