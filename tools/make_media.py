# /// script
# requires-python = ">=3.11,<3.14"
# dependencies = ["pillow>=10", "numpy", "soundfile", "kokoro-onnx==0.6.1"]
# ///
"""Short narrated metrics video, blog screenshots and the 1200x630 link-preview card.

    uv run tools/make_media.py                    # everything -> video/out/
    uv run tools/make_media.py --stills           # screenshots and card only (no voice, no video)
    uv run tools/make_media.py --voice am_michael # another Kokoro voice

The dashboard shots are agensh/dashboard/app.py's own page, fed with the saved end-of-run state
(evidence/agent-teams/dashboard-state-run2-final.json), so no Azure access is needed.
The voice is Kokoro-82M (Apache-2.0), run locally: no API key. The first run downloads the model
(about 205 MB) to ~/.cache/kokoro. Script: video/narration.md. Needs ffmpeg and Google Chrome.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

from make_video import AMBER, BG, BLUE, FPS, H, OUT, ROOT, W, Replay, font, results_card

CHROME = os.environ.get("CHROME", "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome")
CACHE = Path.home() / ".cache" / "kokoro"
MODEL_URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
MODEL = {"kokoro-v1.0.fp16.onnx": "c1610a859f3bdea01107e73e50100685af38fff88f5cd8e5c56df109ec880204",
         "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d"}
DW, DH, SCALE = 1200, 840, 3  # dashboard layout size in CSS px, and the capture scale
STATE = ROOT / "evidence/agent-teams/dashboard-state-run2-final.json"
NAME = "agent-teams-metrics"


# ---------------------------------------------------------------- stills
def shoot(html: str, name: str, w: int, h: int, scale: int) -> Path:
    page, png = OUT / f"{name}.html", OUT / f"{name}.png"
    page.write_text(html)
    subprocess.run([CHROME, "--headless=new", "--hide-scrollbars", f"--force-device-scale-factor={scale}",
                    f"--window-size={w},{h}", f"--screenshot={png}", page.as_uri()],
                   check=True, capture_output=True, timeout=60, env={**os.environ, "TZ": "UTC"})
    return png


def dashboard() -> Image.Image:
    page = re.search(r'PAGE = """(.*?)"""', (ROOT / "agensh/dashboard/app.py").read_text(), re.S).group(1)
    live = "await (await fetch('/api/state')).json()"
    assert live in page, "the dashboard's fetch call changed; update make_media.py"
    return Image.open(shoot(page.replace(live, STATE.read_text()), "dashboard-full", DW, DH, SCALE)).convert("RGB")


def crop(img, x0, y0, x1, y1):
    return img.crop((x0 * SCALE, y0 * SCALE, x1 * SCALE, y1 * SCALE))


CARD = """<!doctype html><meta charset="utf-8"><style>
*{box-sizing:border-box;margin:0}body{width:1200px;height:630px;overflow:hidden;background:#0b1020;color:#e8edf8;
font-family:Inter,system-ui,sans-serif;position:relative}
.top{padding:40px 48px 0}h1{font-size:68px;line-height:1.05;letter-spacing:-1.5px}h1 span{color:#5b9dff}
p{font-size:27px;color:#aab6d3;margin-top:12px}
.scores{display:grid;grid-template-columns:370px 370px 371px;gap:16px;padding:26px 28px 14px}
.scores div{padding-left:18px;font-size:24px;color:#aab6d3}.scores b{display:block;font-size:74px;line-height:1.05;letter-spacing:-2px;color:#e8edf8}
.scores .win{color:#3ecf8e}.scores .low{color:#f25f5c}
img{position:absolute;left:0;top:352px;width:1200px}
</style><div class="top"><h1>1 coding agent <span>vs</span> a team of 4</h1>
<p>Same model, same token budget · Azure AI Gateway + Microsoft Agensh</p></div>
<div class="scores"><div><b>16.75%</b>tests passed, solo</div><div><b class="win">20.03%</b>tests passed, Codex team</div>
<div><b class="low">3.78%</b>tests passed, Copilot team</div></div><img src="cards.png">"""


def stills():
    d = dashboard()
    crop(d, 0, 88, DW, 590).save(OUT / "cards.png")
    half = lambda im: im.resize((im.width * 2 // SCALE, im.height * 2 // SCALE), Image.LANCZOS)
    half(d).save(OUT / "dashboard.png", optimize=True)
    half(crop(d, 20, 612, 1180, 835)).save(OUT / "gateway-calls.png", optimize=True)
    replay = Replay(json.loads((ROOT / "evidence/agent-teams/run2-timeline.json").read_text()), 60)
    replay.frame(int(45 * 60 / replay.end * (replay.frames - 1))).crop((40, 20, W - 40, 1020)).save(OUT / "replay.png", optimize=True)
    shoot(CARD, "og-card", 1200, 630, 1)
    return d


# ---------------------------------------------------------------- voice
def script() -> dict[str, list[str]]:
    text = re.sub(r"<!--.*?-->", "", (ROOT / "video/narration.md").read_text(), flags=re.S)
    scenes: dict[str, list[str]] = {}
    for line in filter(None, map(str.strip, text.splitlines())):
        if line.startswith("## "):
            scenes[line[3:]] = []
        else:
            scenes[list(scenes)[-1]].append(line)
    assert list(scenes) == list(SCENES), f"narration.md must have these scenes in order: {list(SCENES)}"
    assert len(scenes["replay"]) == 4, "the replay scene needs exactly four lines"
    return scenes


def model_file(name: str) -> str:
    path = CACHE / name
    if not path.exists():
        CACHE.mkdir(parents=True, exist_ok=True)
        part = path.with_suffix(".part")
        subprocess.run(["curl", "-fL", "--progress-bar", "-o", part, MODEL_URL + name], check=True)
        part.rename(path)
    if hashlib.sha256(path.read_bytes()).hexdigest() != MODEL[name]:
        raise SystemExit(f"{path}: checksum mismatch. Delete it and run again.")
    return str(path)


def narrate(scenes, voice, speed):
    """Speak every line; return {scene: (start, end, [(line start, line end, text)])} and the length."""
    import numpy as np
    import soundfile as sf
    from kokoro_onnx import Kokoro
    tts = Kokoro(model_file("kokoro-v1.0.fp16.onnx"), model_file("voices-v1.0.bin"))
    audio, t, times = [], 0.0, {}

    def add(samples, rate):
        nonlocal t
        audio.append(samples)
        t += len(samples) / rate

    for scene, lines in scenes.items():
        start, cues = t, []
        for line in lines:
            samples, rate = tts.create(line, voice=voice, speed=speed, lang="en-us")
            a = t
            add(samples, rate)
            cues.append((a, t, line))
            add(np.zeros(int(rate * 0.28), dtype=np.float32), rate)
        add(np.zeros(int(rate * 0.45), dtype=np.float32), rate)
        times[scene] = (start, t, cues)
    sf.write(OUT / "narration.wav", np.concatenate(audio), rate)
    return times, t


def captions(times):
    def ts(s):
        return f"{int(s // 60):02d}:{s % 60:06.3f}"
    cues = [c for _, _, cs in times.values() for c in cs]
    (OUT / f"{NAME}.vtt").write_text("WEBVTT\n\n" + "\n".join(f"{ts(a)} --> {ts(b)}\n{text}\n" for a, b, text in cues))


# ---------------------------------------------------------------- picture
PAD = 1500  # background margin around the board, so the camera can look past its edges
# Camera moves over the dashboard: (x, y, width) in layout px, 16:9, one stop per caption line;
# marks are (line, x0, y0, x1, y1) boxes that appear with that line.
SCENES = {
    "dashboard": {"cam": [(-147, 0, 1493), (-120, 5, 1440), (-90, 10, 1380)], "marks": []},
    "usage": {"cam": [(4, 84, 800), (396, 84, 800), (396, 84, 800)],
              "marks": [(0, 42, 166, 270, 238), (1, 429, 166, 542, 238), (1, 815, 166, 936, 238),
                        (2, 543, 166, 656, 238), (2, 930, 166, 1043, 238)]},
    "limits": {"cam": [(10, 490, 800), (10, 490, 800), (396, 490, 800)],
               "marks": [(0, 508, 660, 776, 686), (1, 448, 752, 500, 810), (2, 1076, 708, 1130, 796)]},
    "cost": {"cam": [(4, 84, 560), (4, 84, 560)], "marks": [(0, 272, 166, 384, 238)]},
    "replay": None,
    "results": None,
}
REPLAY_MINUTES = [0, 4, 11, 27, 45]  # where the replay stands after each spoken line


def mark(img, boxes, cues, t):
    """Outline each (line, x0, y0, x1, y1) box once its caption line starts."""
    d = ImageDraw.Draw(img)
    for line, *box in boxes:
        q = ease((t - cues[line][0]) / 0.5)
        if q > 0:
            d.rounded_rectangle(box, 14, outline=tuple(int(g + (c - g) * q) for g, c in zip(BG, AMBER)), width=6)
    return img


def moving(cues, t):
    """False once the camera and boxes have settled, so the previous frame can be reused."""
    return any(c[0] - 0.4 <= t <= c[0] + 1.1 for c in cues)


def ease(p):
    p = min(1.0, max(0.0, p))
    return p * p * (3 - 2 * p)


def padded(board):
    big = Image.new("RGB", (board.width + 2 * PAD, board.height + 2 * PAD), board.getpixel((5, board.height - 5)))
    big.paste(board, (PAD, PAD))
    return big


def view(board, rect):
    x, y, w = rect
    k, h = SCALE, w * H / W
    return board.transform((W, H), Image.Transform.EXTENT, (x * k + PAD, y * k + PAD, (x + w) * k + PAD, (y + h) * k + PAD),
                           Image.Resampling.BICUBIC)


def dashboard_frame(board, spec, cues, t):
    n = max(i for i, c in enumerate(cues) if i == 0 or t >= c[0] - 0.4)
    a, b = spec["cam"][max(0, n - 1)], spec["cam"][n]
    p = ease((t - cues[n][0] + 0.4) / 1.4) if n else 1
    x, y, w = rect = tuple(u + (v - u) * p for u, v in zip(a, b))
    img = view(board, rect)
    s = W / w
    return mark(img, [(n, (x0 - x) * s, (y0 - y) * s, (x1 - x) * s, (y1 - y) * s) for n, x0, y0, x1, y1 in spec["marks"]], cues, t)


def results_frame(card, cues, t):
    img = mark(card.copy(), [(0, 880, 320, 1150, 696), (1, 540, 486, 840, 586)], cues, t)
    if t >= cues[3][0]:
        ImageDraw.Draw(img).text((120, 900), "github.com/hkaanturgut/azure-ai-gateway-in-practice", font=font(44, bold=True), fill=BLUE)
    return img


def render(board, times, total):
    replay = Replay(json.loads((ROOT / "evidence/agent-teams/run2-timeline.json").read_text()), 600)
    results = results_card()
    out = OUT / f"{NAME}.mp4"
    ff = subprocess.Popen(
        ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
         "-i", OUT / "narration.wav", "-af", "loudnorm=I=-16:TP=-1.5:LRA=11", "-c:v", "libx264", "-preset", "medium",
         "-crf", "23", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "128k", "-ar", "48000", "-shortest",
         "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    prev, last = None, None
    for f in range(int(total * FPS)):
        t = f / FPS
        scene = next(s for s, (_, end, _) in times.items() if t < end)
        start, _, cues = times[scene]
        if scene == prev and scene != "replay" and not moving(cues, t) and not moving(cues, t - 1 / FPS):
            ff.stdin.write(raw)
            continue
        if scene == "replay":
            stops = [start] + [c[1] for c in cues]
            i = max(k for k in range(4) if t >= stops[k] or k == 0)
            m0, m1 = REPLAY_MINUTES[i], REPLAY_MINUTES[i + 1]
            minute = m0 + (m1 - m0) * min(1, (t - stops[i]) / (stops[i + 1] - stops[i]))
            img = replay.frame(minute * 60 / replay.end * (replay.frames - 1))
        elif scene == "results":
            img = results_frame(results, cues, t)
        else:
            img = dashboard_frame(board, SCENES[scene], cues, t)
        if prev and prev != scene:
            cut = (t, last)
        if prev and t - cut[0] < 0.4:  # cross-fade between scenes
            img = Image.blend(cut[1], img, ease((t - cut[0]) / 0.4))
        else:
            last = img
        if not prev:
            cut = (-9, img)
        prev = scene
        raw = img.tobytes()
        ff.stdin.write(raw)
    ff.stdin.close()
    if ff.wait():
        raise SystemExit("ffmpeg failed")
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stills", action="store_true")
    ap.add_argument("--voice", default="af_heart")
    ap.add_argument("--speed", type=float, default=1.0)
    a = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    board = padded(stills())
    if not a.stills:
        times, total = narrate(script(), a.voice, a.speed)
        captions(times)
        out = render(board, times, total)
        view(board, (-90, 10, 1380)).resize((1280, 720), Image.LANCZOS).save(OUT / f"{NAME}.jpg", quality=88)
        print(f"{out} ({total:.0f} s)")
    print("stills in", OUT)


if __name__ == "__main__":
    main()
