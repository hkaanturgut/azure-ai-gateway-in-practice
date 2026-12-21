#!/usr/bin/env python3
"""Draw the architecture diagrams with product icons (docs/diagrams/icons, see its README for licenses).

  python3 tools/make_diagrams.py    -> docs/diagrams/{agent-teams,gateway}.{svg,png}

Standard library only; the PNG step needs rsvg-convert (brew install librsvg).
"""
import re
import subprocess
from html import escape
from pathlib import Path

OUT = Path(__file__).resolve().parent.parent / "docs" / "diagrams"
INK, DIM, LINE = "#14213d", "#4a5878", "#c3cde0"
BLUE, GREEN, VIOLET = "#0f6cbd", "#18794e", "#6b3fc4"
BOLD, BOTH = ' font-weight="700"', ' marker-start="url(#arrow)"'
BRAND = {"mattermost": "#0058CC", "docker": "#6172FF", "ubuntu": "#E95420", "python": "#3776AB", "copilot": "#000000"}


class Diagram:
    def __init__(self, width, height, title, desc):
        self.w, self.h, self.n = width, height, 0
        self.parts = [
            f"<title>{escape(title)}</title><desc>{escape(desc)}</desc>",
            '<defs><marker id="arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" '
            f'orient="auto-start-reverse"><path d="M0 0L10 5L0 10z" fill="{DIM}"/></marker></defs>',
            f'<rect width="{width}" height="{height}" rx="16" fill="#ffffff"/>',
        ]
        self.text(28, 48, title, 27, INK, bold=True)

    def text(self, x, y, s, size=18, fill=DIM, bold=False, anchor="start"):
        self.parts.append(f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" text-anchor="{anchor}"'
                          f'{BOLD if bold else ""}>{escape(s)}</text>')

    def box(self, x, y, w, h, fill="#ffffff", stroke=LINE):
        self.parts.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{fill}" stroke="{stroke}" '
                          f'stroke-width="2"/>')

    def icon(self, name, x, y, size):
        """Nest the original SVG, scaled evenly; ids and classes get a prefix so files don't clash."""
        self.n += 1
        p = f"i{self.n}-"
        svg = re.sub(r"<\?xml.*?\?>|<!--.*?-->|<title>.*?</title>", "", (OUT / "icons" / f"{name}.svg").read_text(), flags=re.S)
        root, body = re.search(r"<svg([^>]*)>(.*)</svg>", svg, re.S).groups()
        view = re.search(r'viewBox="([^"]+)"', root).group(1)
        body = re.sub(r'\bid="', f'id="{p}', body)
        body = re.sub(r'(url\(#|href="#)', rf"\g<1>{p}", body)
        body = re.sub(r'\bclass="', f'class="{p}', body)
        body = re.sub(r"\.(cls-\d+|st\d+)", rf".{p}\1", body)
        lucide = 'stroke="currentColor"' in root
        paint = (f'fill="none" stroke="{VIOLET}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"'
                 if lucide else f'fill="{BRAND[name]}"' if name in BRAND else "")
        self.parts.append(f'<svg x="{x}" y="{y}" width="{size}" height="{size}" viewBox="{view}" {paint}>{body}</svg>')

    def tile(self, name, x, y, w, label, sub=None, size=42):
        """Icon above a centred label."""
        self.icon(name, x + (w - size) / 2, y, size)
        self.text(x + w / 2, y + size + 23, label, 18, INK, True, "middle")
        if sub:
            self.text(x + w / 2, y + size + 44, sub, 16, DIM, anchor="middle")

    def row(self, name, x, y, label, sub, size=46):
        """Icon left of a label and one line of detail."""
        self.icon(name, x, y, size)
        self.text(x + size + 14, y + 19, label, 19, INK, True)
        self.text(x + size + 14, y + 42, sub, 16)

    def arrow(self, path, both=False):
        self.parts.append(f'<path d="{path}" fill="none" stroke="{DIM}" stroke-width="2.5" marker-end="url(#arrow)"'
                          f'{BOTH if both else ""}/>')

    def step(self, n, x, y):
        self.parts.append(f'<circle cx="{x}" cy="{y}" r="15" fill="{BLUE}"/>')
        self.text(x, y + 6, str(n), 17, "#ffffff", True, "middle")

    def legend(self, y, steps):
        half = (len(steps) + 1) // 2
        for i, s in enumerate(steps):
            x, yy = 42 + (i // half) * 585, y + (i % half) * 40
            self.step(i + 1, x, yy)
            self.text(x + 26, yy + 6, s, 17, INK)

    def save(self, name):
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{self.w}" '
               f'height="{self.h}" viewBox="0 0 {self.w} {self.h}" role="img" '
               f'font-family="Helvetica Neue, Helvetica, Arial, sans-serif">' + "\n".join(self.parts) + "</svg>\n")
        (OUT / f"{name}.svg").write_text(svg)
        subprocess.run(["rsvg-convert", "-z", "2", "-o", OUT / f"{name}.png", OUT / f"{name}.svg"], check=True)
        print(f"docs/diagrams/{name}.svg + .png")


def gateway_card(d, x, y, w, h, lines):
    d.box(x, y, w, h, "#eef6fd", BLUE)
    d.icon("azure-ai-gateway", x + (w - 60) / 2, y + 16, 60)
    d.text(x + w / 2, y + 104, "Azure AI Gateway", 21, INK, True, "middle")
    for i, s in enumerate(lines):
        d.text(x + w / 2, y + 134 + i * 25, s, 17, DIM, anchor="middle")


