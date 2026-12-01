"""לוח שידורים ל-MopTV: מוריד לוחות XMLTV מ-epgshare01.online, לוקח רק את הערוצים שב-epg_map.json,
ושומר epg.json קטן: לכל ערוץ התוכניות מלפני שעתיים ועד 16 שעות קדימה.

פורמט epg.json:
  {"g": <זמן יצירה, שניות>, "c": {"<שם הערוץ ב-MopTV>": [[התחלה, סוף, "כותרת", "תיאור"], ...]}}
(זמנים בשניות מאז 1970, UTC). הרצה: python epg_build.py"""
import gzip
import html
import io
import json
import re
import sys
import time
import urllib.request
from datetime import datetime

BASE = "https://epgshare01.online/epgshare01/epg_ripper_%s.xml.gz"
BEFORE, AFTER = 2 * 3600, 16 * 3600   # הרענון כל 3 שעות - מספיק עם מרווח
DESC_MAX = 220

PROG = re.compile(r"<programme\s([^>]*)>(.*?)</programme>", re.S)       # סדר התכונות משתנה בין הקבצים
ATTR = re.compile(r'(\w+)="([^"]*)"')
TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.S)
DESC = re.compile(r"<desc[^>]*>(.*?)</desc>", re.S)


def ts(s):
    """20261201021500 +0200 -> שניות UTC"""
    s = s.strip()
    dt = datetime.strptime(s[:14], "%Y%m%d%H%M%S")
    off = 0
    m = re.match(r"([+-])(\d\d)(\d\d)", s[14:].strip())
    if m:
        off = (int(m.group(2)) * 3600 + int(m.group(3)) * 60) * (1 if m.group(1) == "+" else -1)
    return int((dt - datetime(1970, 1, 1)).total_seconds()) - off


def text(x):
    x = html.unescape(re.sub(r"<[^>]+>", "", x or "")).strip()
    return re.sub(r"\s+", " ", x)


def fetch(name):
    req = urllib.request.Request(BASE % name, headers={"User-Agent": "MopTV-EPG/1.0"})
    data = urllib.request.urlopen(req, timeout=300).read()
    return gzip.decompress(data).decode("utf-8", "replace")


def main():
    mp = {k: v for k, v in json.load(open("epg_map.json", encoding="utf-8")).items() if not k.startswith("_")}
    wanted = {}                                     # file -> set of ids
    for srcs in mp.values():
        for f, cid in srcs:
            wanted.setdefault(f, set()).add(cid)
    now = int(time.time())
    progs = {}                                      # (file, id) -> list
    for f in sorted(wanted):
        try:
            x = fetch(f)
        except Exception as e:
            print("  %s: הורדה נכשלה: %s" % (f, e), file=sys.stderr)
            continue
        n = 0
        for attrs, body in PROG.findall(x):
            at = dict(ATTR.findall(attrs))
            cid, start, stop = at.get("channel", ""), at.get("start", ""), at.get("stop", "")
            if cid not in wanted[f]:
                continue
            try:
                a, b = ts(start), ts(stop)
            except ValueError:
                continue
            if b < now - BEFORE or a > now + AFTER:
                continue
            t = TITLE.search(body)
            d = DESC.search(body)
            desc = text(d.group(1)) if d else ""
            if len(desc) > DESC_MAX:
                desc = desc[:DESC_MAX].rsplit(" ", 1)[0] + "…"
            progs.setdefault((f, cid), []).append([a, b, text(t.group(1)) if t else "", desc])
            n += 1
        print("  %s: %d תוכניות" % (f, n))
    out, missing = {}, []
    for name, srcs in mp.items():
        for f, cid in srcs:
            lst = progs.get((f, cid))
            if lst:
                lst.sort()
                out[name] = lst
                break
        else:
            missing.append(name)
    res = {"g": now, "c": out}
    with io.open("epg.json", "w", encoding="utf-8") as fh:
        json.dump(res, fh, ensure_ascii=False, separators=(",", ":"))
    print("epg.json: %d ערוצים עם לוח, %d בלי: %s" % (len(out), len(missing), ", ".join(missing)))


if __name__ == "__main__":
    main()
