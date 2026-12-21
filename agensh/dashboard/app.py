# /// script
# requires-python = ">=3.11"
# dependencies = ["fastapi>=0.115", "uvicorn>=0.32", "azure-identity>=1.19", "httpx>=0.27"]
# ///
"""Live dashboard for the Agensh runs behind Azure AI Gateway.

Runs on the VM, bound to 127.0.0.1:8080 (reach it through tools/tunnel.py):

    WS_CUSTOMER_ID=<log analytics workspace id> AZURE_CLIENT_ID=<vm identity client id> \
      uv run agensh/dashboard/app.py

DASH_ROUND=size shows the team-size round (Codex with 1, 2, 4 and 8 agents) instead of the first three runs;
DASH_SINCE sets where the gateway counts start and DASH_LIMIT the per-key limit in the page text.

Data, all read-only:
  * Agensh   tasks/programbench/scripts/team_status.py <profile> --json   (every 10 s per run)
             containers, per-agent activity, tokens (from the run's egress-proxy), board, PRs
  * Gateway  Log Analytics (AppRequests / AppDependencies) with the VM's managed identity (60 s)
             calls and 200/429/403 per run key, which Foundry region served
  * Cost     x-cost-per-month-consumed from one tiny probe per run key every 2 min (16 tokens)
  * Feeds    latest Mattermost posts and Gitea pull requests per run (15 s), read server-side with
             the stack's admin account from the run's profile file, like team_status.py does
"""
from __future__ import annotations

import asyncio
import json
import os
SINCE = os.environ.get('DASH_SINCE', '2026-12-20T18:31:00Z')
import subprocess
import time
from pathlib import Path

import httpx
import uvicorn
from azure.identity import ManagedIdentityCredential
from fastapi import FastAPI
from fastapi.responses import HTMLResponse, JSONResponse

AGENSH = Path("/opt/agensh")
RUNS = {
    "solo": {"label": "Solo · Codex ×1", "profile": "pbench-single-node-ditaa-solo"},
    "team-codex": {"label": "Team · Codex ×4", "profile": "pbench-single-node-ditaa-team-codex"},
    "team-copilot": {"label": "Team · Copilot ×4", "profile": "pbench-single-node-ditaa-team-copilot"},
}
if os.environ.get("DASH_ROUND") == "size":
    RUNS = {f"codex-{n}": {"label": f"Codex ×{n}", "profile": f"pbench-single-node-ditaa-codex-{n}"}
            for n in (1, 2, 4, 8)}
LIMIT = os.environ.get("DASH_LIMIT", "400K tokens/min, $10/month")
WS = os.environ.get("WS_CUSTOMER_ID", "")
state: dict = {"runs": {}, "gateway": {}, "regions": {}, "cost": {}, "feeds": {}, "updated": {}}
cred = ManagedIdentityCredential(client_id=os.environ.get("AZURE_CLIENT_ID"))


def run_start(run: str) -> int | None:
    f = Path.home() / f"run-id-{run}"
    if not f.exists():
        return None
    stamp = f.read_text().strip().rsplit("-", 1)[-1]  # e.g. 20261220T140803Z
    try:
        return int(time.mktime(time.strptime(stamp, "%Y%m%dT%H%M%SZ")) - time.timezone)
    except ValueError:
        return None


async def poll_teams() -> None:
    while True:
        for run, meta in RUNS.items():
            p = await asyncio.to_thread(
                subprocess.run,
                ["python3", "tasks/programbench/scripts/team_status.py", meta["profile"], "--json"],
                cwd=AGENSH, capture_output=True, text=True, timeout=60)
            try:
                s = json.loads(p.stdout)
            except ValueError:
                s = {"errors": {"status": (p.stderr or p.stdout)[-300:]}}
            s["started_at"] = run_start(run)
            state["runs"][run] = s
        state["updated"]["teams"] = int(time.time())
        await asyncio.sleep(10)


KQL_CALLS = """
AppRequests | where TimeGenerated > todatetime('__SINCE__') and Name has 'models/openai'
| extend key = tostring(Properties['Subscription Name'])
| summarize calls=count(), ok=countif(ResultCode=='200'), throttled=countif(ResultCode=='429'),
            blocked=countif(ResultCode=='403'), p50=round(percentile(DurationMs,50)) by key
"""
KQL_REGIONS = """
AppDependencies | where TimeGenerated > todatetime('__SINCE__') and Target has 'cognitiveservices'
| extend region = iff(Target has 'primary', 'East US 2', iff(Target has 'secondary', 'Sweden Central', Target))
| summarize calls=count(), ok=countif(ResultCode=='200'), throttled=countif(ResultCode=='429') by region
"""
KQL_CALLS = KQL_CALLS.replace("__SINCE__", SINCE)
KQL_REGIONS = KQL_REGIONS.replace("__SINCE__", SINCE)


