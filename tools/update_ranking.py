"""Daily update of the European boat wakeboard ranking from IWWF EMS.

Source: https://ems.iwwf.sport/RankingList/ComputeRankingList?disciplineId=8 (Wakeboard Boat)
Filters: Confederation = Europe, categories Open Men and Open Ladies, current season/month as selected by EMS.

Usage:  python3 tools/update_ranking.py versions/v4
Writes: <version>/data/ranking.json and replaces the block between
        <!-- EMS-RANKING:START --> and <!-- EMS-RANKING:END --> in index.html and published.html.

Safety: EMS keeps filters in the session (POST form -> redirect -> GET). If the filter silently fails,
EMS returns the world list. Therefore every athlete's federation is checked against EUROPE below;
on any problem the script exits with an error and leaves the previous data untouched.
Only the Python standard library is used (works with macOS /usr/bin/python3).
"""
import html, http.cookiejar, json, os, re, sys, urllib.parse, urllib.request
from datetime import datetime, timezone

BASE = "https://ems.iwwf.sport"
PAGE = BASE + "/RankingList/ComputeRankingList?disciplineId=8"
CATEGORIES = [("open-men", "Open Men", "37"), ("open-ladies", "Open Ladies", "112")]
CONFEDERATION_EUROPE = "1"
TOP_N = 10
UA = "Mozilla/5.0 (IWWF Europe Wakeboard Council ranking sync)"

# IWWF Europe federations (IOC codes) + IWF = athletes under IWWF neutral flag, listed by EMS in Europe.
EUROPE = set("""ALB AND ARM AUT AZE BEL BIH BLR BUL CRO CYP CZE DEN ESP EST FIN FRA GBR GEO GER GRE HUN IRL ISL ISR
ITA KOS LAT LIE LTU LUX MDA MKD MLT MNE MON NED NOR POL POR ROU RUS SLO SMR SRB SUI SVK SWE TUR UKR IWF""".split())


def opener():
    cj = http.cookiejar.CookieJar()
    o = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    o.addheaders = [("User-Agent", UA)]
    return o


def get(o, url, data=None):
    body = urllib.parse.urlencode(data).encode() if data else None
    with o.open(url, body, timeout=60) as r:
        return r.read().decode("utf-8", "replace")


def selected(page, select_id):
    m = re.search(r'<select[^>]*id="%s"[^>]*>(.*?)</select>' % select_id, page, re.S)
    if not m:
        raise RuntimeError("EMS page changed: select %s not found" % select_id)
    opt = re.search(r'<option selected="selected" value="([^"]*)">([^<]*)', m.group(1))
    if not opt:
        raise RuntimeError("EMS page changed: no selected option in %s" % select_id)
    return opt.group(1), opt.group(2).strip()


def text(cell):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", cell)).split())


def fetch_category(label, cat_id):
    o = opener()
    page = get(o, PAGE)
    token = re.search(r'name="__RequestVerificationToken" type="hidden" value="([^"]+)"', page).group(1)
    season_id, season = selected(page, "seasonid")
    month_id, month = selected(page, "monthid")
    event_id, _ = selected(page, "Filters_FiltersData_EventId")
    form = {
        "__RequestVerificationToken": token,
        "Filters.FiltersData.DisciplineId": "8",
        "disciplineText": "Wakeboard Boat",
        "eventText": "Wakeboard",
        "Filters.FiltersData.EventId": event_id,
        "Filters.FiltersData.SeasonId": season_id,
        "Filters.FiltersData.Month": month_id,
        "Filters.FiltersData.RLAgeCategoryId": cat_id,
        "Filters.FiltersData.ConfederationId": CONFEDERATION_EUROPE,
        "Filters.FiltersData.FederationId": "",
    }
    result = get(o, BASE + "/RankingList/ComputeRankingList", form)  # 302 -> GET with session filters

    tables = re.findall(r"<table class=\"table[^\"]*\">(.*?)</table>", result, re.S)
    if len(tables) != 1:
        raise RuntimeError("%s: expected 1 filtered table, got %d (Europe filter not applied?)" % (label, len(tables)))
    before = text(result[:result.find("<table")])[-60:]
    if not before.endswith(label):
        raise RuntimeError("%s: table heading mismatch: ...%s" % (label, before))
    sel_conf, conf_name = selected(result, "Filters_FiltersData_ConfederationId")
    if sel_conf != CONFEDERATION_EUROPE:
        raise RuntimeError("%s: confederation filter is %r, not Europe" % (label, conf_name))

    rows = []
    for tr in re.findall(r"<tr>(.*?)</tr>", tables[0].split("<tbody>", 1)[1], re.S):
        cells = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        if len(cells) < 6:
            continue
        link = re.search(r'href="([^"]+)"', cells[2])
        fed = text(cells[3])
        if fed not in EUROPE:
            raise RuntimeError("%s: non-European federation %r (%s) - data rejected" % (label, fed, text(cells[2])))
        pts = float(text(cells[5]) or 0)
        rows.append({
            "eu_rank": int(text(cells[0])),
            "world_rank": int(text(cells[1])) if text(cells[1]) else None,
            "name": text(cells[2]),
            "fed": fed,
            "yob": int(text(cells[4])) if text(cells[4]) else None,
            "points": int(pts) if pts.is_integer() else pts,
            "ems_url": BASE + html.unescape(link.group(1)) if link else None,
        })
    if len(rows) < TOP_N:
        raise RuntimeError("%s: only %d athletes parsed" % (label, len(rows)))
    return {"label": label, "season": season, "month": month, "athletes": rows}


