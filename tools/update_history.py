"""History of European boat wakeboard championships from IWWF EMS (Calendar & Results).

EMS filters (as agreed with the Council): Discipline = Wakeboard Boat, Confederation = Europe,
Homologation = 5 STAR, start date from 10.11.2021. Additionally only Confederation Championships
(type RACHP) are kept, cancelled and not yet finished events are skipped.
For each championship the Open Men and Open Women podium is read from the EMS competition page.

Usage:  python3 tools/update_history.py versions/v5
Writes: <version>/data/history.json and the block between
        <!-- EMS-HISTORY:START --> and <!-- EMS-HISTORY:END --> in index.html and published.html.
On any problem the script exits with an error and leaves the previous data untouched.
Only the Python standard library is used.
"""
import html, http.cookiejar, json, os, re, sys, urllib.parse, urllib.request
from datetime import datetime, timezone

BASE = "https://ems.iwwf.sport"
START_DATE = "10/11/2021"
UA = "Mozilla/5.0 (IWWF Europe Wakeboard Council history sync)"
PODIUM = [("men", "Open Men"), ("women", "Open Women")]
COUNTRIES = {
    "AUT": "Austria", "BEL": "Belgium", "BUL": "Bulgaria", "CRO": "Croatia", "CYP": "Cyprus", "CZE": "Czechia",
    "DEN": "Denmark", "ESP": "Spain", "EST": "Estonia", "FIN": "Finland", "FRA": "France", "GBR": "Great Britain",
    "GER": "Germany", "GRE": "Greece", "HUN": "Hungary", "IRL": "Ireland", "ISR": "Israel", "ITA": "Italy",
    "LAT": "Latvia", "LTU": "Lithuania", "LUX": "Luxembourg", "MLT": "Malta", "MON": "Monaco", "NED": "Netherlands",
    "NOR": "Norway", "POL": "Poland", "POR": "Portugal", "ROU": "Romania", "SLO": "Slovenia", "SRB": "Serbia",
    "SUI": "Switzerland", "SVK": "Slovakia", "SWE": "Sweden", "TUR": "Turkey", "UKR": "Ukraine",
}


def opener():
    o = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    o.addheaders = [("User-Agent", UA), ("X-Requested-With", "XMLHttpRequest")]
    return o


def text(s):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).split())


def ems_date(s):
    return datetime.fromtimestamp(int(re.search(r"-?\d+", s).group(0)) / 1000, timezone.utc)


def load_calendar(o):
    o.open(BASE + "/Calendar", timeout=60).read()
    cols = ["CompetitionDate", "DisciplineName", "CompetitionTypeAbbr", "HomologationAbbr", "Abbr",
            "CompetitionName", "", "SiteName", "", ""]
    data = [("draw", "1"), ("start", "0"), ("length", "1000"), ("search[value]", ""), ("search[regex]", "false"),
            ("order[0][column]", "0"), ("order[0][dir]", "asc")]
    for i, name in enumerate(cols):
        data += [("columns[%d][data]" % i, str(i)), ("columns[%d][name]" % i, name),
                 ("columns[%d][searchable]" % i, "true"), ("columns[%d][orderable]" % i, "true"),
                 ("columns[%d][search][value]" % i, ""), ("columns[%d][search][regex]" % i, "false")]
    data += [("name", ""), ("code", ""), ("site", ""), ("startdate", START_DATE), ("enddate", "31/12/2099"),
             ("discipline", "8"), ("homologation", ""), ("confederationId", "1"), ("country", ""),
             ("onlylive", "false"), ("onlycashprize", "false"), ("competitionType", "")]
    r = o.open(BASE + "/Calendar/LoadCalendar", urllib.parse.urlencode(data).encode(), timeout=60).read()
    rows = json.loads(r.decode("utf-8"))["data"]
    if not rows:
        raise RuntimeError("EMS calendar returned no competitions")
    bad = {x["DisciplineName"] for x in rows} - {"Wakeboard Boat"}
    if bad:
        raise RuntimeError("EMS calendar filter not applied, disciplines: %s" % bad)
    return rows


def podium(page, label):
    m = re.search(r">\s*%s Wakeboard Results\s*</a>(.*?)</table>" % re.escape(label), page, re.S)
    if not m:
        return []
    out = []
    for tr in re.findall(r"<tr>(.*?)</tr>", m.group(1).split("<tbody>", 1)[-1], re.S):
        cells = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        if len(cells) < 5 or not text(cells[0]).isdigit():
            continue
        place = int(text(cells[0]))
        if place > 3:
            break
        link = re.search(r'href="([^"]+)"', cells[2])
        out.append({"place": place, "name": text(cells[2]), "fed": text(cells[4]).lstrip("*"),
                    "profile": BASE + link.group(1) if link else None})
    return out


def display_name(o, row, cache):
    """EMS result tables mix name orders; the athlete profile always has 'SURNAME Firstname'.
    Returns 'Firstname SURNAME' (IWWF style); falls back to the result table name."""
    url = row["profile"]
    if not url:
        return row["name"]
    if url not in cache:
        try:
            page = o.open(url, timeout=60).read().decode("utf-8", "replace")
            raw = text(re.search(r'<div class="e">(.*?)</div>', page, re.S).group(1))
            words = raw.split()
            k = 0
            while k < len(words) and words[k] == words[k].upper() and any(c.isalpha() for c in words[k]):
                k += 1
            cache[url] = " ".join(words[k:] + words[:k]) if 0 < k < len(words) else raw
        except Exception:
            cache[url] = row["name"]
    return cache[url]


