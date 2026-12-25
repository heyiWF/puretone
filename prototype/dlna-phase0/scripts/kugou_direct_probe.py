#!/usr/bin/env python3
"""KuGou direct-link probe: resolve URLs via a local KuGouMusicApi server and fetch them
with a bare HTTP client (no UA / Referer / Cookie), emulating a DLNA renderer pulling the stream.

Prereq: KuGouMusicApi (submodule server/) running locally with platform=lite:
  cd server && npm install && echo "platform='lite'" > .env && PORT=3100 node app.js
Usage:
  KUGOU_API_BASE=http://127.0.0.1:3100 python kugou_direct_probe.py [single|batch]
"""
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

API = os.environ.get("KUGOU_API_BASE", "http://127.0.0.1:3100")
DFID = os.environ.get("KUGOU_DFID", "")
HERE = Path(__file__).resolve().parent


def api_get(path):
    req = urllib.request.Request(API + path)
    with urllib.request.urlopen(req, timeout=25) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


def ensure_dfid():
    global DFID
    if not DFID:
        DFID = (api_get("/register/dev").get("data") or {}).get("dfid", "")
    return DFID


def search(keyword, pagesize=3):
    q = urllib.parse.quote(keyword)
    d = api_get(f"/search?keywords={q}&page=1&pagesize={pagesize}")
    return d.get("data", {}).get("lists", []) or []


def resolve(hash_, album_id, quality):
    q = urllib.parse.urlencode(
        {"hash": hash_, "album_id": album_id or 0, "quality": quality, "free_part": 1, "cookie": f"dfid={ensure_dfid()};"}
    )
    try:
        d = api_get("/song/url?" + q)
    except Exception as e:
        return {"ok": False, "err": type(e).__name__}
    urls = d.get("url") or []
    if not urls:
        return {"ok": False, "err": "no media URL"}
    return {
        "ok": True,
        "url": urls[0],
        "ext": (d.get("extName") or ""),
        "fileSize": d.get("fileSize"),
        "bitrate": d.get("bitrate"),
        "duration": d.get("timeLength"),
    }


def probe_http(url, timeout=12):
    """No UA / no cookie / no referer: exactly what a bare DLNA renderer sends."""
    req = urllib.request.Request(url, headers={"Range": "bytes=0-1023"})
    t0 = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            data = r.read(1024)
            return {
                "status": r.status,
                "len": len(data),
                "contentType": r.headers.get("Content-Type"),
                "contentRange": r.headers.get("Content-Range"),
                "acceptRanges": r.headers.get("Accept-Ranges"),
                "server": r.headers.get("Server"),
                "ms": int((time.time() - t0) * 1000),
            }
    except urllib.error.HTTPError as e:
        return {"status": e.code, "error": e.reason}
    except Exception as e:
        return {"status": None, "error": type(e).__name__}


KEYWORDS = [
    ("周杰伦 晴天", 2), ("林俊杰 江南", 2), ("邓紫棋 光年之外", 2), ("五月天 突然好想你", 2),
    ("陈奕迅 十年", 2), ("毛不易 消愁", 2), ("薛之谦 演员", 2), ("许嵩 有何不可", 2),
    ("汪苏泷 有点甜", 2), ("赵雷 成都", 2), ("纯音乐 钢琴", 2), ("Taylor Swift Love Story", 2),
]


def run_single():
    items = search("周杰伦 晴天", 1)
    it = items[0]
    for q, h in (("128", it["FileHash"]), ("320", it.get("HQFileHash") or it["FileHash"]), ("flac", it.get("SQFileHash") or "")):
        if not h:
            continue
        r = resolve(h, it.get("AlbumID"), q)
        print("==", q, r.get("ok"), r.get("ext"), r.get("fileSize"), r.get("bitrate"), r.get("duration"), r.get("err", ""))
        if r.get("ok"):
            print("   host:", urllib.parse.urlsplit(r["url"]).hostname)
            print("   http:", probe_http(r["url"]))


def run_batch():
    out = []
    seen = set()
    for kw, n in KEYWORDS:
        try:
            items = search(kw, n)
        except Exception as e:
            print("SEARCH FAIL", kw, type(e).__name__)
            continue
        for it in items:
            key = it.get("FileHash")
            if not key or key in seen:
                continue
            seen.add(key)
            rec = {
                "keyword": kw,
                "song": it.get("SongName"),
                "singer": it.get("SingerName"),
                "duration": it.get("Duration"),
                "payType": it.get("PayType"),
                "priv": it.get("Privilege"),
                "fileSize": it.get("FileSize"),
                "hash": key,
                "albumId": it.get("AlbumID"),
                "qualities": {},
            }
            for q, h in (("128", key), ("320", it.get("HQFileHash") or ""), ("flac", it.get("SQFileHash") or "")):
                if not h:
                    continue
                r = resolve(h, it.get("AlbumID"), q)
                qrec = {"ok": r.get("ok"), "err": r.get("err")}
                if r.get("ok"):
                    u = r["url"]
                    h2 = probe_http(u)
                    qrec.update({
                        "host": urllib.parse.urlsplit(u).hostname,
                        "ext": r.get("ext"),
                        "fileSize": r.get("fileSize"),
                        "http": h2,
                        "trial60": (h2.get("contentRange") or "").endswith("/960116"),
                    })
                rec["qualities"][q] = qrec
                time.sleep(0.2)
            out.append(rec)
            c = rec["qualities"]

            def summ(q):
                x = c.get(q)
                if not x:
                    return "-"
                if not x.get("ok"):
                    return "ERR"
                h = x["http"]
                return f"{h.get('status')}/{h.get('contentRange', '')}/{h.get('contentType')}"

            print(
                f"{kw[:6]:8s} | {rec['singer'][:8]:8s} - {rec['song'][:14]:14s} | pay={rec['payType']} dur={rec['duration']} | "
                f"128:{summ('128')} | 320:{summ('320')} | flac:{summ('flac')}",
                flush=True,
            )
    dest = HERE.parent / "data" / "kugou_batch_results.json"
    dest.parent.mkdir(exist_ok=True)
    dest.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("TOTAL", len(out))


if __name__ == "__main__":
    mode = sys.argv[1] if len(sys.argv) > 1 else "single"
    if mode == "batch":
        run_batch()
    else:
        run_single()
