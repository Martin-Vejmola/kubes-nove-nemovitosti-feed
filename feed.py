# -*- coding: utf-8 -*-
"""Nove nemovitosti z kubesreality.cz -> RSS pro Ecomail (1 polozka = souhrn za 14 dni).

Kazdy den: projde vypis /nemovitosti/, nove inzeraty ulozi do state.json (datum prvniho
vyskytu). Kazde druhe pondeli (BATCH_ANCHOR + 14 dni) vznikne jedna RSS polozka se
souhrnem inzeratu pridanych za poslednich 14 dni. Ecomail automatizace (trigger RSS,
uterky) posle e-mail jen tehdy, kdyz ve feedu najde novou polozku.
"""
import datetime as dt
import html
import json
import os
import re
import sys
import time
import urllib.request
from email.utils import format_datetime
from zoneinfo import ZoneInfo

BASE = "https://kubesreality.cz"
TZ = ZoneInfo("Europe/Prague")
BATCH_ANCHOR = dt.datetime(2026, 12, 14, 0, 0, tzinfo=TZ)  # pondeli, souhrny po 14 dnech
PERIOD = dt.timedelta(days=14)
# prvni ostry souhrn (14. 12.) bere vse od 1. 11., at kupujici dostanou i listopadove novinky
FIRST_WINDOW_START = {"2026-12-14": dt.datetime(2026, 11, 1, 0, 0, tzinfo=TZ)}
KEEP_ITEMS = 8
HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "state.json")
FEED = os.path.join(HERE, "docs", "feed.xml")
UTM = "utm_source=ecomail&utm_medium=email&utm_campaign=nove-nemovitosti-kupujici"
UA = "Mozilla/5.0 (compatible; kubes-feed/1.0)"
PIXEL = "https://martin-vejmola.github.io/kubes-nove-nemovitosti-feed/p.gif"


def get(url):
    for i in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            return urllib.request.urlopen(req, timeout=40).read().decode("utf-8", "replace")
        except Exception:
            if i == 2:
                raise
            time.sleep(5)


def clean(s):
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", s or ""))).strip()


def scrape_index():
    """Vrati {id: {url, desc}} ze vsech stranek vypisu."""
    found, page = {}, 1
    while page < 30:
        url = f"{BASE}/nemovitosti/" + ("" if page == 1 else f"strana-{page}/")
        h = get(url)
        boxes = h.split('class="nemo-box"')[1:]
        new = 0
        for b in boxes:
            m = re.search(r'href="(/nemovitosti/[a-z0-9-]+-(\d{5,})/)"', b)
            if not m or m.group(2) in found:
                continue
            d = re.search(r'<p class="desc">(.*?)</p>', b, re.S)
            found[m.group(2)] = {"url": BASE + m.group(1), "desc": clean(d.group(1)) if d else ""}
            new += 1
        if not new:
            break
        page += 1
    return found


def first_sentence(text, limit=220):
    text = text.strip()
    s = text
    for m in re.finditer(r"[.!?](?=\s+[A-ZÁČĎÉĚÍŇÓŘŠŤÚŮÝŽ]|$)", text):
        word = re.search(r"(\S+)$", text[:m.start()])
        w = word.group(1) if word else ""
        if m.start() >= 30 and (len(w) > 3 or w.isdigit()):  # ne zkratky typu „J.“, „nám.“
            s = text[:m.end()]
            break
    if len(s) > limit:
        s = s[:limit].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return s


def fmt_price(raw):
    digits = re.sub(r"\D", "", raw.split(",")[0])
    if not digits or int(digits) == 0:
        return "Cena na dotaz"
    return f"{int(digits):,}".replace(",", " ") + " Kč"


