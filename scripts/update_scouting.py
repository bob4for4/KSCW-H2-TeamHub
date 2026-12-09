"""Collect full-game videos of league games for the Scouting box.

Unicorn 02 Spreitenbach and Opfikon Basket Wolves post nearly every league game
in full on YouTube. This reads their channel feeds (newest 15 videos each), keeps
full games between two teams of our league, links each to its game in
data/league.json, and adds it to data/scouting-videos.json. Old entries stay,
because the feed only lists the newest videos.

The hub shows an opponent's latest full games in the Scouting box from 14 days
before we play them (next to the rows from the Scouting tab of the sheet).

Run: python scripts/update_scouting.py   (from the h2-hub folder)
"""
import json
import os
import re
import ssl
import sys
import urllib.request
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEAGUE = os.path.join(ROOT, "data", "league.json")
OUT = os.path.join(ROOT, "data", "scouting-videos.json")

CHANNELS = {
    "Unicorn 02 Spreitenbach": "UCVK7KVTxMEOdzKhRDjCcWpQ",
    "Opfikon Basket Wolves": "UC5w_JWIRWrmk7mJiG_ESC1g",
}
# Title words -> a word found in the league's team name.
TEAM_WORDS = [
    ("rams", "Rams"), ("wolves", "Wolves"), ("frauenfeld", "Frauenfeld"),
    ("grbb", "GRBB"), ("chur", "GRBB"), ("zug", "Zug"), ("bzo", "BZO"),
    ("highlanders", "BZO"), ("wohlen", "Wohlen"), ("schaan", "Schaan"),
    ("woodchucks", "Schaan"), ("unicorn", "Unicorn"), ("spreitenbach", "Unicorn"),
    ("wiedikon", "Wiedikon"), ("kscw", "Wiedikon"),
]
FULL = re.compile(r"full game|gamevideo|game footage|game video", re.I)
NOT_FULL = re.compile(r"highlight|final \d", re.I)
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}


def teams_in(title):
    low = title.lower()
    hits = sorted((low.find(w), t) for w, t in TEAM_WORDS if w in low)
    out = []
    for _, t in hits:
        if t not in out:
            out.append(t)
    return out


def ssl_context():
    # python.org installs on macOS ship without system certificates
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def feed(channel_id):
    url = "https://www.youtube.com/feeds/videos.xml?channel_id=" + channel_id
    req = urllib.request.Request(url, headers={"User-Agent": "h2-hub"})
    with urllib.request.urlopen(req, timeout=30, context=ssl_context()) as resp:
        root = ET.fromstring(resp.read())
    for e in root.findall("a:entry", NS):
        yield {
            "id": e.find("yt:videoId", NS).text,
            "title": e.find("a:title", NS).text or "",
            "published": (e.find("a:published", NS).text or "")[:10],
        }


def match_game(video, games):
    """The league game this video shows: same two teams, latest one played on or before upload."""
    if not FULL.search(video["title"]) or NOT_FULL.search(video["title"]):
        return None
    t = teams_in(video["title"])
    if len(t) != 2:
        return None
    best = None
    for g in games:
        names = (g.get("home", ""), g.get("away", ""))
        if not g.get("date") or g["date"] > video["published"]:
            continue
        if all(any(w in n for n in names) for w in t):
            if best is None or g["date"] > best["date"]:
                best = g
    return best


def main(extra=None):
    with open(LEAGUE, encoding="utf-8") as f:
        season = json.load(f)["seasons"][0]
    games = season["games"]
    try:
        with open(OUT, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        data = {}
    if data.get("season") != season["season"]:
        data = {"season": season["season"], "videos": []}
    known = {v["id"] for v in data["videos"]}
    videos = list(extra or [])
    for name, cid in CHANNELS.items():
        try:
            videos += [dict(v, channel=name) for v in feed(cid)]
        except Exception as e:  # a feed that is down shouldn't stop the run
            print("Could not read", name, e, file=sys.stderr)
    added = 0
    for v in videos:
        if v["id"] in known:
            continue
        g = match_game(v, games)
        if not g:
            continue
        data["videos"].append({"id": v["id"], "date": g["date"], "home": g["home"], "away": g["away"],
                               "number": g.get("number", ""), "channel": v.get("channel", ""), "title": v["title"]})
        known.add(v["id"])
        added += 1
        print("Added", g["date"], g["home"], "vs", g["away"], v["id"])
    data["videos"].sort(key=lambda v: v["date"], reverse=True)
    data["_note"] = "Made by scripts/update_scouting.py from the Unicorn 02 and Opfikon Wolves YouTube channels. Full league games only."
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print(added, "new video(s),", len(data["videos"]), "in total.")


if __name__ == "__main__":
    main()
