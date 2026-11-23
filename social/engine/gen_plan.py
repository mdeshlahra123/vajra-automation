"""A2 planner (GitHub): keeps the reel queue full with Muse-generated VAJRA reels.

When pending reels + reels still being generated < TARGET, it writes ONE new batch into social/gen-jobs.json:
a 3-clip mini story (problem with brown ply -> turn -> VAJRA answer), each clip a Muse video prompt (10 s, 9:16,
spoken Hinglish line) that starts from a REAL VAJRA photo, so the sheet always looks like our sheet.
The Oracle server worker (social/server/vajra_gen.py) generates the clips; gen_build.py builds the reel.
  python social/engine/gen_plan.py          plan if needed
  python social/engine/gen_plan.py --force  plan one batch now
  python social/engine/gen_plan.py --show   print the plan, write nothing
"""
import datetime, json, os, random, re, sys

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, HERE)
JOBS = os.environ.get("GEN_JOBS") or os.path.join(ROOT, "social", "gen-jobs.json")   # server: ~/vajra-gen/gen-jobs.json
QUEUE = os.path.join(ROOT, "social", "queue.json")
TARGET, MAX_PER_DAY = 4, 4        # reels waiting; batches started per day (3 clips each -> 12 of Muse's 15 daily videos)
SERIES_PER_DAY = 2                # owner 16 Nov: 2 Shuttering Ki Duniya episodes a day (fits the 2 post slots)
IST = datetime.timezone(datetime.timedelta(hours=5, minutes=30))
# 22 Nov: Facebook 1M-views challenge (to 8 Dec, knowledge in social/challenge.json). The FB winners (100K-300K plays) opened on a
# photoreal PAIN scene (wet broken brown ply, men smashing ply off a slab, rain on a site, heavy carrying); the cartoon episodes got
# about 1.5K. Until the end: no episodes, a fuller queue, clip 1 starts from a NEW Muse photo of a pain scene, and the water/rain
# angle (the 300K winner) is open again (claims stay: no use counts, no price).
CHALLENGE = datetime.date.today() <= datetime.date(2026, 12, 8)
if CHALLENGE:
    TARGET, SERIES_PER_DAY = 8, 0
PAIN = [
    "heavy monsoon rain on an Indian building site; a stack of brown plywood shuttering boards soaked, swollen and peeling at the edges, muddy ground, a worried contractor in a white shirt under an umbrella",
    "two Indian labourers on a half-built slab hitting stuck brown plywood shuttering boards with long iron rods; the boards crack and splinter as they come down",
    "a pile of broken, delaminated brown plywood shuttering boards thrown in a corner of a half-built brick house, dust in the sunlight",
    "two tired Indian labourers struggling to carry one heavy wet brown plywood board across a muddy site, sweat on their faces",
    "an Indian contractor in a helmet holding his head in his hands, sitting next to a stack of damaged brown plywood boards on a site",
    "close-up of a brown plywood shuttering board peeling into layers after concrete, water dripping, a worker's hand pulling a loose layer",
]
def pain_image_prompt(scene):
    return (f"Photorealistic vertical 9:16 photo, like a real phone photo on an Indian construction site, natural light: {scene}. "
            "Plywood is brown wood. No grey sheets, no text, no letters, no logo, no watermark.")

# start frames: real photos. Problem clips start from brown ply; answer clips from real VAJRA sheets / results.
PROBLEM = {"ply-pile": "a pile of old broken brown plywood boards at an Indian site"}
ANSWER = {
    "godown": "stacks of new plain light-grey VAJRA sheets on pallets in a warehouse",
    "warehouse": "large ready stock of plain grey VAJRA sheets in a warehouse",
    "slab-underside": "a slab underside fully shuttered with plain grey VAJRA sheets on a yellow steel frame",
    "column-smooth2": "a smooth finished concrete column on site",
    "beam-box": "plain grey VAJRA sheets inside a red steel beam frame on site",
    "sheet-cut": "a hand cutting a plain grey VAJRA sheet with a normal circular cutter",
    "p2-column": "a tall column shuttered with plain grey VAJRA panels on a rooftop site",
    "finish-column": "a finished concrete column just after VAJRA shuttering was removed",
    "v5-cage": "a column steel cage with plain grey VAJRA panels being placed",
}
# 9:16 crops of the real photos (16 Nov: Muse copies the start photo's shape; 3:4 photos gave 3:4 clips)
REF_PATH = {k: f"assets/gen-start/{k}.jpg" for k in list(PROBLEM) + list(ANSWER)}

