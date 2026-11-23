"""Reel formats for VAJRA, rotated so no two reels in a row look alike (owner 23 Nov: "stop adding so many same type of
reels. wide your area. you never know what will work").

Why: every reel since 16 Nov had one shape, "ply problem -> VAJRA answer", and the hooks were all "ply ka kharcha /
bhari ply" (views fell from 30K-300K to 0.5K-8K). The winners were different shapes: real proof in rain and mud (300K),
a beam mould (59K), cutting with a normal cutter (62K), slab + beam + column use (50K), wash and reuse (60K).
Research 23 Nov: on construction pages, before/after and satisfying reveals get the highest engagement; tips and
"spot the mistake" posts get saves and comments; relatable site comedy gets shares.

pick(history) returns the format used least recently (never one of the last 4). Every reel records its "format"; the
growth loop then scores formats by real plays, so the winners come back more often (weight = plays vs median)."""
import json, os, random

FORMATS = [
    {"key": "pain-answer", "name": "Pain then answer",
     "structure": "clip 1 = a real site pain with old brown plywood (hook in 2 s), clip 2 = the turn, clip 3 = VAJRA solving it.",
     "hook": "name the pain that is on screen", "pain": True},
    {"key": "side-by-side", "name": "Side-by-side test",
     "structure": "the SAME task done twice: brown plywood vs a plain grey VAJRA sheet (carrying, cutting, washing, lifting off "
                  "concrete). clip 1 = the test is set up, clip 2 = plywood's turn, clip 3 = VAJRA's turn and the result.",
     "hook": "a challenge or a 'kaun jeetega?' question"},
    {"key": "reveal", "name": "Satisfying reveal",
     "structure": "a satisfying, almost wordless de-shuttering: clip 1 = concrete set inside VAJRA shuttering, clip 2 = the sheet "
                  "comes off cleanly, clip 3 = close-up of the smooth concrete face. One short line per clip at most.",
     "hook": "'dekho kya nikla' style curiosity, no product claim in the hook"},
    {"key": "spot-mistake", "name": "Spot the mistake",
     "structure": "a common slab / column shuttering mistake (missing cover blocks, gaps in shuttering, removing it too early, "
                  "no props). clip 1 = the mistake on site, clip 2 = what it causes, clip 3 = the right way (VAJRA sheets in "
                  "shot, not the main point). Educational, not an ad.",
     "hook": "'is site pe galti dhoondo' / 'ye galti mat karna'"},
    {"key": "myth-fact", "name": "Myth vs fact",
     "structure": "one belief contractors have about plastic / PP shuttering (kil nahi lagti, kamzor hoti hai, garmi mein "
                  "pighalti hai, finish kharab). clip 1 = someone says the myth, clip 2 = it is tested on site, clip 3 = the fact.",
     "hook": "state the myth as a question"},
    {"key": "site-comedy", "name": "Site comedy",
     "structure": "a short relatable comedy beat between a contractor (thekedar), a mistri and a site owner (seth) about "
                  "shuttering. clip 1 = setup, clip 2 = the twist, clip 3 = the punchline, where VAJRA is the reason it worked.",
     "hook": "a funny line someone on site really says"},
    {"key": "how-to", "name": "How-to steps",
     "structure": "a 3-step how-to with VAJRA sheets: fixing column shuttering, cutting a sheet to size, or cleaning after "
                  "de-shuttering. clip 1 = step 1, clip 2 = step 2, clip 3 = step 3 and the finished result.",
     "hook": "'3 steps mein' / 'aise lagate hain'"},
    {"key": "one-man", "name": "Strength / light weight proof",
     "structure": "the moment someone is surprised how light a VAJRA sheet is: clip 1 = a worker expects it to be heavy, "
                  "clip 2 = lifts it alone, clip 3 = carries it across the site and fixes it.",
     "hook": "the surprise reaction, e.g. 'itna halka?'"},
    {"key": "tough-site", "name": "Tough conditions",
     "structure": "VAJRA working where plywood suffers: rain, mud, wet curing, a hot roof. clip 1 = the hard condition, "
                  "clip 2 = VAJRA in use there, clip 3 = still clean and ready for the next slab.",
     "hook": "show the condition, never ask 'kya ply waterproof hai'"},
    {"key": "question", "name": "Comment question",
     "structure": "an honest choice for the viewer: plywood or PP shuttering, for a slab / column / beam. clip 1 = both shown, "
                  "clip 2 = one point for each, clip 3 = 'aap kya use karte ho? comment karo' with VAJRA on site.",
     "hook": "a direct A-or-B question to contractors"},
    {"key": "day-on-site", "name": "Day on site",
     "structure": "a quick 'one slab day' story from morning to evening on a real site: clip 1 = sheets arrive and go up, "
                  "clip 2 = the pour, clip 3 = evening, the site is clean and the sheets are stacked for the next job.",
     "hook": "a time stamp hook, e.g. 'subah 7 baje site pe'"},
    {"key": "reasons", "name": "3 reasons",
     "structure": "3 quick reasons contractors switch (light, cuts easily, smooth finish, washes clean), one reason per clip, "
                  "each shown on screen, never a number of uses and never a price.",
     "hook": "'3 wajah' style list hook"},
]
BY_KEY = {f["key"]: f for f in FORMATS}


def pick(history, scores=None, avoid_last=4):
    """history: format keys of past reels, oldest first. scores: {key: plays vs median} from the growth loop.
    Never a format from the last `avoid_last` reels; among the rest the least recently used wins, ties go to the better
    scored one, with a little randomness so new formats get tried."""
    recent = set(history[-avoid_last:])
    last = {k: i for i, k in enumerate(history)}
    pool = [f for f in FORMATS if f["key"] not in recent] or FORMATS
    sc = scores or {}
    return min(pool, key=lambda f: (last.get(f["key"], -1), -sc.get(f["key"], 1.0), random.random()))

def log_format(rid, key):
    """{reel id: format key} in social/formats-log.json, read by growth.py to score formats by real plays."""
    p = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "formats-log.json")
    try:
        d = json.load(open(p, encoding="utf-8"))
    except Exception:
        d = {}
    d[rid] = key
    json.dump(d, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