def collect():
    o = opener()
    now = datetime.now(timezone.utc)
    events, names = [], {}
    for x in load_calendar(o):
        if x["HomologationAbbr"] != "5 STAR" or x["CompetitionTypeAbbr"] != "RACHP" or x["IsCancelled"]:
            continue
        start, end = ems_date(x["StartDate"]), ems_date(x["EndDate"])
        if end > now:
            continue
        url = BASE + "/Competitions/Details?Id=" + x["Id"]
        page = o.open(url, timeout=60).read().decode("utf-8", "replace")
        ev = {"year": start.year, "dates": x["CompetitionDate"], "start": start.date().isoformat(),
              "name": " ".join(x["CompetitionName"].split()), "code": x["CompetitionCode"],
              "site": " ".join((x["SiteName"] or "").split()), "country": x["CountryAbbr"],
              "country_name": COUNTRIES.get(x["CountryAbbr"], x["CountryAbbr"]), "ems_url": url}
        for key, label in PODIUM:
            ev[key] = podium(page, label)
            for r in ev[key]:
                r["name"] = display_name(o, r, names)
        events.append(ev)
    if not events:
        raise RuntimeError("no finished 5 STAR European championships found")
    return sorted(events, key=lambda e: e["start"])


def esc(s):
    return html.escape(str(s), quote=True)


SHOW_LAST = 5  # championships shown on the home page (newest last), plus the "guess" card for the next year


def save_flags(vdir, codes):
    """Flags are copied from EMS into assets/flags/ so the page does not depend on EMS."""
    d = os.path.join(vdir, "assets", "flags")
    os.makedirs(d, exist_ok=True)
    o = opener()
    for c in codes:
        p = os.path.join(d, c + ".png")
        if not os.path.exists(p):
            png = o.open("%s/Content/Images/Flags/%s.png" % (BASE, c), timeout=60).read()
            if not png.startswith(b"\x89PNG"):
                raise RuntimeError("flag %s is not a PNG" % c)
            open(p, "wb").write(png)


def block_html(data):
    events = data["events"][-SHOW_LAST:]
    lis = []
    for e in events:
        lis.append(
            '<li><a class="champ" href="%s" target="_blank" rel="noopener" aria-label="%d %s, %s: results on IWWF EMS">'
            '<span class="yr">%d</span><span class="ev">%s</span>'
            '<span class="ctry"><img src="assets/flags/%s.png" alt="" width="30" height="20">%s</span>'
            '<span class="go">Results →</span></a></li>'
            % (esc(e["ems_url"]), e["year"], esc(e["name"]), esc(e["country_name"]),
               e["year"], esc(e["name"]), esc(e["country"]), esc(e["country_name"])))
    nxt = events[-1]["year"] + 1
    lis.append(
        '<li class="is-next"><a class="champ champ-q" href="#social">'
        '<span class="yr">%d</span><span class="q" aria-hidden="true">?</span>'
        '<span class="ev">Guess where the next European Championships will be!</span>'
        '<span class="go">Follow Wakeboard Europe for the announcement →</span></a></li>' % nxt)
    return ("<!-- EMS-HISTORY:START -->\n<ol class=\"timeline champs\">\n%s\n</ol>\n"
            "<p class=\"source-note\">European Championships, IWWF 5 STAR, Confederation Europe · results from "
            "<a href=\"%s/Calendar\" target=\"_blank\" rel=\"noopener\">IWWF EMS Calendar &amp; Results</a></p>\n"
            "<!-- EMS-HISTORY:END -->" % ("\n".join(lis), BASE))


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    vdir = sys.argv[1]
    data = {"source": BASE + "/Calendar", "filters": {"discipline": "Wakeboard Boat", "confederation": "Europe",
            "homologation": "5 STAR", "type": "Confederation Championships", "start_date": START_DATE},
            "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"), "events": collect()}
    os.makedirs(os.path.join(vdir, "data"), exist_ok=True)
    with open(os.path.join(vdir, "data", "history.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    save_flags(vdir, sorted({e["country"] for e in data["events"][-SHOW_LAST:]}))
    block = block_html(data)
    for name in ("index.html", "published.html"):
        p = os.path.join(vdir, name)
        if not os.path.exists(p):
            continue
        s = open(p, encoding="utf-8").read()
        new, n = re.subn(r"<!-- EMS-HISTORY:START -->.*?<!-- EMS-HISTORY:END -->", lambda m: block, s, flags=re.S)
        if n != 1:
            raise RuntimeError("%s: EMS-HISTORY markers not found" % p)
        open(p, "w", encoding="utf-8").write(new)
    print("%s history updated: %s" % (data["updated"], ", ".join("%d %s" % (e["year"], e["country"]) for e in data["events"])))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("history update FAILED, previous data kept:", e, file=sys.stderr)
        sys.exit(1)
