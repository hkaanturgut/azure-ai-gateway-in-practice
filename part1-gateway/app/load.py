"""Fire requests at the gateway and record what comes back.

Used for two demos:
  - token / cost limit:  uv run app/load.py --n 40 --label limit
  - failover:            uv run app/load.py --n 20 --label failover   (disable the primary first)

Writes docs/evidence/load-<label>.json with status codes, latency, tokens and the
rate-limit / retry headers the gateway returned. Never writes the key.
"""
import argparse
import asyncio
import json
import os
import time
from collections import Counter
from pathlib import Path

import httpx
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".secrets" / "gateway.env")
URL = os.environ["AI_GATEWAY_BASE_URL"] + "/chat/completions"
KEY = os.environ["AI_GATEWAY_API_KEY"]
KEEP = ("retry-after", "x-ratelimit", "x-ms-region", "x-ms-request-id", "apim-request-id")


async def one(client: httpx.AsyncClient, i: int, model: str, max_tokens: int) -> dict:
    body = {
        "model": model,
        "max_completion_tokens": max_tokens,
        "messages": [{"role": "user", "content": f"Request {i}: write a haiku about API gateways."}],
    }
    t = time.perf_counter()
    try:
        r = await client.post(URL, json=body, headers={"Authorization": f"Bearer {KEY}"})
    except httpx.HTTPError as e:
        return {"i": i, "status": "error", "error": type(e).__name__}
    ms = round((time.perf_counter() - t) * 1000)
    out = {"i": i, "status": r.status_code, "ms": ms,
           "headers": {k: v for k, v in r.headers.items() if k.lower().startswith(KEEP)}}
    try:
        j = r.json()
        out["usage"] = j.get("usage")
        if r.status_code >= 400:
            out["error"] = j.get("error", j)
    except ValueError:
        out["text"] = r.text[:300]
    return out


async def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--n", type=int, default=30)
    p.add_argument("--concurrency", type=int, default=5)
    p.add_argument("--max-tokens", type=int, default=200)
    p.add_argument("--model", default=os.environ.get("AI_GATEWAY_MODEL", "chat"))
    p.add_argument("--label", default="run")
    a = p.parse_args()

    sem = asyncio.Semaphore(a.concurrency)
    async with httpx.AsyncClient(timeout=60) as c:
        async def guarded(i):
            async with sem:
                r = await one(c, i, a.model, a.max_tokens)
                tok = (r.get("usage") or {}).get("total_tokens", "-")
                print(f"#{i:>3}  {r['status']}  {r.get('ms', '-'):>5} ms  tokens={tok}")
                return r
        results = await asyncio.gather(*(guarded(i) for i in range(a.n)))

    summary = Counter(str(r["status"]) for r in results)
    total = sum((r.get("usage") or {}).get("total_tokens", 0) for r in results)
    print(f"\nstatus codes: {dict(summary)}   tokens served: {total}")
    out = ROOT / "docs" / "evidence" / f"load-{a.label}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"args": vars(a), "summary": summary, "tokens": total,
                               "results": results}, indent=2, default=str))
    print(f"saved {out.relative_to(ROOT)}")


if __name__ == "__main__":
    asyncio.run(main())
