"""Legge lo stato impianti di Sella Nevea da turismofvg.it (Infoneve) e scrive lifts.json."""
import urllib.request, urllib.parse, re, json, html, pathlib, datetime, time
URL = "https://www.turismofvg.it/montagna/infoneve?hub=sella&day=today&type=4"
UA = {"User-Agent": "Mozilla/5.0 (freeride-sella status bot)"}
OUT = pathlib.Path("lifts.json")

def get(u, headers=None, timeout=25):
    return urllib.request.urlopen(urllib.request.Request(u, headers=headers or UA), timeout=timeout).read().decode("utf-8", "replace")

# turismofvg.it dal 4/12/2026 va in timeout dai server GitHub -> ripieghi tramite proxy di lettura
def fetch_page(URL=URL):
    errs = []
    try: return get(URL), "direct", errs
    except Exception as e: errs.append(f"direct: {e}")
    for name, u, hd in [
        ("jina", "https://r.jina.ai/" + URL, {"X-Return-Format": "html", "X-Timeout": "40", "X-Locale": "it-IT", "Accept-Language": "it-IT,it", "User-Agent": UA["User-Agent"]}),
        ("allorigins", "https://api.allorigins.win/raw?url=" + urllib.parse.quote(URL, safe=""), UA),
    ]:
        for attempt in range(3):
            try:
                h = get(u, hd, timeout=60)
                if "c-snowreportdetail__tablerow" in h: return h, name, errs
                errs.append(f"{name}: no table ({len(h)} B)")
            except Exception as e: errs.append(f"{name}: {e}")
            time.sleep(8 * (attempt + 1))
    raise RuntimeError("; ".join(errs))

def parse_lifts(h):
    lifts = []
    for block in re.split(r'<div class="c-snowreportdetail__tablerow"[^>]*>', h)[1:]:
        n = re.search(r'tablerowname@portrait"[^>]*>\s*<span>(.*?)</span>', block, re.S)
        s = re.search(r'o-status--([\w-]+)', block)
        if not n or not s: continue
        name = html.unescape(n.group(1)).strip()
        name = re.sub(r"^\d+\s+", "", name)
        name = re.sub(r"\s*-\s*\d+\s*posti$", "", name)
        lifts.append({"name": name, "status": s.group(1)})
    return lifts

def main():
    now = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="minutes")
    try:
        h, via, errs = fetch_page()
    except Exception as e:
        old = json.loads(OUT.read_text()) if OUT.exists() else {}
        old["error"] = f"fetch failed {now}: {e}"
        OUT.write_text(json.dumps(old, ensure_ascii=False, indent=1)); return
    lifts = parse_lifts(h)
    a = re.search(r'c-snowreportdetail__headeralert"[^>]*>(.*?)</div>', h, re.S)
    alert = html.unescape(re.sub(r"<[^>]+>", " ", a.group(1))).strip() if a else ""
    # domani (stessa pagina con day=tomorrow)
    tom = None
    try:
        time.sleep(10)
        ht, _, _ = fetch_page(URL.replace("day=today", "day=tomorrow"))
        tl = parse_lifts(ht)
        if tl:
            d = (datetime.datetime.now(datetime.timezone.utc) + datetime.timedelta(hours=1, days=1)).date().isoformat()  # ora italiana (circa)
            tom = {"date": d, "lifts": tl}
    except Exception: pass
    old = json.loads(OUT.read_text()) if OUT.exists() else {}
    mods = set()
    hrefs = [m for t in re.findall(r'<link[^>]*>', h) if 'stylesheet' in t or '.css' in t for m in re.findall(r'href="([^"]+)"', t)]
    for href in (hrefs if via == "direct" else []):
        try: mods |= set(re.findall(r'\.o-status--([\w-]+)', get(urllib.parse.urljoin(URL, href))))
        except Exception: pass
    if not mods: mods = set(old.get("css_modifiers") or [])
    if not lifts:
        old["error"] = f"no lifts parsed {now} via {via}"
        OUT.write_text(json.dumps(old, ensure_ascii=False, indent=1)); return
    data = {"source": URL, "lifts": lifts, "alert": alert, "css_modifiers": sorted(mods)}
    data["tomorrow"] = tom if tom is not None else old.get("tomorrow")  # il client lo mostra solo se "date" = domani
    if {k: old.get(k) for k in data} == data:
        old["checked"] = now; old.pop("error", None); data = old
    else:
        data["updated"] = now; data["checked"] = now
    data["via"] = via
    OUT.write_text(json.dumps(data, ensure_ascii=False, indent=1))

main()