PROMPT = """You write a 3-clip Instagram reel for VAJRA (plain light-grey hollow PP plastic shuttering sheets, Chhattisgarh, India).
Each clip is one 10-second realistic phone video made by an AI video model that STARTS from a real photo (described below)
and continues it. FORMAT of this reel: {fname}. {structure}
The hook (first 2 seconds + caption first line): {hookstyle}. Angle for today: {angle}
The hook must NOT resemble these recent ones: {avoid}
Start photos: clip 1: {p1}. clip 2: {p2}. clip 3: {p3}.
For every clip write:
- "action": what happens, continuing naturally from that photo (1-2 sentences; Indian workers/contractor; real site feel).
- "line": ONE short spoken line in Hinglish (Latin letters), max 9 words, said by a person in the clip.
Rules (any break = rejected):
- Brown plywood only in problem moments; the VAJRA sheet is plain light grey with NO text or logo.
- Never a number of uses/times, never a price, never how fast ply breaks (no "ek baar mein tut gaya"). Allowed only:
  "sahi handling ke saath ply se 2-3 guna zyada chalti hai".
- No words: waterproof, paani, barish, rain, phool (water angle is resting). No brand name in speech except VAJRA.
- No unsafe work, no children, no famous people.
Also write "hook": the caption's first line (Hinglish, max 9 words) and "title": short internal title.
JSON only: {{"title":"","hook":"","clips":[{{"action":"","line":""}},{{"action":"","line":""}},{{"action":"","line":""}}]}}"""

BANNED = re.compile(r"waterproof|paani|pani\b|barish|baarish|\brain\b|phool|keechad|₹|\brs\.?\s*\d|rupe", re.I)
if CHALLENGE:
    BANNED = re.compile(r"₹|\brs\.?\s*\d|rupe|(roz|har\s*din|daily|hamesha|baar\s*baar)\W+(\w+\W+){0,2}(toot|tut|kharab|sad|phat)|(toot|tut|kharab)\w*\s+(\w+\s+){0,2}(roz|har\s*din|hamesha)", re.I)
    PROMPT = PROMPT.replace("- No words: waterproof, paani, barish, rain, phool (water angle is resting). No brand name in speech except VAJRA.",
                            "- Water/rain is allowed (the sheet does not swell in water). No brand name in speech except VAJRA.")


TIRED = re.compile(r"(?i)\b(kharch|bhaa?ri|uthat|uthan|kamar|peeth|baar baar|har baar|nayi ply|naya ply)")


def load(p, d):
    try:
        return json.load(open(p, encoding="utf-8"))
    except Exception:
        return d


def problems(t):
    import claims
    out = []
    if claims.bad(t): out.append("use-count")
    if BANNED.search(t or ""): out.append("banned word")
    return out


def muse_prompt(photo_desc, action, line):
    return (f"Realistic vertical 9:16 phone video, 10 seconds, natural light, steady handheld camera. Start exactly from this photo "
            f"({photo_desc}) and continue it: {action} A person in the clip says \"{line}\" in clear Hindi. "
            "Any shuttering sheet that is grey must stay plain light grey with no text, letters or logo. "
            "Plywood is brown wood. Do NOT add subtitles, captions or any on-screen text; no watermarks.")


def need():
    q = load(QUEUE, {"posts": []}); jb = load(JOBS, {"jobs": [], "batches": {}})
    # 23 Nov (owner: "create new and replace them, push current to later"): only reels made with the format rotation count
    # as stock; the older same-shape ones wait behind the new ones (tg.add_to_queue) and no longer block planning
    pend = sum(1 for p in q["posts"] if p.get("video") and not p.get("posted") and p.get("format"))
    # 22 Nov: a finished batch keeps status 'waiting' (gen_build tracks 'built' in its own state), so count only batches
    # that still have unfinished clips; the old count blocked all planning since 16 Nov.
    open_b = {j["batch"] for j in jb["jobs"] if j.get("status") == "todo"}
    gen = sum(1 for k, b in jb["batches"].items() if b.get("status") == "waiting" and k in open_b)
    today = datetime.datetime.now(IST).date().isoformat()
    started = [b for b in jb["batches"].values() if b.get("created", "").startswith(today)]
    print(f"pending reels {pend}, generating {gen}, started today {len(started)}")
    return pend + gen < TARGET and len(started) < MAX_PER_DAY


