import record as r
FEED = '''header { timestamp: 1000 }
entity { id: "7" alert { active_period { start: 900 } informed_entity { route_id: "1" } informed_entity { route_id: "2" stop_id: "55" }
 effect: SIGNIFICANT_DELAYS header_text { translation { text: "Line 1: \\"slow\\" {near} Caf\\303\\251\\nBloor" language: "en" } } } }
entity { id: "8" alert { active_period { start: 800 end: 5000 } header_text { translation { text: "Autre" language: "fr" } translation { text: "Other" language: "en" } } } }'''
stamp, a = r.alerts(FEED)
assert stamp == 1000 and set(a) == {"7@900", "8@800"}
assert a["7@900"]["title"] == 'Line 1: "slow" {near} Café\nBloor', a["7@900"]["title"]
assert a["7@900"]["routes"] == ["1", "2"] and a["7@900"]["stops"] == ["55"] and a["8@800"]["title"] == "Other"
s, gone, ch = r.update({}, a, 1000); assert ch and not gone
s, gone, ch = r.update(s, a, 1600); assert not ch and s["alerts"]["7@900"]["first_seen"] == 1000 and s["alerts"]["7@900"]["last_seen"] == 1600
b = {k: dict(v) for k, v in a.items()}; b["7@900"]["title"] = "Clearing"
s, gone, ch = r.update(s, b, 2200); assert ch and s["alerts"]["7@900"]["earlier"][0]["last_seen"] == 1600
s, gone, ch = r.update(s, b, 2800); assert not ch and len(s["alerts"]["7@900"]["earlier"]) == 1
s, gone, ch = r.update(s, {"8@800": b["8@800"]}, 3400); assert ch and [g["id"] for g in gone] == ["7"] and gone[0]["last_seen"] == 2800
for bad in (FEED[:200], FEED + "}"):
    try: r.parse(bad)
    except ValueError: pass
    else: raise AssertionError("a broken feed was accepted")
print("all good")