def scrape_detail(url):
    h = get(url)
    h1 = re.search(r"<h1[^>]*>(.*?)</h1>", h, re.S)
    title = clean(h1.group(1)) if h1 else ""
    title = title.replace("㎡", " m²").replace("  ", " ")
    price = re.search(r'class="[^"]*real_cena_info_castka[^"]*"[^>]*>(.*?)</(?:div|p)>', h, re.S)
    addr = re.search(r'class="[^"]*r_adresa_dva[^"]*"[^>]*>(.*?)</div>', h, re.S)
    op = re.search(r'<div class="raz">\s*Operace:\s*</div>\s*<div class="dva[^"]*">(.*?)</div>', h, re.S)
    og = re.search(r'<meta property="og:image" content="([^"]+)"', h)
    stamps = [int(x) for x in re.findall(r"/(\d{10})-\d+\.jpg", h)]
    return {
        "title": title,
        "price": fmt_price(clean(price.group(1))) if price else "Cena na dotaz",
        "place": re.sub(r"\s+\d+[\w/]*$", "", clean(re.split(r"<br\s*/?>", addr.group(1))[0])) if addr else "",
        "operation": clean(op.group(1)) if op else "",
        "image": og.group(1) if og else "",
        "photo_ts": min(stamps) if stamps else None,
    }


def nice_name(title, place=""):
    name = re.sub(r"^(Prodej|Pronájem|Dražba)\s+", "", title).strip()
    parts = [p.strip() for p in name.split(",")]
    head = re.sub(r"^(komerční|ostatní)\s+(?=\S)", "", parts[0], flags=re.I).lower()
    head = head.replace("pozemek bydlení", "pozemek pro bydlení")
    parts[0] = head[:1].upper() + head[1:]
    if len(parts) > 1 and place and parts[-1].startswith(place):
        parts = parts[:-1]  # obec je v radku pod nazvem
    return ", ".join(parts)


def img_url(u):
    """og:image ma bile okraje (vab800x600) a cizi domenu; 800x600 je orez na 4:3 bez okraju."""
    m = re.search(r"/img/(reality/\d+/[0-9a-f]+)/[a-z]*\d+x\d+/([^/?]+)", u or "")
    return f"{BASE}/img/{m.group(1)}/800x600/{m.group(2)}" if m else (u or "")


def card(it, nid):
    it = dict(it, image=img_url(it.get("image")))
    name = nice_name(it["title"], it.get("place", ""))
    op = it.get("operation", "")
    meta = " · ".join(x for x in (it.get("place"), op if op and op != "Prodej" else "") if x)
    url = f'{it["url"]}?{UTM}&utm_content={nid}'
    e = html.escape
    img = (f'<tr><td style="padding:0;"><a href="{e(url)}" target="_blank" style="text-decoration:none;">'
           f'<img src="{e(it["image"])}" alt="{e(name)}" width="600" style="display:block;width:100%;max-width:600px;height:auto;'
           f'border:0;border-radius:10px 10px 0 0;"></a></td></tr>') if it.get("image") else ""
    return (
        '<table role="presentation" width="100%" cellpadding="0" cellspacing="0" border="0" '
        'style="background:#043836;border-radius:10px;margin:0 0 16px 0;border-collapse:separate;">'
        f'{img}<tr><td style="padding:22px 30px 26px 30px;font-family:Inter,Lato,Arial,sans-serif;">'
        f'<p style="margin:0 0 4px 0;font-size:21px;line-height:1.3;color:#FFFFFF;font-weight:800;">{e(name)}</p>'
        f'<p style="margin:0 0 10px 0;font-size:15px;line-height:1.5;color:#DEDBCC;">{e(meta)}</p>'
        f'<p style="margin:0 0 12px 0;font-size:22px;line-height:1.3;color:#F2FF58;font-weight:800;">{e(it["price"])}</p>'
        f'<p style="margin:0 0 18px 0;font-size:15px;line-height:1.55;color:#FFFFFF;">{e(first_sentence(it.get("desc", "")))}</p>'
        '<table role="presentation" cellpadding="0" cellspacing="0" border="0" style="border-collapse:separate;"><tr>'
        '<td bgcolor="#F2FF58" style="border-radius:10px;background:#F2FF58;">'
        f'<a href="{e(url)}" target="_blank" style="display:inline-block;padding:15px 30px;font-family:Inter,Lato,Arial,sans-serif;'
        'font-size:16px;font-weight:700;line-height:100%;color:#043836;text-decoration:none;border-radius:10px;">'
        'Prohlédnout nemovitost</a></td></tr></table></td></tr></table>'
    )