def next_kind():
    """Episodes first (up to SERIES_PER_DAY a day), then VAJRA reels."""
    jb = load(JOBS, {"jobs": [], "batches": {}}); today = datetime.datetime.now(IST).date().isoformat()
    s = sum(1 for b in jb["batches"].values() if b.get("created", "").startswith(today) and b.get("kind") == "series")
    r = sum(1 for b in jb["batches"].values() if b.get("created", "").startswith(today) and b.get("kind", "reel") == "reel")
    return "series" if s < SERIES_PER_DAY and not (s >= 2 and r == 0) else "reel"


def llm(prompt):
    """Free stack first: OmniRoute on the server (combo claude-free, falls through NVIDIA/OpenRouter/LLM7/Groq/Gemini...);
    Gemini via gem.py only if OmniRoute is not reachable (e.g. on GitHub)."""
    import urllib.request
    key = os.environ.get("OMNIROUTE_KEY") or next((open(p).read().strip() for p in
          (os.path.expanduser("~/.omniroute-vajra.key"), r"C:\Users\mehul\.omniroute-laptop\key.txt") if os.path.exists(p)), "")
    if key:
        try:
            req = urllib.request.Request(os.environ.get("OMNIROUTE_URL", "http://127.0.0.1:20128") + "/v1/chat/completions",
                data=json.dumps({"model": "claude-free", "temperature": 0.8, "messages": [{"role": "user", "content": prompt}]}).encode(),
                headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
            txt = json.load(urllib.request.urlopen(req, timeout=180))["choices"][0]["message"]["content"]
            m = re.search(r"\{.*\}", txt, re.S)
            return json.loads(m.group(0)) if m else {}
        except Exception as e:
            print("omniroute failed, trying gemini:", str(e)[:120])
    import gem
    r = gem.text("gemini-3.5-flash-lite", prompt, json_mode=True)
    return r[0] if isinstance(r, list) and r and isinstance(r[0], dict) else r


def plan():
    import formats
    g = load(os.path.join(ROOT, "social", "growth-plan.json"), {})
    angles = [a for a in g.get("next_angles", []) if not BANNED.search(a)] or ["one man can lift a VAJRA sheet", "smooth concrete finish", "easy cutting"]
    jb = load(JOBS, {"jobs": [], "batches": {}})
    recent = [b.get("photos", [None, None, None])[2] for b in list(jb["batches"].values())[-6:]]
    answers = [k for k in ANSWER if k not in recent] or list(ANSWER)
    p3 = random.choice(answers); p2 = random.choice([k for k in ANSWER if k != p3])
    # 23 Nov (owner: "stop adding so many same type of reels"): a different FORMAT every reel (formats.py), least recently
    # used first; only pain formats open on brown plywood
    hist = [b.get("format", "pain-answer") for b in sorted(jb["batches"].values(), key=lambda b: b.get("created", "")) if b.get("kind", "reel") == "reel"]
    fm = formats.pick(hist, g.get("format_scores"))
    painful = fm.get("pain") or fm["key"] == "tough-site"
    p1 = "ply-pile" if painful else random.choice([k for k in ANSWER if k not in (p2, p3)])
    photos = [p1, p2, p3]
    angle = random.choice(angles[:3])
    avoid = " | ".join((g.get("avoid_hooks") or [])[:10]) or "none"
    pain = None
    if CHALLENGE and painful:   # least recently used pain scene first
        last = {b.get("pain"): b.get("created", "") for b in jb["batches"].values() if b.get("pain")}
        pain = min(PAIN, key=lambda s: last.get(s, ""))
    extra = ""
    for _ in range(3):
        try:
            r = llm(PROMPT.format(angle=angle, p1=pain or PROBLEM.get(p1) or ANSWER[p1], p2=ANSWER[p2], p3=ANSWER[p3],
                                  fname=fm["name"], structure=fm["structure"], hookstyle=fm["hook"], avoid=avoid) + extra) or {}
        except Exception as e:
            print("planner model failed:", str(e)[:120]); r = {}
        clips = [c for c in r.get("clips", []) if c.get("action") and c.get("line")][:3]
        txt = json.dumps(r, ensure_ascii=False)
        bad = problems(txt)
        # 23 Nov: outside the pain format the opening may not repeat the tired ply-cost / heavy-ply angle
        first = " ".join([str(r.get("hook", ""))] + [c.get("line", "") for c in clips[:1]])
        if not fm.get("pain") and TIRED.search(first):
            bad.append(f"opening repeats the tired angle '{TIRED.search(first).group(0)}', open on the format instead")
        if len(clips) == 3 and not bad and r.get("hook"):
            return {"title": r.get("title", angle)[:70], "hook": r["hook"][:90], "angle": angle, "photos": photos, "clips": clips, "pain": pain,
                    "format": fm["key"]}
        extra = f"\n\nYour last answer broke the rules ({', '.join(bad) or 'need exactly 3 clips + hook'}). Rewrite."
    return None


def plan_series(now):
    """A3: one episode = 1 Muse image (cast on the set) + 3 clips that start from it."""
    import series_gen
    jb = load(JOBS, {"jobs": [], "batches": {}})
    used = {b["topic"]: b.get("created", "") for b in jb["batches"].values() if b.get("kind") == "series" and b.get("topic")}
    ep = series_gen.plan_episode(used, llm, problems)
    if not ep:
        return None, None
    bid = "ep-" + now.strftime("%m%d-%H%M")
    jobs = [{"id": f"{bid}-0", "batch": bid, "kind": "image", "size": "9:16", "prompt": series_gen.image_prompt(ep), "status": "todo", "tries": 0}]
    jobs += [{"id": f"{bid}-{i + 1}", "batch": bid, "kind": "video", "size": "9:16", "start_image": f"@{bid}-0",
              "prompt": series_gen.video_prompt(ep, prt, i), "line": prt["line"], "status": "todo", "tries": 0}
             for i, prt in enumerate(ep["parts"])]
    batch = {"kind": "series", "status": "waiting", "created": now.isoformat(timespec="minutes"), "title": ep["title"],
             "hook": ep["hook"], "topic": ep["topic"], "cast": ep["cast"], "lines": [prt["line"] for prt in ep["parts"]]}
    return bid, (batch, jobs)


def main():
    if "--force" not in sys.argv and "--show" not in sys.argv and not need():
        print("queue is full enough; nothing planned"); return
    kind = sys.argv[sys.argv.index("--kind") + 1] if "--kind" in sys.argv else next_kind()
    if kind == "series":
        now = datetime.datetime.now(IST); bid, bj = plan_series(now)
        if not bid:
            sys.exit("no episode passed the rules")
        if "--show" in sys.argv:
            sys.stdout.reconfigure(encoding="utf-8"); print(json.dumps({"batch": bj[0], "jobs": bj[1]}, ensure_ascii=False, indent=1)); return
        jb = load(JOBS, {"jobs": [], "batches": {}}); jb["jobs"] += bj[1]; jb["batches"][bid] = bj[0]
        json.dump(jb, open(JOBS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("PLANNED", bid, "| episode |", bj[0]["hook"]); return
    p = plan()
    if not p:
        sys.exit("no plan passed the rules")
    now = datetime.datetime.now(IST); bid = "gen-" + now.strftime("%m%d-%H%M")
    descs = [PROBLEM.get(k) or ANSWER[k] for k in p["photos"]]
    jobs = [{"id": f"{bid}-{i + 1}", "batch": bid, "kind": "video", "size": "9:16", "start_image": REF_PATH[p["photos"][i]],
             "prompt": muse_prompt(descs[i], c["action"], c["line"]), "line": c["line"], "status": "todo", "tries": 0,
             "out": f"assets/clips/gen/{bid}-{i + 1}.mp4"} for i, c in enumerate(p["clips"])]
    if p.get("pain"):   # clip 1 starts from a new Muse photo of the pain scene (image job first, like the episodes)
        jobs[0]["start_image"] = f"@{bid}-0"
        jobs[0]["prompt"] = muse_prompt(p["pain"], p["clips"][0]["action"], p["clips"][0]["line"])
        jobs.insert(0, {"id": f"{bid}-0", "batch": bid, "kind": "image", "size": "9:16", "prompt": pain_image_prompt(p["pain"]),
                        "status": "todo", "tries": 0})
    if "--show" in sys.argv:
        sys.stdout.reconfigure(encoding="utf-8"); print(json.dumps({"batch": p, "jobs": jobs}, ensure_ascii=False, indent=1)); return
    jb = load(JOBS, {"jobs": [], "batches": {}})
    jb["jobs"] += jobs
    jb["batches"][bid] = {"kind": "reel", "status": "waiting", "created": now.isoformat(timespec="minutes"), "title": p["title"], "hook": p["hook"],
                          "angle": p["angle"], "format": p["format"], "photos": p["photos"], "lines": [c["line"] for c in p["clips"]], **({"pain": p["pain"]} if p.get("pain") else {})}
    json.dump(jb, open(JOBS, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("PLANNED", bid, "|", p["hook"])


if __name__ == "__main__":
    main()
