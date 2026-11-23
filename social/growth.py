"""VAJRA growth loop (owner, 6 Nov: 'completely autopilot'). Daily 18:00 IST via growth.yml, before the 19:30 post.
  1 MEASURE  : FB plays / watch / followers / comments + IG views / reach for every posted reel (perf history in social/perf.json)
  2 DIAGNOSE : each reel vs the median of the last 14; angle of every hook; tired angles; repeated hooks; winners
  3 DECIDE   : free LLM chain (Groq gpt-oss-120b -> Gemini free -> rules) picks the next angles, hooks to avoid,
               tonight's 19:30 reel, a winner to re-cut, and what real footage to ask the owners for
  4 ACT      : writes social/growth-plan.json (make_real.py reads it), retags/reorders the queue, re-cuts winners,
               refills the queue, asks owners (max every 3 days)
  5 REPORT   : Telegram ONLY when something changed + a Sunday weekly summary (owner: 'limited')
Never: spend money, change ad budgets, delete posted content, change any price.
  python social/growth.py [--dry]
"""
import datetime, json, os, re, subprocess, sys, urllib.request
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(HERE, "agent")); sys.path.insert(0, os.path.join(HERE, "engine")); sys.path.insert(0, HERE)
import tools, gem
DRY = "--dry" in sys.argv
P = lambda *a: os.path.join(HERE, *a)
load = lambda f, d: json.load(open(P(f), encoding="utf-8")) if os.path.exists(P(f)) else d
save = lambda f, o: json.dump(o, open(P(f), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
NOW = datetime.datetime.now(datetime.timezone.utc)
# 22 Nov: Facebook monetization challenge (1M views on new posts). social/challenge.json = start, end, target, offset.
CH = json.load(open(os.path.join(HERE, "challenge.json"), encoding="utf-8")) if os.path.exists(os.path.join(HERE, "challenge.json")) else None
IST = NOW + datetime.timedelta(hours=5, minutes=30)
ANGLES = ["ply problem (breaks/swells/waste)", "money / repeat ply cost", "one man lifts / light", "wash and reuse",
          "smooth finish (column/slab)", "site use demo (column/beam/slab)", "contractor story / skit", "question / myth-buster",
          "before vs after", "offer / sample / call to action", "VAJRA in rain / mud / tough site (shown working, not asked as a question)"]
norm = lambda s: re.sub(r"[^a-z0-9 ]", "", (s or "").lower()).strip()
def sim(a, b):
    wa, wb = set(norm(a).split()), set(norm(b).split())
    return len(wa & wb) / max(1, len(wa | wb))


def G(path, **p):
    """Meta call with backoff (403/400 here are usually the app rate limit)."""
    import time
    for i in range(3):
        try:
            return tools.g(path, **p)
        except Exception as e:
            print("meta retry", i + 1, path[:40], str(e)[:80]); time.sleep(20 * (i + 1))
    raise RuntimeError("meta unavailable: " + path)


def measure():
    cache = load("perf.json", {})
    try:
        pt = G(tools.PAGE, fields="access_token").get("access_token")
    except Exception:
        pt = None
    tok = {"access_token": pt} if pt else {}
    fb = []
    try:
        vids = G(f"{tools.PAGE}/videos", fields="id,created_time,description,length", limit=100 if CH else 30, **tok)["data"]
    except Exception as e:   # Meta down / rate limited: decide from the last saved numbers
        print("using cached perf:", e)
        rows = sorted(cache.values(), key=lambda r: r["t"], reverse=True)[:30]
        for r in rows:
            r["age_h"] = round((NOW - datetime.datetime.fromisoformat(r["t"] + "+00:00")).total_seconds() / 3600)
        return rows, None
    for v in vids:
        r = {"t": v["created_time"][:16], "hook": (v.get("description") or "").split("\n")[0][:90], "len": round(v.get("length") or 0)}
        old = cache.get(r["t"] + " " + r["hook"][:40])
        age_d = (NOW - datetime.datetime.fromisoformat(r["t"] + "+00:00")).days
        if old and age_d > 10:   # numbers barely move after 10 days: reuse, saves Meta calls
            fb.append({**old}); continue
        for mt in ("fb_reels_total_plays", "post_video_avg_time_watched", "post_video_followers", "post_video_social_actions"):
            try:
                d = tools.g(f"{v['id']}/video_insights", metric=mt, **tok)["data"]
                if d: r[mt] = d[0]["values"][0]["value"]
            except Exception:
                pass
        if r.get("fb_reels_total_plays") is None:
            if old: fb.append({**old})
            continue
        r["plays"] = r.pop("fb_reels_total_plays"); r["watch"] = round((r.pop("post_video_avg_time_watched", 0) or 0) / 1000, 1)
        r["foll"] = r.pop("post_video_followers", 0) or 0; r["com"] = (r.pop("post_video_social_actions", {}) or {}).get("COMMENT", 0)
        fb.append(r)
    ig, followers = {}, None
    try:
        ig_id = G(tools.PAGE, fields="instagram_business_account")["instagram_business_account"]["id"]
        for m in G(f"{ig_id}/media", fields="id,timestamp,caption,media_product_type", limit=20)["data"]:
            if m.get("media_product_type") != "REELS":
                continue
            try:
                x = {i["name"]: i["values"][0]["value"] for i in tools.g(f"{m['id']}/insights", metric="reach,views")["data"]}
            except Exception:
                x = {}
            ig[norm((m.get("caption") or "").split("\n")[0])[:40]] = x
        followers = G(ig_id, fields="followers_count").get("followers_count")
    except Exception as e:
        print("IG skipped:", e)
    for r in fb:
        r["ig_views"] = ig.get(norm(r["hook"])[:40], {}).get("views")
        r["age_h"] = round((NOW - datetime.datetime.fromisoformat(r["t"] + "+00:00")).total_seconds() / 3600)
    return fb, followers


def match_queue(fb):
    """attach queue id / ai flag / slot to each FB reel by caption hook."""
    q = json.load(open(P("queue.json"), encoding="utf-8"))
    posted = [p for p in q["posts"] + q.get("trials", []) if p.get("posted") and p.get("video")]
    for r in fb:
        best, s = None, 0.0
        for p in posted:
            try:
                h = open(os.path.join(HERE, p["caption"]), encoding="utf-8").read().split("\n")[0]
            except Exception:
                continue
            x = sim(h, r["hook"])
            if x > s: best, s = p, x
        if best and s >= 0.6:
            r.update(id=best["id"], ai=bool(best.get("ai")), slot=best.get("slot") or "morning")
    return q


def decide(table, pending, history, plan_old):
    ask = f"""You are the growth manager for VAJRA (PP shuttering sheets, Chhattisgarh) on Facebook/Instagram reels.
Main metric: Facebook plays at 48h+ (most reach), then followers gained, comments, watch seconds.
Proven on this page (frame-checked 22 Nov): reels that OPEN on an AI photoreal PAIN scene (wet broken brown ply, men smashing ply,
heavy carrying, rain/mud) got 100K-300K plays; cartoon characters, talking heads, educational tips (cover block, timing, myths) and
static real clips got 1K-6K. Judge by the plays column, not by whether footage is AI or real.
Allowed reel angles: {ANGLES}
Posted reels, newest first (age_h = hours since posting; judge only age_h >= 48):
{json.dumps(table, ensure_ascii=False)}
Pending reels in the queue (id, first caption line, ai): {json.dumps(pending, ensure_ascii=False)}
Last plan: {json.dumps(plan_old, ensure_ascii=False)[:600]}
Decide, returning JSON only:
{{"angles": {{"<hook of each posted reel>": "<one angle from the list>"}},
 "diagnosis": "2-3 short sentences: what is working, what is falling and why (specific)",
 "next_angles": ["3 angles for the next 3 new reels. RULE: the angle of the best reel of the last 7 days (most plays) goes first unless one of the last 2 posts already used it; never the same angle as the last 2 posts; include 1 under-tried angle. Prefer SHOWING VAJRA doing the job over asking a question"],
 "avoid_hooks": ["first lines from the last 10 posts that new reels must not resemble"],
 "hook_ideas": ["5 fresh Hinglish hooks (max 9 words, sentence case). Claims allowed ONLY: lighter than ply, one man can lift, waterproof / does not swell, washable and reusable, sahi handling ke saath ply se 2-3 guna zyada chalti hai. No price, no number of uses, no years/saalo saal, no guarantees"],
 "evening_pick": "id of the pending reel whose angle fits next_angles[0] best for 19:30 tonight, or null",
 "recut": "id of a posted reel with plays >= 2x the median, posted 10+ days ago, to re-cut with a new hook, or null",
 "ask_owners": "one short Hinglish request for specific REAL clips the library lacks for next_angles, or null"}}"""
    for fn in (lambda: gem.nvidia(ask, json_mode=True),
               lambda: gem.groq(ask, json_mode=True, model="openai/gpt-oss-120b"),
               lambda: gem.groq(ask, json_mode=True),
               lambda: gem.text("gemini-3.5-flash-lite", ask, json_mode=True)):
        try:
            d = fn()
            if isinstance(d, dict) and d.get("next_angles"):
                return d, "llm"
        except Exception as e:
            print("decide failed:", str(e)[:150])
    # rules fallback
    used = [r.get("angle") for r in table[:2]]
    return {"angles": {}, "diagnosis": "LLM unavailable; rules used.", "next_angles": [a for a in ANGLES if a not in used][:3],
            "avoid_hooks": [r["hook"] for r in table[:10]], "hook_ideas": [], "evening_pick": None, "recut": None, "ask_owners": None}, "rules"


def sources(rid):
    """original library clips/photos of a reel (plan 'files', or the library notes in its plan note); None if not all found."""
    try:
        p = json.load(open(P("engine", "plans", rid + ".json"), encoding="utf-8"))
        lib = json.load(open(os.path.join(ROOT, "assets", "clips", "library.json"), encoding="utf-8"))
    except Exception:
        return None
    if p.get("files"):
        return p["files"]
    note = p.get("note", "")
    if "items: " not in note:
        return None
    out = []
    for it in (x.strip() for x in note.split("items: ", 1)[1].split("; ")):
        if it.endswith(".jpg") and os.path.exists(os.path.join(ROOT, "assets", "photos", it)):
            out.append("assets/photos/" + it); continue
        k = it if it in lib else next((k for k, v in lib.items() if isinstance(v, dict) and v.get("note") and (v["note"] == it or (len(it) > 25 and v["note"].startswith(it)))), None)
        if not k or not os.path.exists(os.path.join(ROOT, "assets", "clips", k)):
            return None
        out.append("assets/clips/" + k)
    return out or None


def tg(text):
    if DRY:
        print("TG:", text); return
    req = urllib.request.Request(f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN']}/sendMessage",
                                 data=json.dumps({"chat_id": os.environ["TELEGRAM_CHAT_ID"], "text": text[:3900]}).encode(),
                                 headers={"Content-Type": "application/json"})
    urllib.request.urlopen(req, timeout=30)


def main():
    st = load("growth-state.json", {"recut": {}, "asked": "", "weekly": ""})
    fb, followers = measure()
    if len([r for r in fb if r.get("plays")]) < 5:   # no real numbers (Meta down + no cache): never decide blind
        print("not enough performance data; nothing changed"); return
    q = match_queue(fb)
    perf = load("perf.json", {})
    for r in fb:
        perf[r["t"] + " " + r["hook"][:40]] = {**r, "seen": IST.strftime("%Y-%m-%d")}
    save("perf.json", dict(sorted(perf.items())[-120:]))
    mature = [r for r in fb if r["age_h"] >= 48]
    plays = sorted(r["plays"] for r in mature[:14]) or [0]
    median = plays[len(plays) // 2]
    table = [{k: r.get(k) for k in ("id", "hook", "age_h", "plays", "foll", "com", "watch", "ig_views", "ai", "slot")} for r in fb[:20]]
    for r in table:
        r["vs_median"] = round(r["plays"] / median, 2) if median and r["age_h"] >= 48 else None
    pend = [p for p in q["posts"] if not p.get("posted") and p.get("video")]
    pending = []
    for p in pend:
        try:
            pending.append({"id": p["id"], "hook": open(os.path.join(HERE, p["caption"]), encoding="utf-8").read().split("\n")[0][:90], "ai": bool(p.get("ai"))})
        except Exception:
            pass
    old = load("growth-plan.json", {})
    d, src = decide(table, pending, perf, old)
    changes = []
    # 1 plan for the reel builders
    plan = {"made": IST.strftime("%Y-%m-%d %H:%M"), "src": src, "next_angles": d.get("next_angles", [])[:3],
            "avoid_hooks": [h for h in (d.get("avoid_hooks") or [])][:12] or [r["hook"] for r in fb[:10]],
            "hook_ideas": [h for h in (d.get("hook_ideas") or []) if not re.search(r"(?i)saal|guarantee|\d|ply (bhi )?nahi (phool|sad|toot)", h) and max([sim(h, x) for x in [r["hook"] for r in fb[:15]]] or [0]) < 0.5][:6], "diagnosis": d.get("diagnosis", ""), "median_plays": median}
    # 23 Nov: which reel FORMATS win (social/engine/formats.py), by plays vs the median, mature reels only. The planners
    # break ties with it, so a winning format comes back sooner and a weak one later (never banned: tastes change)
    try:
        fl = load("formats-log.json", {})
        by = {}
        for r in fb:
            if r.get("id") in fl and r.get("age_h", 0) >= 48 and median:
                by.setdefault(fl[r["id"]], []).append(r["plays"] / median)
        plan["format_scores"] = {k: round(sorted(v)[len(v) // 2], 2) for k, v in by.items()}
    except Exception as e:
        print("format scores failed", e)
    for r in fb[:10]:   # always include the real last 10 hooks
        if r["hook"] not in plan["avoid_hooks"]:
            plan["avoid_hooks"].append(r["hook"])
    if plan["next_angles"] != old.get("next_angles"):
        changes.append("Agli reels ka angle: " + " → ".join(plan["next_angles"]))
    if not DRY:
        save("growth-plan.json", plan)
    # 2 tonight's 19:30 pick (only before 19:00 IST, only a real pending reel whose file is live)
    ep = d.get("evening_pick")
    first_ev = next((p for p in pend if p.get("evening")), None)
    # 13 Nov: a reel pinned for tonight (owner-approved new content, e.g. the first skit) is never swapped out
    if first_ev and first_ev.get("pin"):
        ep = None
    if ep and IST.hour < 19 and any(p["id"] == ep for p in pend) and (not first_ev or first_ev["id"] != ep):
        try:
            urllib.request.urlopen(urllib.request.Request(next(p for p in pend if p["id"] == ep)["video"], method="HEAD"), timeout=30)
            if not DRY:
                tools.set_evening(ep, True); tools.make_next(ep)
            changes.append(f"Aaj 19:30 ke liye {ep} chuni (angle fit)")
        except Exception as e:
            print("evening pick skipped:", e)
    # 3 re-cut a winner (max one every 3 days, each reel once)
    rc = d.get("recut")
    last_rc = max(st["recut"].values() or ["2000-01-01"])
    gap = 1 if CH and IST.date().isoformat() <= CH["end"] else 3   # challenge: a winner re-cut every day
    fresh_rc = lambda i: i not in st["recut"] or (CH and (IST.date() - datetime.date.fromisoformat(st["recut"][i])).days >= 7)
    cand = next((r for r in mature if r.get("id") == rc), None)
    if not cand:   # rules: biggest winner 10+ days old, not yet re-cut
        cand = next((r for r in sorted(list(mature) + [v for v in perf.values() if v.get("id") and v.get("plays")], key=lambda r: -r["plays"])
                     if r.get("id") and r.get("age_h", 0) >= (96 if CH else 240) and r["plays"] >= 2 * median and fresh_rc(r["id"])
                     and sources(r["id"])), None)
    if cand and fresh_rc(cand.get("id")) and (IST.date() - datetime.date.fromisoformat(last_rc)).days >= gap:
        src = sources(cand["id"])
        if src and not DRY:
            note = (f"RECUT of a winning reel ({cand['plays']} FB plays). Keep the strongest moments but use a NEW hook (not: {cand['hook']}), "
                    f"new voice lines, different segment order. Angle: {plan['next_angles'][0] if plan['next_angles'] else ''}")
            cmd = [sys.executable, P("engine", "make_real.py"), "--files", ",".join(src), "--note", note, "--who", "growth",
                   "--order", "same story order as the winner (keep the items in the given order)"]
            if cand.get("ai"): cmd.append("--ai")
            out = subprocess.run(cmd, capture_output=True, text=True); print(out.stdout[-800:], out.stderr[-800:])
            rid = next((l.split()[1] for l in out.stdout.splitlines() if l.startswith("REEL ")), None)
            if rid:
                import library_reel; library_reel.queue_or_send(rid)
                st["recut"][cand["id"]] = IST.strftime("%Y-%m-%d"); changes.append(f"Winner {cand['id']} ({cand['plays']} plays) ka naya cut bana: {rid}")
    # 4 keep the queue full
    if len(pend) < (6 if CH and IST.date().isoformat() <= CH["end"] else 3) and not DRY:
        out = subprocess.run([sys.executable, P("engine", "library_reel.py"), "--force"], capture_output=True, text=True)
        m = re.search(r"RECIPE (.+?) ->", out.stdout)
        if m: changes.append(f"Queue patli thi ({len(pend)} reels): nayi reel banai ({m.group(1)})")
    # 5 ask owners for real footage (max every 3 days)
    ao = d.get("ask_owners")
    if ao and (not st["asked"] or (IST.date() - datetime.date.fromisoformat(st["asked"])).days >= 3):
        tg("🎥 " + ao); st["asked"] = IST.strftime("%Y-%m-%d")
    # 5b challenge tracker: one Telegram line a day (plays on reels posted since the start + offset calibrated to the owner's number)
    if CH and IST.date().isoformat() <= CH["end"] and st.get("ch_day") != IST.strftime("%Y-%m-%d"):
        rows = [r for r in perf.values() if r.get("t", "") >= CH["start"]]
        tot = sum(r.get("plays") or 0 for r in rows) + CH.get("offset", 0)
        left = (datetime.date.fromisoformat(CH["end"]) - IST.date()).days + 1
        need = max(0, CH["target"] - tot); prev = st.get("ch_total")
        top = sorted([r for r in rows if r.get("age_h", 999) <= 72], key=lambda r: -(r.get("plays") or 0))[:3]
        tg(f"🏁 FB challenge: {tot:,} / {CH['target']:,} views ({100 * tot // CH['target']}%)\n"
           + (f"Pichhle din: +{tot - prev:,}\n" if prev else "")
           + f"{left} din baaki: roz {need // max(1, left):,} chahiye\n"
           + ("Best naye reels: " + "; ".join(f"{r['hook'][:35]} ({r['plays']:,})" for r in top) + "\n" if top else "")
           + "Har nayi reel 2-3 contractor WhatsApp/FB groups mein share karein (pehle 1 ghante mein).")
        st["ch_day"] = IST.strftime("%Y-%m-%d"); st["ch_total"] = tot
    # 6 report: only on change; weekly summary on Sunday
    if changes:
        tg("📈 Growth update\n" + (plan["diagnosis"] + "\n\n" if plan["diagnosis"] else "") + "\n".join("• " + c for c in changes))
    if IST.strftime("%A") == "Sunday" and st["weekly"] != IST.strftime("%Y-%m-%d"):
        wk = [r for r in fb if r["age_h"] <= 24 * 8]
        if wk:
            b, w = max(wk, key=lambda r: r["plays"]), min(wk, key=lambda r: r["plays"])
            tg(f"🗓 Hafte ki report\nReels: {len(wk)} | FB plays: {sum(r['plays'] for r in wk):,} | Naye FB followers (reels se): {sum(r['foll'] for r in wk)}\n"
               f"IG followers: {followers}\nBest: {b['hook'][:60]} ({b['plays']:,})\nWeak: {w['hook'][:60]} ({w['plays']:,})\n"
               f"Agle hafte: {' → '.join(plan['next_angles'])}")
        st["weekly"] = IST.strftime("%Y-%m-%d")
    if not DRY:
        save("growth-state.json", st)
    print(json.dumps({"src": src, "median": median, "changes": changes, "plan": plan}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
