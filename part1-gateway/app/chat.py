"""Call a model through Azure AI Gateway with the stock OpenAI SDK.

The app only knows the gateway URL, one gateway key and a model alias.
It never sees a Foundry endpoint or key.

    uv run app/chat.py "Explain an AI gateway in one sentence."
"""
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from openai import OpenAI

load_dotenv(Path(__file__).resolve().parent.parent / ".secrets" / "gateway.env")

client = OpenAI(
    base_url=os.environ["AI_GATEWAY_BASE_URL"],
    api_key=os.environ["AI_GATEWAY_API_KEY"],  # sent as Authorization: Bearer
)

prompt = " ".join(sys.argv[1:]) or "Explain an AI gateway in one sentence."
raw = client.chat.completions.with_raw_response.create(
    model=os.environ.get("AI_GATEWAY_MODEL", "chat"),
    messages=[{"role": "user", "content": prompt}],
)
resp = raw.parse()
print(resp.choices[0].message.content)
print(f"\n[tokens in/out: {resp.usage.prompt_tokens}/{resp.usage.completion_tokens}]")
for h, v in raw.headers.items():
    if "ratelimit" in h or "region" in h or "backend" in h:
        print(f"[{h}: {v}]")