def esc(s):
    return html.escape(str(s), quote=True)


def row_html(a):
    name = '<a href="%s" rel="noopener" target="_blank">%s</a>' % (esc(a["ems_url"]), esc(a["name"])) if a["ems_url"] else esc(a["name"])
    return ('<tr><td class="pos">%d</td><td>%s</td><td class="nat">%s</td><td class="wr">%s</td><td class="pts">%s</td></tr>'
            % (a["eu_rank"], name, esc(a["fed"]), a["world_rank"] or "—", a["points"]))


def panel_html(cat):
    head = '<thead><tr><th>EU</th><th>Rider</th><th>Fed</th><th class="wr">World</th><th class="pts">Pts</th></tr></thead>'
    top = "\n".join(row_html(a) for a in cat["athletes"][:TOP_N])
    rest = "\n".join(row_html(a) for a in cat["athletes"][TOP_N:])
    more = ""
    if rest:
        more = ('\n<details class="rank-more"><summary>Show all %d riders</summary>\n<table class="rank">%s<tbody>\n%s\n</tbody></table>\n</details>'
                % (len(cat["athletes"]), head, rest))
    return ('<div class="panel">\n<h3>%s <small>European ranking · Top %d</small></h3>\n<table class="rank">%s<tbody>\n%s\n</tbody></table>%s\n</div>'
            % (esc(cat["label"]), TOP_N, head, top, more))


def block_html(data):
    cats = data["categories"]
    updated = datetime.fromisoformat(data["updated"]).strftime("%d %b %Y, %H:%M UTC")
    panels = "\n".join(panel_html(cats[k]) for k, _, _ in CATEGORIES)
    first = cats[CATEGORIES[0][0]]
    note = ('<p class="rank-updated">IWWF Wakeboard Boat ranking list, %s %s · Confederation Europe · '
            'updated daily from <a href="%s" rel="noopener" target="_blank">IWWF EMS</a> · last update %s</p>'
            % (esc(first["month"]), esc(first["season"]), esc(PAGE), esc(updated)))
    return "<!-- EMS-RANKING:START -->\n%s\n<div class=\"rank-grid rank-grid-2\">\n%s\n</div>\n<!-- EMS-RANKING:END -->" % (note, panels)


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    vdir = sys.argv[1]
    data = {"source": PAGE, "confederation": "Europe", "updated": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "categories": {}}
    for key, label, cat_id in CATEGORIES:
        data["categories"][key] = fetch_category(label, cat_id)

    os.makedirs(os.path.join(vdir, "data"), exist_ok=True)
    with open(os.path.join(vdir, "data", "ranking.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)

    block = block_html(data)
    for name in ("index.html", "published.html"):
        p = os.path.join(vdir, name)
        if not os.path.exists(p):
            continue
        s = open(p, encoding="utf-8").read()
        new, n = re.subn(r"<!-- EMS-RANKING:START -->.*?<!-- EMS-RANKING:END -->", lambda m: block, s, flags=re.S)
        if n != 1:
            raise RuntimeError("%s: EMS-RANKING markers not found" % p)
        open(p, "w", encoding="utf-8").write(new)
    c = data["categories"]
    print("%s ranking updated: %s" % (data["updated"], ", ".join("%s %d" % (v["label"], len(v["athletes"])) for v in c.values())))


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print("ranking update FAILED, previous data kept:", e, file=sys.stderr)
        sys.exit(1)
