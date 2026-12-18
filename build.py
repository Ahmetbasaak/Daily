#!/usr/bin/env python3
"""Günlük gündem özeti: RSS çek, kümele, özetle, docs/data/*.json yaz. Sadece standart kütüphane."""
import html
import json
import math
import os
import re
import sys
import tomllib
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

TR = timezone(timedelta(hours=3))  # Türkiye sabit UTC+3
UA = "Mozilla/5.0 (compatible; gundem-bot/1.0)"
KEEP_DAYS = 90


def low(s):
    return s.replace("İ", "i").replace("I", "ı").lower()


def stems(s):
    # Türkçe ekleri kabaca kesmek için ilk 5 harf yeterli
    return {w[:5] for w in re.findall(r"[a-zçğıöşü0-9]+", low(s)) if len(w) >= 4}


def clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def local(tag):
    return tag.rsplit("}", 1)[-1]


def text(el, *names):
    for n in names:
        for c in el:
            if local(c.tag) == n and (c.text or "").strip():
                return c.text
    return ""


def parse_date(s):
    d = None
    try:
        d = parsedate_to_datetime(s)
    except Exception:
        try:
            d = datetime.fromisoformat(s.strip().replace("Z", "+00:00"))
        except Exception:
            return None
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def parse_feed(data, feed, now):
    gnews = "news.google.com" in feed["url"]
    out = []
    for e in ET.fromstring(data).iter():
        if local(e.tag) not in ("item", "entry"):
            continue
        title, src = clean(text(e, "title")), feed["name"]
        if gnews and " - " in title:  # "Başlık - Kaynak"
            title, src = title.rsplit(" - ", 1)
        link = text(e, "link").strip()
        if not link:
            link = next((c.get("href") for c in e if local(c.tag) == "link" and c.get("href")), "")
        desc = "" if gnews else clean(text(e, "description", "summary", "encoded", "content"))
        d = parse_date(text(e, "pubDate", "published", "updated", "date")) or now
        if title and link:
            out.append(dict(title=title, link=link, desc=desc, src=src, ts=d))
    return out


def cluster(items):
    """Aynı olayı anlatan haberleri grupla (başlık + açıklamanın başındaki ortak kök oranı)."""
    cl = []
    for it in sorted(items, key=lambda i: i["ts"], reverse=True):
        k = stems(it["title"] + " " + it.get("desc", "")[:200])
        for c in cl:
            common = len(k & c["k"])
            if common >= 4 and common / min(len(k), len(c["k"])) >= 0.4:
                c["items"].append(it)
                break
        else:
            cl.append(dict(k=k, items=[it]))
    return cl


def summarize(texts, title, n=2, maxlen=320):
    """TextRank benzeri çıkarımsal özet: kaynakların açıklamalarından en merkezi cümleler."""
    sents = []
    for t in texts:
        for s in re.split(r"(?<=[.!?])\s+(?=[A-ZÇĞİÖŞÜ0-9\"“‘'])", t):
            s = s.strip()
            if len(s) >= 30 and s not in sents:
                sents.append(s)
    tk = stems(title)
    # başlığın tekrarı olan cümleleri ele (başka cümle kaldıysa)
    fresh = [s for s in sents if len(stems(s) & tk) / max(len(stems(s)), 1) < 0.8]
    sents = fresh or sents
    if not sents:
        return ""
    ks = [stems(s) for s in sents]

    def sim(a, b):
        if len(a) < 2 or len(b) < 2:
            return 0.0
        return len(a & b) / (math.log(len(a)) + math.log(len(b)))

    m = len(sents)
    w = [[sim(ks[i], ks[j]) if i != j else 0.0 for j in range(m)] for i in range(m)]
    rank = [1.0] * m
    for _ in range(20):
        rank = [0.15 + 0.85 * sum(w[j][i] / (sum(w[j]) or 1) * rank[j] for j in range(m)) for i in range(m)]
    picked = []
    for i in sorted(range(m), key=lambda i: -rank[i]):
        if all(len(ks[i] & ks[j]) / max(min(len(ks[i]), len(ks[j])), 1) < 0.6 for j in picked):
            picked.append(i)
        if len(picked) == n:
            break
    out = " ".join(sents[i] for i in sorted(picked))
    if len(out) > maxlen:
        out = out[:maxlen].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return out


def fetch(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=20) as r:
        return r.read()


def build_topic(t, cfg, now):
    kws = [low(k) for k in t.get("keywords", [])]
    items = []
    for f in t["feeds"]:
        try:
            got = parse_feed(fetch(f["url"]), f, now)
        except Exception as ex:
            print(f"WARN {t['id']}/{f['name']}: {ex}", file=sys.stderr)
            continue
        for it in got:
            if now - it["ts"] > timedelta(hours=cfg["max_age_hours"]):
                continue
            if kws and f.get("filter", True) and not any(k in low(it["title"] + " " + it["desc"]) for k in kws):
                continue
            items.append(it)
    stories = []
    ranked = sorted(cluster(items), key=lambda c: (len({i["src"] for i in c["items"]}), max(i["ts"] for i in c["items"])), reverse=True)
    for c in ranked[: cfg["per_topic"]]:
        its = c["items"]
        lead = max(its, key=lambda i: len(i["desc"]))
        srcs = {}
        for i in its:
            srcs.setdefault(i["src"], i["link"])
        stories.append(dict(
            title=lead["title"],
            summary=summarize([i["desc"] for i in its], lead["title"], cfg["summary_sentences"]),
            time=max(i["ts"] for i in its).astimezone(TR).isoformat(timespec="minutes"),
            sources=[dict(name=s, url=u) for s, u in srcs.items()],
        ))
    return stories


def main(cfg_path="config.toml", out="docs/data"):
    with open(cfg_path, "rb") as fh:
        cfg = tomllib.load(fh)
    cfg.setdefault("max_age_hours", 36)
    cfg.setdefault("per_topic", 8)
    cfg.setdefault("summary_sentences", 2)
    now = datetime.now(timezone.utc)
    topics = [dict(id=t["id"], name=t["name"], color=t.get("color", "#888"), stories=build_topic(t, cfg, now)) for t in cfg["topic"]]
    if not any(t["stories"] for t in topics):
        sys.exit("Hiç haber çekilemedi, dosya yazılmadı.")
    day = now.astimezone(TR).strftime("%Y-%m-%d")
    os.makedirs(out, exist_ok=True)
    with open(f"{out}/{day}.json", "w", encoding="utf-8") as fh:
        json.dump(dict(date=day, generated=now.astimezone(TR).isoformat(timespec="minutes"), topics=topics), fh, ensure_ascii=False, indent=1)
    days = sorted((f[:-5] for f in os.listdir(out) if re.fullmatch(r"\d{4}-\d\d-\d\d\.json", f)), reverse=True)
    for d in days[KEEP_DAYS:]:
        os.remove(f"{out}/{d}.json")
    with open(f"{out}/index.json", "w") as fh:
        json.dump(dict(dates=days[:KEEP_DAYS]), fh)
    print(f"{day}: {sum(len(t['stories']) for t in topics)} haber")


if __name__ == "__main__":
    main(*sys.argv[1:3])
