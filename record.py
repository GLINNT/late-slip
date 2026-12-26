"""Saves TTC service alerts, because the TTC's feed only shows what is happening right now.

data/open.json          alerts showing at the last check
data/ended/<day>.json   alerts that have gone, filed under the Toronto day we first saw them
Times are Unix seconds. "first_seen" and "last_seen" are our own checks, not exact start and end times.
"""
import json, re, sys, time, urllib.request
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

FEED = "https://gtfsrt.ttc.ca/alerts/all?format=text"
DATA = Path(__file__).parent / "data"
TOKEN = re.compile(r'"((?:[^"\\]|\\.)*)"|([{}])|([\w.+-]+)|(:)')
ESC = re.compile(rb"\\([0-7]{1,3}|x[0-9a-fA-F]{1,2}|.)", re.S)


def unescape(s):
    def one(m):
        c = m.group(1)
        if c[:1].isdigit(): return bytes([int(c, 8) & 255])
        if c[:1] == b"x" and len(c) > 1: return bytes([int(c[1:], 16)])
        return {b"n": b"\n", b"r": b"\r", b"t": b"\t"}.get(c, c)
    return ESC.sub(one, s.encode()).decode("utf-8", "replace")


def parse(text):
    """Reads protobuf text format into {name: [values]}."""
    root = {}; stack = [root]; name = None
    for m in TOKEN.finditer(text):
        s, brace, word, colon = m.groups()
        if colon: continue
        if brace == "{":
            new = {}; stack[-1].setdefault(name, []).append(new); stack.append(new); name = None
        elif brace == "}":
            stack.pop()
            if not stack: raise ValueError("unbalanced feed")
        elif name is None: name = word
        else:
            stack[-1].setdefault(name, []).append(unescape(s) if s is not None else word); name = None
    if len(stack) != 1: raise ValueError("feed was cut off")
    return root


def words(alert, field):
    tr = alert.get(field, [{}])[0].get("translation", [])
    best = next((t for t in tr if t.get("language", ["en"])[0].startswith("en")), tr[0] if tr else {})
    return best.get("text", [""])[0].strip()


def alerts(text):
    feed = parse(text)
    out = {}
    for e in feed.get("entity", []):
        if "alert" not in e: continue
        a = e["alert"][0]; period = a.get("active_period", [{}])[0]
        start, end = (int(period.get(k, ["0"])[0]) for k in ("start", "end"))
        who = a.get("informed_entity", [])
        out[f'{e["id"][0]}@{start}'] = {
            "id": e["id"][0], "start": start, "end": end,
            "routes": sorted({w["route_id"][0] for w in who if "route_id" in w}),
            "stops": sorted({w["stop_id"][0] for w in who if "stop_id" in w}),
            "cause": a.get("cause", [""])[0], "effect": a.get("effect", [""])[0],
            "title": words(a, "header_text"), "text": words(a, "description_text"), "url": words(a, "url")}
    return int(feed["header"][0]["timestamp"][0]), out


def update(state, now_alerts, now):
    """Returns (new state, alerts that ended, whether anything changed)."""
    old = state.get("alerts", {}); new = {}; changed = False
    for key, a in now_alerts.items():
        prev = old.get(key)
        if prev is None:
            new[key] = {**a, "first_seen": now, "last_seen": now}; changed = True; continue
        rec = {**a, "first_seen": prev["first_seen"], "last_seen": now}
        if "earlier" in prev: rec["earlier"] = prev["earlier"]
        if any(prev.get(k) != a[k] for k in a):
            changed = True
            rec["earlier"] = prev.get("earlier", []) + [{k: prev[k] for k in ("title", "text", "effect", "end", "last_seen")}]
        new[key] = rec
    gone = [v for k, v in old.items() if k not in now_alerts]
    return {"checked": now, "alerts": new}, gone, changed or bool(gone)


def save(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n")


def main():
    req = urllib.request.Request(FEED, headers={"User-Agent": "late-slip-recorder"})
    with urllib.request.urlopen(req, timeout=30) as r: text = r.read().decode("utf-8")
    stamp, found = alerts(text); now = int(time.time())
    # A broken, empty or old feed must never look like "every alert just ended".
    if not found: sys.exit("The feed had no alerts at all, so nothing was saved.")
    if now - stamp > 1800: sys.exit(f"The feed is {(now - stamp) // 60} minutes old, so nothing was saved.")
    path = DATA / "open.json"; state = json.loads(path.read_text()) if path.exists() else {}
    new, gone, changed = update(state, found, now)
    for a in gone:
        day = datetime.fromtimestamp(a["first_seen"], ZoneInfo("America/Toronto")).date().isoformat()
        f = DATA / "ended" / f"{day}.json"
        save(f, (json.loads(f.read_text()) if f.exists() else []) + [a])
    # Save at least once an hour so the last check is never very old.
    if changed or now - state.get("checked", 0) >= 3300: save(path, new)
    print(f"{len(found)} alerts, {len(gone)} ended, changed: {changed}")


if __name__ == "__main__": main()