async def kql(client: httpx.AsyncClient, query: str) -> list[dict]:
    token = (await asyncio.to_thread(cred.get_token, "https://api.loganalytics.io/.default")).token
    r = await client.post(f"https://api.loganalytics.io/v1/workspaces/{WS}/query",
                          headers={"Authorization": f"Bearer {token}"}, json={"query": query}, timeout=30)
    r.raise_for_status()
    t = r.json()["tables"][0]
    cols = [c["name"] for c in t["columns"]]
    return [dict(zip(cols, row)) for row in t["rows"]]


async def poll_gateway() -> None:
    async with httpx.AsyncClient() as client:
        while True:
            if WS:
                try:
                    state["gateway"] = {r["key"]: r for r in await kql(client, KQL_CALLS)}
                    state["regions"] = {r["region"]: r for r in await kql(client, KQL_REGIONS)}
                    state["updated"]["gateway"] = int(time.time())
                except Exception as e:  # keep the page alive; show the error
                    state["updated"]["gateway_error"] = str(e)[:200]
            await asyncio.sleep(60)


async def poll_cost() -> None:
    async with httpx.AsyncClient() as client:
        while True:
            for run in RUNS:
                env = Path.home() / f".pbench-upstream-{run}.env"
                if not env.exists():
                    continue
                kv = dict(l.split("=", 1) for l in env.read_text().splitlines() if "=" in l)
                try:
                    r = await client.post(
                        kv["LLM_UPSTREAM"] + "/v1/responses", timeout=30,
                        headers={"Authorization": f"Bearer {kv['LLM_UPSTREAM_TOKEN']}"},
                        json={"model": "chat", "input": "ok", "max_output_tokens": 16})
                    state["cost"][run] = {"status": r.status_code,
                                          "usd_month": r.headers.get("x-cost-per-month-consumed"),
                                          "region": r.headers.get("x-ms-region")}
                except httpx.HTTPError as e:
                    state["cost"][run] = {"status": type(e).__name__}
            await asyncio.sleep(120)


def profile(run: str) -> dict:
    f = AGENSH / f".env.{RUNS[run]['profile']}"
    out = {}
    for line in f.read_text().splitlines():
        k, sep, v = line.partition("=")
        if sep and not k.startswith("#"):
            out[k.strip()] = v.strip()
    return out