def places_title(items):
    places = []
    for it in items:
        p = it.get("place") or it.get("title")
        if p and p not in places:
            places.append(p)
    if not places:
        return "nové nemovitosti"
    if len(places) > 3:
        return ", ".join(places[:3]) + " a další"
    return places[0] if len(places) == 1 else ", ".join(places[:-1]) + " a " + places[-1]


def batch_days(now):
    days, b = [], BATCH_ANCHOR - PERIOD
    while b <= now:
        days.append(b)
        b += PERIOD
    return days


def main():
    now = dt.datetime.now(TZ)
    state = json.load(open(STATE, encoding="utf-8")) if os.path.exists(STATE) else {"listings": {}, "batches": {}}
    initial = not state["listings"]
    index = scrape_index()
    if not index:
        print("Vypis je prazdny, nic nemenim.", file=sys.stderr)
        sys.exit(1)
    for nid, base in index.items():
        rec = state["listings"].get(nid)
        if rec is None:
            det = scrape_detail(base["url"])
            seen = now
            if initial and det["photo_ts"]:
                seen = min(now, dt.datetime.fromtimestamp(det["photo_ts"], TZ))
            rec = dict(det, url=base["url"], desc=base["desc"], first_seen=seen.isoformat())
            state["listings"][nid] = rec
            time.sleep(1)
        rec["active"] = True
        rec["last_seen"] = now.isoformat()
    for nid, rec in state["listings"].items():
        if nid not in index:
            rec["active"] = False

    # souhrny: jednou vydane se uz nemeni
    for b in batch_days(now):
        key = b.date().isoformat()
        if key in state["batches"]:
            continue
        start = FIRST_WINDOW_START.get(key, b - PERIOD)
        ids = [nid for nid, r in state["listings"].items()
               if r.get("active") and start < dt.datetime.fromisoformat(r["first_seen"]) <= b]
        ids.sort(key=lambda n: -int(n))
        state["batches"][key] = {"ids": ids, "released": now.isoformat()}

    items = []
    for key in sorted(state["batches"], reverse=True):
        ids = state["batches"][key]["ids"]
        if not ids:
            continue
        recs = [dict(state["listings"][n]) for n in ids]
        b = dt.datetime.fromisoformat(key).replace(hour=6, tzinfo=TZ)
        # Ecomail z popisu vyrizne PRVNI <img> (bere ho jako obrazek clanku) -> obetujeme mu pruhledny pixel
        body = (f'<img src="{PIXEL}" width="1" height="1" alt="" style="display:block;width:1px;height:1px;border:0;">'
                + "".join(card(r, n) for r, n in zip(recs, ids)))
        items.append(
            "<item>"
            f"<title>{html.escape(places_title(recs))}</title>"
            f"<link>{BASE}/nemovitosti/?{html.escape(UTM)}&amp;utm_content=vse</link>"
            f'<guid isPermaLink="false">kubes-nove-nemovitosti-{key}</guid>'
            f"<pubDate>{format_datetime(b)}</pubDate>"
            f"<category>{len(ids)}</category>"
            f"<thumb>{html.escape(img_url(recs[0].get('image', '')))}</thumb>"
            f"<description><![CDATA[{body}]]></description>"
            "</item>"
        )
        if len(items) >= KEEP_ITEMS:
            break
    rss = ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel>'
           "<title>Kubeš Reality: nové nemovitosti</title>"
           f"<link>{BASE}/nemovitosti/</link>"
           "<description>Souhrn nově přidaných nemovitostí za 14 dní</description>"
           "<language>cs</language>"
           f"<lastBuildDate>{format_datetime(now)}</lastBuildDate>"
           + "".join(items) + "</channel></rss>\n")
    os.makedirs(os.path.dirname(FEED), exist_ok=True)
    open(FEED, "w", encoding="utf-8").write(rss)
    state["last_run"] = now.isoformat()
    json.dump(state, open(STATE, "w", encoding="utf-8"), ensure_ascii=False, indent=1, sort_keys=True)
    print(f"inzeratu {len(index)}, souhrnu ve feedu {len(items)}")


if __name__ == "__main__":
    main()
