"""
Step 3 of the refresh: ask Claude (with web search) to write the two insight
columns for every panel:
  - "What this shows": a short explanation that reads the latest numbers
  - "In the news": recent media coverage, with outlet, date and link

Needs the ANTHROPIC_API_KEY environment variable (a GitHub secret). Without it,
or if a call fails, the previous insights are kept and marked as such.
Writes docs/data/insights.json.
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import config as C                                  # noqa: E402
from fetch_data import DATA, DATA_FILE, now_utc     # noqa: E402

OUT = os.path.join(DATA, "insights.json")
API = "https://api.anthropic.com/v1/messages"

SYSTEM = """You write two short columns for one panel of a macroeconomic dashboard that monitors Brazil against a US benchmark, read by MBA students in an international finance course.

Rules:
- Use web search to find media coverage from the last 30 days on the panel's topic for Brazil. Prefer primary sources and established outlets (Reuters, Bloomberg, Financial Times, Wall Street Journal, The Economist, Valor Econômico, Folha de S.Paulo, Estadão, O Globo, Agência Brasil, InfoMoney, plus BCB/IBGE press releases). No social media, no blogs, no SEO aggregators.
- Every news item must come from a search result you actually saw, with its real URL and publication date. Never invent items. If you find fewer than 3 good items, return fewer.
- Summarise news in your own words; never copy more than a few words from an article.
- The explanation must use the latest dashboard numbers given to you (cite the values and dates), explain what the indicator measures and how to read the latest move. Be neutral and factual; no investment advice.
- Answer with ONLY a JSON object, no prose before or after, in this shape:
{"explanation": "2-4 sentences", "takeaway": "one sentence, max 20 words", "news": [{"date": "YYYY-MM-DD", "outlet": "name", "title": "short paraphrased headline", "summary": "1 sentence in your own words", "url": "https://..."}]}"""


def latest_lines(doc, panel):
    lines = []
    for ch in panel["charts"]:
        for sid, _, _ in ch["series"]:
            s = doc["series"].get(sid)
            if not s or not s.get("points") or sid.startswith("target_"):
                continue
            pts = s["points"]
            prev = pts[-13] if len(pts) > 13 else pts[0]
            lines.append(f"- {s['label']} ({s['unit']}, {s['freq']}): latest {s['latest_date']} = "
                         f"{s['latest_value']:.2f}; a year earlier ({prev[0]}) = {prev[1]:.2f}. Source: {s['source']}")
    return "\n".join(lines)


def call_claude(key, prompt):
    body = {
        "model": C.CLAUDE_MODEL,
        "max_tokens": 2000,
        "system": SYSTEM,
        "messages": [{"role": "user", "content": prompt}],
        "tools": [{"type": "web_search_20250305", "name": "web_search",
                   "max_uses": C.CLAUDE_MAX_SEARCHES_PER_PANEL}],
    }
    content = []
    for _ in range(4):                      # continue if the API pauses a long search turn
        req = urllib.request.Request(API, data=json.dumps(body).encode(), method="POST", headers={
            "x-api-key": key, "anthropic-version": "2023-06-01", "content-type": "application/json"})
        with urllib.request.urlopen(req, timeout=240) as r:
            resp = json.loads(r.read())
        content += resp["content"]
        if resp.get("stop_reason") != "pause_turn":
            break
        body["messages"] = [body["messages"][0], {"role": "assistant", "content": content}]
    resp["content"] = content
    text ="".join(b.get("text", "") for b in resp["content"] if b["type"] == "text")
    searched = []
    for b in resp["content"]:
        if b["type"] == "server_tool_use" and b.get("name") == "web_search":
            searched.append(b["input"].get("query", ""))
    seen_urls = {res["url"] for b in resp["content"] if b["type"] == "web_search_tool_result"
                 and isinstance(b.get("content"), list) for res in b["content"] if "url" in res}
    m = re.search(r'\{\s*"explanation".*\}', text, re.S)
    if not m:
        raise ValueError(f"no JSON in reply: {text[:200]}")
    data = json.loads(m.group(0))
    # keep only news items whose URL really appeared in the search results
    data["news"] = [n for n in data.get("news", []) if n.get("url") in seen_urls][:4]
    data["queries"] = searched
    data["usage"] = resp.get("usage", {})
    return data


def main():
    with open(DATA_FILE, encoding="utf-8") as f:
        doc = json.load(f)
    try:
        with open(OUT, encoding="utf-8") as f:
            previous = json.load(f)
    except (OSError, ValueError):
        previous = {"panels": {}}
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    result = {"model": C.CLAUDE_MODEL, "run_at": now_utc(), "configured": bool(key), "panels": {}}

    for p in doc["panels"]:
        old = previous.get("panels", {}).get(p["id"])
        if not key:
            result["panels"][p["id"]] = dict(old or {}, stale=True) if old else {"error": "ANTHROPIC_API_KEY not set"}
            continue
        prompt = (f"Panel: {p['title']}\nQuestion it answers: {p['question']}\n"
                  f"Method notes: {p['transform']}\nToday's date: {now_utc()[:10]}\n"
                  f"Latest dashboard numbers:\n{latest_lines(doc, p)}\n\n"
                  f"Search for recent coverage of this topic for Brazil, then return the JSON.")
        try:
            data = call_claude(key, prompt)
            data.update(generated_at=now_utc(), stale=False)
            result["panels"][p["id"]] = data
            print(f"[ok]   insights {p['id']}: {len(data['news'])} news items, searches: {data['queries']}")
        except (urllib.error.URLError, ValueError, KeyError) as e:
            detail = e.read().decode()[:300] if isinstance(e, urllib.error.HTTPError) else str(e)[:300]
            print(f"[FAIL] insights {p['id']}: {detail}")
            result["panels"][p["id"]] = dict(old, stale=True, error=detail) if old else {"error": detail}

    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