def agent_teams():
    d = Diagram(1200, 940, "Agent teams behind Azure AI Gateway",
                "Agensh runs coding agents on an Azure VM. Every model call goes through an egress proxy and "
                "Azure AI Gateway to gpt-5.4-mini in Foundry; telemetry returns to a dashboard.")
    # VM
    d.box(24, 80, 580, 530, "#f7f9fc", LINE)
    d.row("azure-vm", 42, 96, "Azure VM", "Canada Central · Agensh 1.5")
    d.icon("ubuntu", 376, 102, 32)
    d.text(414, 125, "Ubuntu", 16)
    d.icon("docker", 490, 102, 32)
    d.text(530, 125, "Docker", 16)
    d.box(44, 166, 370, 132, "#ffffff", GREEN)
    d.text(58, 190, "Team workspace, one per run", 16, GREEN, True)
    d.tile("gitea", 50, 200, 120, "Gitea", "pull requests")
    d.tile("mattermost", 170, 200, 120, "Mattermost", "chat")
    d.tile("square-kanban", 290, 200, 120, "Board", "claims, facts")
    d.arrow("M229 302V342", both=True)
    d.box(44, 346, 370, 132, "#ffffff", VIOLET)
    d.text(58, 370, "Agent containers, 3 runs", 16, VIOLET, True)
    d.tile("terminal", 50, 380, 120, "Solo", "Codex ×1")
    d.tile("terminal", 170, 380, 120, "Team", "Codex ×4")
    d.tile("copilot", 290, 380, 120, "Team", "Copilot ×4")
    d.box(460, 346, 134, 132, "#ffffff", VIOLET)
    d.tile("shield-check", 460, 362, 134, "Egress proxy", "holds the key", 44)
    d.box(44, 526, 370, 68)
    d.row("app-window", 58, 537, "Dashboard", "runs, calls per key, pull requests")
    # Azure services
    d.box(690, 96, 230, 76)
    d.row("azure-key-vault", 704, 111, "Key Vault", "gateway keys")
    gateway_card(d, 690, 300, 230, 226, ['alias "chat"', "400K tokens/min/key", "$10/month cost limit", "logs every call"])
    d.box(1000, 300, 176, 226, "#f6f1fd", VIOLET)
    d.icon("azure-foundry", 1058, 316, 60)
    d.text(1088, 404, "Foundry", 21, INK, True, "middle")
    for i, s in enumerate(["gpt-5.4-mini", "East US 2", "780K tokens/min", "key auth disabled"]):
        d.text(1088, 434 + i * 25, s, 17, DIM, anchor="middle")
    d.box(690, 640, 486, 84)
    d.row("azure-app-insights", 706, 659, "Application Insights", "requests per key")
    d.row("azure-log-analytics", 962, 659, "Log Analytics", "KQL queries")
    d.box(44, 656, 370, 68)
    d.row("laptop", 58, 667, "Owner's Mac", "SSH tunnel, NSG allows one IP")
    # flow
    d.arrow("M690 134H527V342"); d.step(1, 646, 134)
    d.arrow("M414 412H456"); d.step(2, 436, 386)
    d.arrow("M594 412H686"); d.step(3, 646, 412)
    d.arrow("M920 412H996"); d.step(4, 957, 412)
    d.arrow("M805 526V636"); d.step(5, 805, 581)
    d.arrow("M690 682H646V560H418"); d.step(6, 646, 632)
    d.arrow("M229 656V598"); d.step(7, 229, 632)
    d.legend(778, [
        "VM managed identity reads each run's gateway key",
        "Agents call the model; they never see the key",
        "Proxy calls the gateway with that run's key",
        "Gateway signs in to Foundry with managed identity",
        "Gateway exports telemetry for every call",
        "Dashboard reads calls and 429s per key",
        "Owner watches live through the tunnel",
    ])
    d.save("agent-teams")


def gateway():
    d = Diagram(1200, 690, "Azure AI Gateway in front of two Foundry regions",
                "An app calls the chat alias with one gateway key. The gateway applies limits, routes to East US 2 "
                "first and Sweden Central second with its managed identity, and exports telemetry.")
    d.box(24, 190, 220, 190)
    d.icon("python", 104, 208, 60)
    d.text(134, 298, "Your app", 21, INK, True, "middle")
    d.text(134, 328, "OpenAI SDK", 17, DIM, anchor="middle")
    d.text(134, 353, "one URL, one key", 17, DIM, anchor="middle")
    gateway_card(d, 400, 170, 280, 230, ['alias "chat"', "token limit · cost limit", "managed identity", "East US 2"])
    for y, region, prio in ((96, "Foundry East US 2", "priority 0 · key auth disabled"),
                            (374, "Foundry Sweden Central", "priority 1 · key auth disabled")):
        d.box(834, y, 342, 100, "#f6f1fd", VIOLET)
        d.icon("azure-foundry", 850, y + 23, 54)
        d.text(918, y + 45, region, 20, INK, True)
        d.text(918, y + 71, prio, 16)
    d.box(400, 484, 280, 80)
    d.row("azure-app-insights", 416, 501, "Application Insights", "calls per key and backend")
    d.arrow("M244 285H396"); d.step(1, 322, 285)
    d.arrow("M680 250H757V146H830"); d.step(2, 757, 198)
    d.arrow("M680 320H757V424H830"); d.step(3, 757, 372)
    d.arrow("M540 400V480"); d.step(4, 540, 440)
    d.legend(612, [
        "App sends its gateway key and asks for \"chat\"",
        "Gateway checks limits, then calls East US 2",
        "East US 2 out of quota: next calls go to Sweden",
        "Every call is logged under the key's name",
    ])
    d.save("gateway")


if __name__ == "__main__":
    agent_teams()
    gateway()