async def run_feeds(client: httpx.AsyncClient, run: str) -> dict:
    v = profile(run)
    feed: dict = {"chat": [], "pulls": []}
    # Gitea pull requests
    try:
        repo = v.get("REPOS", "main").split(",")[0]
        r = await client.get(
            f"http://localhost:{v['EDGE_HTTP_PORT']}/api/v1/repos/{v['ORG_NAME']}/{repo}/pulls",
            params={"state": "all", "limit": 8, "sort": "recentupdate"},
            auth=(v["GITEA_ADMIN_USER"], v["GITEA_ADMIN_PASSWORD"]), timeout=10)
        feed["pulls"] = [{"n": x["number"], "title": x["title"][:90], "by": x["user"]["login"],
                          "state": "merged" if x.get("merged") else x["state"]} for x in r.json()]
    except Exception as e:
        feed["pulls_error"] = type(e).__name__
    # Mattermost posts
    try:
        mm = f"http://localhost:{v['EDGE_MM_PORT']}/api/v4"
        login = await client.post(f"{mm}/users/login", timeout=10, json={
            "login_id": v["MATTERMOST_ADMIN_USER"], "password": v["MATTERMOST_ADMIN_PASSWORD"]})
        h = {"Authorization": f"Bearer {login.headers['Token']}"}
        posts = []
        # System-admin list: every public/private channel, joined or not.
        for ch in (await client.get(f"{mm}/channels", params={"per_page": 200}, headers=h)).json():
            if True:
                pl = (await client.get(f"{mm}/channels/{ch['id']}/posts", params={"per_page": 10}, headers=h)).json()
                for pid in pl.get("order", []):
                    x = pl["posts"][pid]
                    if x.get("type"):  # system messages
                        continue
                    posts.append({"t": x["create_at"], "uid": x["user_id"], "ch": ch["display_name"],
                                  "msg": x["message"][:160]})
        posts.sort(key=lambda x: -x["t"])
        posts = posts[:6]
        ids = list({x["uid"] for x in posts})
        names = {}
        if ids:
            names = {u["id"]: u["username"] for u in (await client.post(f"{mm}/users/ids", json=ids, headers=h)).json()}
        feed["chat"] = [{"t": x["t"] // 1000, "by": names.get(x["uid"], "?"), "ch": x["ch"], "msg": x["msg"]} for x in posts]
    except Exception as e:
        feed["chat_error"] = type(e).__name__
    return feed


async def poll_feeds() -> None:
    async with httpx.AsyncClient() as client:
        while True:
            for run in RUNS:
                if (state["runs"].get(run) or {}).get("services_running"):
                    state["feeds"][run] = await run_feeds(client, run)
            await asyncio.sleep(15)


app = FastAPI()


@app.on_event("startup")
async def start() -> None:
    for job in (poll_teams, poll_gateway, poll_cost, poll_feeds):
        asyncio.create_task(job())


@app.get("/api/state")
async def api_state() -> JSONResponse:
    return JSONResponse({"runs_meta": RUNS, **state, "now": int(time.time())})


@app.get("/", response_class=HTMLResponse)
async def index() -> str:
    return PAGE


PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>Agent teams · live</title>
<style>
:root{--bg:#0b1020;--card:#131a2e;--line:#24304f;--mute:#8a97b8;--ok:#3ecf8e;--warn:#f5a524;--bad:#f25f5c;--acc:#5b9dff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:#e8edf8;font:15px/1.4 Inter,system-ui,sans-serif}
header{display:flex;justify-content:space-between;align-items:center;padding:16px 28px;border-bottom:1px solid var(--line)}
h1{font-size:20px;margin:0}h1 span{color:var(--acc)}.sub{color:var(--mute);font-size:13px}
.grid{display:grid;grid-template-columns:repeat(__COLS__,1fr);gap:16px;padding:16px 28px}
.card{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:16px}
.card h2{font-size:16px;margin:0 0 4px}.big{font-size:30px;font-weight:700}
.kpis{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin:12px 0}.kpi{background:#0f1528;border-radius:8px;padding:8px}
.kpi b{display:block;font-size:20px}.kpi i{font-style:normal;color:var(--mute);font-size:12px}
table{width:100%;border-collapse:collapse;font-size:13px}td,th{padding:5px 4px;border-bottom:1px solid var(--line);text-align:left}
th{color:var(--mute);font-weight:500}.dot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:6px}
.ok{color:var(--ok)}.warn{color:var(--warn)}.bad{color:var(--bad)}.bg-ok{background:var(--ok)}.bg-warn{background:var(--warn)}.bg-bad{background:var(--bad)}.bg-mute{background:var(--mute)}
.wide{grid-column:1/-1}h3{font-size:13px;color:var(--mute);margin:14px 0 6px;font-weight:600}.msg{font-size:13px;padding:6px 0;border-bottom:1px solid var(--line)}.flow{font:13px ui-monospace,Menlo,monospace;color:var(--mute);white-space:pre}
</style></head><body>
<header><div><h1>Agent teams on Azure · <span>live</span></h1>
<div class="sub">Agensh on ProgramBench (ditaa) · gpt-5.4-mini in Foundry · every call through Azure AI Gateway</div></div>
<div class="sub" id="clock"></div></header>
<div class="grid" id="runs"></div>
<div class="grid"><div class="card wide"><h2>Azure AI Gateway</h2><div class="sub">alias <b>chat</b> → East US 2 only (failover off: reasoning items are region-bound) · per-key limits __LIMIT__</div>
<div class="grid" style="padding:12px 0 0;grid-template-columns:2fr 1fr"><table id="gw"></table><table id="regions"></table></div></div></div>
<script>
const fmt=n=>n==null?'–':n>=1e6?(n/1e6).toFixed(2)+'M':n>=1e3?(n/1e3).toFixed(1)+'k':String(n);
const mmss=s=>s==null?'–':String(Math.floor(s/60)).padStart(2,'0')+':'+String(s%60).padStart(2,'0');
function esc(t){return String(t).replace(/[&<>]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;'}[c]))}
function feedHtml(f){if(!f)return '';const pr=(f.pulls||[]).slice(0,4).map(p=>`<tr><td>#${p.n}</td><td>${esc(p.title)}</td><td>${p.by.replace('pbench-','')}</td><td class="${p.state=='merged'?'ok':p.state=='open'?'warn':''}">${p.state}</td></tr>`).join('');
 const ch=(f.chat||[]).slice(0,5).map(m=>`<div class="msg"><b>${esc(m.by.replace('pbench-',''))}</b> <span class="sub">#${esc(m.ch)}</span><br>${esc(m.msg)}</div>`).join('');
 return `<h3>Gitea · pull requests</h3><table>${pr||'<tr><td class="sub">none yet</td></tr>'}</table><h3>Mattermost · team chat</h3>${ch||'<div class="sub">quiet</div>'}`}
function dot(st){return '<span class="dot '+(st=='running'?'bg-ok':st=='missing'?'bg-mute':'bg-warn')+'"></span>'}
async function tick(){
 const s=await (await fetch('/api/state')).json();
 document.getElementById('clock').textContent=new Date(s.now*1000).toLocaleTimeString();
 let html='';
 for(const [run,meta] of Object.entries(s.runs_meta)){
  const r=s.runs[run]||{}, ws=r.workers||[], u=ws.reduce((a,w)=>{const x=w.usage||{};a.req+=x.requests||0;a.in+=x.input_tokens||0;a.out+=x.output_tokens||0;a.err+=x.errors||0;return a},{req:0,in:0,out:0,err:0});
  const pulls=r.pulls||{}, nPR=Object.values(pulls).reduce((a,v)=>a+(typeof v=='number'?v:Array.isArray(v)?v.length:0),0);
  const el=r.started_at?Math.max(0,s.now-r.started_at):null, c=s.cost[run]||{};
  html+=`<div class="card"><h2>${meta.label}</h2><div class="sub">${r.services_running??0}/${r.services_total??0} services · elapsed ${mmss(el)}</div>
  <div class="kpis"><div class="kpi"><b>${fmt(u.req)}</b><i>model calls</i></div><div class="kpi"><b>${fmt(u.in+u.out)}</b><i>tokens</i></div>
  <div class="kpi"><b>${c.usd_month?'$'+(+c.usd_month).toFixed(3):'–'}</b><i>gateway cost</i></div></div>
  <table><tr><th>agent</th><th>worker</th><th>idle</th><th>calls</th><th>tokens</th></tr>${ws.map(w=>`<tr><td>${dot(w.worker)}${w.agent.replace('pbench-','')}</td><td>${w.worker}</td><td>${w.idle_seconds==null?'–':w.idle_seconds+'s'}</td><td>${fmt((w.usage||{}).requests)}</td><td>${fmt(((w.usage||{}).input_tokens||0)+((w.usage||{}).output_tokens||0))}</td></tr>`).join('')}</table>
  <div class="sub" style="margin-top:8px">PRs: ${nPR} · errors: ${u.err}${c.region?' · probe served by '+c.region:''}</div>
  ${feedHtml(s.feeds[run])}</div>`;
 }
 document.getElementById('runs').innerHTML=html;
 const g=s.gateway||{};
 document.getElementById('gw').innerHTML='<tr><th>key</th><th>calls</th><th class="ok">200</th><th class="warn">429</th><th class="bad">403</th><th>p50 ms</th></tr>'+
  Object.keys(s.runs_meta).map(k=>{const x=g[k]||{};return `<tr><td>${k}</td><td>${fmt(x.calls)}</td><td class="ok">${fmt(x.ok)}</td><td class="warn">${fmt(x.throttled)}</td><td class="bad">${fmt(x.blocked)}</td><td>${x.p50??'–'}</td></tr>`}).join('');
 document.getElementById('regions').innerHTML='<tr><th>Foundry region</th><th>calls</th><th class="warn">429</th></tr>'+
  Object.values(s.regions||{}).map(x=>`<tr><td>${x.region}</td><td>${fmt(x.calls)}</td><td class="warn">${fmt(x.throttled)}</td></tr>`).join('');
}
tick();setInterval(tick,5000);
</script></body></html>""".replace("__LIMIT__", LIMIT).replace("__COLS__", str(min(len(RUNS), 4)))

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8080, log_level="warning")
