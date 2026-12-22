"""Build 100+ player ICC decks per format (ODI, T20I, Test).

1. Fetches live top-50 Batting, Bowling, and All-Rounder rankings per format
   from iccrankings.in (9 pages total).
2. Deduplicates within each format (typically ~105-130 unique players/format).
3. Batches Wikipedia API calls to parse real career Test / ODI / T20I stats
   (runs, batting average, wickets, deliveries, bowling average -> exact economy)
   and collects thumbnail URLs into data/thumb_cache.json for portrait fetching.
4. Writes updated data/players.json.
"""

from __future__ import annotations

import html as htmllib
import json
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT / "data" / "players.json"
THUMB_CACHE = ROOT / "data" / "thumb_cache.json"
IMG_MANIFEST = ROOT / "public" / "images" / "manifest.json"

WEB_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
WIKI_UA = "CricketTrumpCardGame/1.0 (https://localhost; educational local friends card game)"

RANK_PAGES = [
    ("ODI", "BAT", "Batter", "https://iccrankings.in/batting/mens/odi/"),
    ("ODI", "BOWL", "Bowler", "https://iccrankings.in/bowling/mens/odi/"),
    ("ODI", "AR", "All-Rounder", "https://iccrankings.in/allrounder/mens/odi/"),
    ("T20I", "BAT", "Batter", "https://iccrankings.in/batting/mens/t20i/"),
    ("T20I", "BOWL", "Bowler", "https://iccrankings.in/bowling/mens/t20i/"),
    ("T20I", "AR", "All-Rounder", "https://iccrankings.in/allrounder/mens/t20i/"),
    ("TEST", "BAT", "Batter", "https://iccrankings.in/batting/mens/test/"),
    ("TEST", "BOWL", "Bowler", "https://iccrankings.in/bowling/mens/test/"),
    ("TEST", "AR", "All-Rounder", "https://iccrankings.in/allrounder/mens/test/"),
]

COUNTRY_MAP = {
    "India": ("IND", "🇮🇳"),
    "Australia": ("AUS", "🇦🇺"),
    "England": ("ENG", "🏴󠁧󠁢󠁥󠁮󠁧󠁿"),
    "South Africa": ("SA", "🇿🇦"),
    "Pakistan": ("PAK", "🇵🇰"),
    "New Zealand": ("NZ", "🇳🇿"),
    "Afghanistan": ("AFG", "🇦🇫"),
    "West Indies": ("WI", "🌴"),
    "Sri Lanka": ("SL", "🇱🇰"),
    "Bangladesh": ("BAN", "🇧🇩"),
    "Zimbabwe": ("ZIM", "🇿🇼"),
    "Namibia": ("NAM", "🇳🇦"),
    "Scotland": ("SCO", "🏴󠁧󠁢󠁳󠁣󠁴󠁿"),
    "Nepal": ("NEP", "🇳🇵"),
    "Ireland": ("IRE", "🇮🇪"),
    "Netherlands": ("NED", "🇳🇱"),
    "USA": ("USA", "🇺🇸"),
    "United States": ("USA", "🇺🇸"),
    "Oman": ("OMA", "🇴🇲"),
    "UAE": ("UAE", "🇦🇪"),
    "United Arab Emirates": ("UAE", "🇦🇪"),
    "Canada": ("CAN", "🇨🇦"),
    "Italy": ("ITA", "🇮🇹"),
    "Papua New Guinea": ("PNG", "🇵🇬"),
    "Jersey": ("JER", "🇯🇪"),
    "Hong Kong": ("HK", "🇭🇰"),
}

# Known Wikipedia title overrides for tricky / disambiguated names
WIKI_OVERRIDES = {
    "daryl-mitchell": "Daryl_Mitchell_(cricketer)",
    "steve-smith": "Steve_Smith_(cricketer)",
    "abrar-ahmed": "Abrar_Ahmed_(cricketer)",
    "abhishek-sharma": "Abhishek_Sharma_(cricketer)",
    "mark-adair": "Mark_Adair_(cricketer)",
    "a-m-ghazanfar": "Allah_Mohammad_Ghazanfar",
    "am-ghazanfar": "Allah_Mohammad_Ghazanfar",
    "allah-ghazanfar": "Allah_Mohammad_Ghazanfar",
    "s-s-iyer": "Shreyas_Iyer",
    "kl-rahul": "KL_Rahul",
    "jj-smit": "JJ_Smit_(cricketer)",
    "will-young": "Will_Young_(cricketer)",
    "scott-edwards": "Scott_Edwards_(cricketer)",
    "matt-henry": "Matt_Henry",
    "nathan-smith": "Nathan_Smith_(cricketer)",
    "jacob-duffy": "Jacob_Duffy",
    "henry-nicholls": "Henry_Nicholls_(cricketer)",
    "tom-blundell": "Tom_Blundell_(cricketer)",
    "brad-evans": "Brad_Evans_(cricketer)",
    "jamie-smith": "Jamie_Smith_(cricketer)",
    "alex-carey": "Alex_Carey_(cricketer)",
    "saqib-mahmood": "Saqib_Mahmood_(cricketer)",
    "ben-sears": "Ben_Sears_(cricketer)",
    "paul-stirling": "Paul_Stirling",
    "harry-tector": "Harry_Tector",
    "curtis-campher": "Curtis_Campher",
    "milind-kumar": "Milind_Kumar",
    "rahmanullah-gurbaz": "Rahmanullah_Gurbaz",
    "mohammad-abbas": "Mohammad_Abbas_(cricketer)",
    "salman-agha": "Salman_Ali_Agha",
    "salman-ali-agha": "Salman_Ali_Agha",
    "salman-mirza": "Salman_Mirza_(cricketer)",
    "sajid-khan": "Sajid_Khan_(cricketer)",
    "hasan-mahmud": "Hasan_Mahmud_(cricketer)",
    "tanvir-islam": "Tanvir_Islam",
    "rishad-hossain": "Rishad_Hossain",
    "litton-das": "Litton_Das",
    "tanzid-hasan": "Tanzid_Hasan",
    "tohwid-hridoy": "Towhid_Hridoy",
    "towhid-hridoy": "Towhid_Hridoy",
    "michael-bracewell": "Michael_Bracewell_(cricketer)",
    "mark-chapman": "Mark_Chapman_(cricketer)",
    "tim-david": "Tim_David",
    "finn-allen": "Finn_Allen",
    "glenn-phillips": "Glenn_Phillips_(cricketer)",
    "nathan-ellis": "Nathan_Ellis",
    "josh-inglis": "Josh_Inglis",
    "ryan-rickelton": "Ryan_Rickelton",
    "matthew-breetzke": "Matthew_Breetzke",
    "corbin-bosch": "Corbin_Bosch",
    "lluan-dre-pretorius": "Lhuan-dre_Pretorius",
    "lhuan-dre-pretorius": "Lhuan-dre_Pretorius",
    "connor-esterhuizen": "Connor_Esterhuizen",
    "ben-manenti": "Ben_Manenti",
    "benjamin-manenti": "Ben_Manenti",
    "george-munsey": "George_Munsey",
    "ryan-burl": "Ryan_Burl",
    "richard-ngarava": "Richard_Ngarava",
    "blessing-muzarabani": "Blessing_Muzarabani",
    "brian-bennett": "Brian_Bennett_(cricketer)",
    "shaheen-afridi": "Shaheen_Afridi",
    "shaheen-shah-afridi": "Shaheen_Afridi",
    "suryakumar-yadav": "Suryakumar_Yadav",
    "tilak-varma": "Tilak_Varma",
    "varun-chakravarthy": "Varun_Chakravarthy",
    "varun-chakaravarthy": "Varun_Chakravarthy",
    "ravi-bishnoi": "Ravi_Bishnoi",
    "josh-tongue": "Josh_Tongue",
    "brydon-carse": "Brydon_Carse",
    "sonal-dinusha": "Sonal_Dinusha",
    "pavan-rathnayake": "Pavan_Rathnayake",
    "janith-liyanage": "Janith_Liyanage",
    "dunith-wellalage": "Dunith_Wellalage",
    "asitha-fernando": "Asitha_Fernando",
    "dilshan-madushanka": "Dilshan_Madushanka",
    "maheesh-theekshana": "Maheesh_Theekshana",
    "wanindu-hasaranga": "Wanindu_Hasaranga",
    "prabath-jayasuriya": "Prabath_Jayasuriya",
    "kamindu-mendis": "Kamindu_Mendis",
    "charith-asalanka": "Charith_Asalanka",
    "pathum-nissanka": "Pathum_Nissanka",
    "dhananjaya-de-silva": "Dhananjaya_de_Silva",
    "saiteja-mukkamalla": "Saiteja_Mukkamalla",
    "shakeel-ahmed": "Shakeel_Ahmed_(Omani_cricketer)",
    "aryan-dutt": "Aryan_Dutt",
    "bas-de-leede": "Bas_de_Leede",
    "lalit-rajbanshi": "Lalit_Rajbanshi",
    "kushal-bhurtel": "Kushal_Bhurtel",
    "sandeep-lamichhane": "Sandeep_Lamichhane",
    "gareth-delany": "Gareth_Delany",
    "matthew-humphreys": "Matthew_Humphreys",
    "will-orourke": "William_O'Rourke_(cricketer)",
    "will-o-rourke": "William_O'Rourke_(cricketer)",
    "noman-ali": "Nauman_Ali",
    "nauman-ali": "Nauman_Ali",
    "jomel-warrican": "Jomel_Warrican",
    "shamar-joseph": "Shamar_Joseph",
    "alzarri-joseph": "Alzarri_Joseph",
    "kemar-roach": "Kemar_Roach",
    "senuran-muthusamy": "Senuran_Muthusamy",
    "anrich-nortje": "Anrich_Nortje",
    "lungi-ngidi": "Lungi_Ngidi",
    "nahid-rana": "Nahid_Rana",
    "shoriful-islam": "Shoriful_Islam",
    "taijul-islam": "Taijul_Islam",
    "taskin-ahmed": "Taskin_Ahmed",
    "mustafizur-rahman": "Mustafizur_Rahman",
    "mujeeb-ur-rahman": "Mujeeb_Ur_Rahman",
    "mohammad-nawaz": "Mohammad_Nawaz_(cricketer)",
    "shadab-khan": "Shadab_Khan",
    "haris-rauf": "Haris_Rauf",
    "fakhar-zaman": "Fakhar_Zaman_(cricketer)",
    "mohammad-rizwan": "Mohammad_Rizwan",
    "shan-masood": "Shan_Masood",
    "saud-shakeel": "Saud_Shakeel",
    "keacy-carty": "Keacy_Carty",
    "sherfane-rutherford": "Sherfane_Rutherford",
    "romario-shepherd": "Romario_Shepherd",
    "jason-holder": "Jason_Holder",
    "dasun-shanaka": "Dasun_Shanaka",
    "sediqullah-atal": "Sediqullah_Atal",
    "hashmatullah-shahidi": "Hashmatullah_Shahidi",
    "rahmat-shah": "Rahmat_Shah",
    "tom-banton": "Tom_Banton",
    "jacob-bethell": "Jacob_Bethell",
    "devdutt-padikkal": "Devdutt_Padikkal",
    "yashasvi-jaiswal": "Yashasvi_Jaiswal",
    "kuldeep-yadav": "Kuldeep_Yadav",
    "mohammed-siraj": "Mohammed_Siraj",
    "arshdeep-singh": "Arshdeep_Singh",
    "sanju-samson": "Sanju_Samson",
    "hardik-pandya": "Hardik_Pandya",
    "shreyas-iyer": "Shreyas_Iyer",
    "cameron-green": "Cameron_Green_(cricketer)",
    "nathan-lyon": "Nathan_Lyon",
    "marcus-stoinis": "Marcus_Stoinis",
    "lockie-ferguson": "Lockie_Ferguson",
    "tim-seifert": "Tim_Seifert",
    "devon-conway": "Devon_Conway",
    "ajaz-patel": "Ajaz_Patel",
    "kyle-jamieson": "Kyle_Jamieson",
    "quinton-de-kock": "Quinton_de_Kock",
    "aiden-markram": "Aiden_Markram",
    "david-miller": "David_Miller_(South_African_cricketer)",
    "najmul-hossain-shanto": "Najmul_Hossain_Shanto",
    "mushfiqur-rahim": "Mushfiqur_Rahim",
    "dinesh-chandimal": "Dinesh_Chandimal",
    "saurabh-netravalkar": "Saurabh_Netravalkar",
    "mahedi-hasan": "Mahedi_Hasan",
}


def slugify(name: str) -> str:
    s = htmllib.unescape(name).lower().strip()
    s = s.replace("shaheen shah afridi", "shaheen afridi")
    s = re.sub(r"[^a-z0-9]+", "-", s).strip("-")
    return s


def country_info(country_name: str) -> tuple[str, str]:
    c = htmllib.unescape(country_name).strip()
    if c in COUNTRY_MAP:
        return COUNTRY_MAP[c]
    code = re.sub(r"[^A-Z]", "", c.upper())[:3] or "INT"
    return code, "🏏"


def fetch_url(url: str, ua: str = WEB_UA, timeout: int = 20) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": ua})
    return urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8", errors="ignore")


def parse_ranking_page(url: str) -> list[dict[str, Any]]:
    body = fetch_url(url, WEB_UA)
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", body, re.S | re.I)
    parsed: list[dict[str, Any]] = []
    for r in rows:
        cells = re.findall(r"<td[^>]*>(.*?)</td>", r, re.S | re.I)
        if len(cells) < 4:
            continue
        pos_txt = htmllib.unescape(re.sub(r"<[^>]+>", " ", cells[0]))
        m_pos = re.search(r"(\d+)", pos_txt)
        if not m_pos:
            continue
        rank = int(m_pos.group(1))

        # Player cell contains name & country in nested tags; extract clean lines
        player_cell_raw = cells[2]
        # Prefer explicit anchor/link or div spans
        player_parts = [
            htmllib.unescape(re.sub(r"\s+", " ", p)).strip()
            for p in re.split(r"<[^>]+>", player_cell_raw)
        ]
        player_parts = [p for p in player_parts if p]
        # Filter out 1-2 uppercase initials badge (e.g. "SG", "VK")
        filtered = [p for p in player_parts if not (len(p) <= 2 and p.isupper())]
        if len(filtered) >= 2:
            name, country = filtered[0], filtered[1]
        elif filtered:
            name, country = filtered[0], "International"
        else:
            continue

        # Normalize country whitespace
        country = country.replace("United States", "USA")
        rating_txt = htmllib.unescape(re.sub(r"<[^>]+>", " ", cells[3]))
        m_rat = re.search(r"(\d+)", rating_txt)
        rating = int(m_rat.group(1)) if m_rat else 0

        parsed.append({"rank": rank, "name": name, "country": country, "rating": rating})
    return parsed


def parse_number(raw: str | None) -> float | None:
    if raw is None:
        return None
    s = re.sub(r"<!--.*?-->", "", raw, flags=re.S)
    s = re.sub(r"<ref[^>]*>.*?</ref>", "", s, flags=re.S | re.I)
    s = re.sub(r"<ref[^/>]*/>", "", s, flags=re.I)
    s = re.sub(r"\{\{[^}]+\}\}", "", s)
    s = re.sub(r"\[\[[^\]|]*\|?([^\]]*)\]\]", r"\1", s)
    s = s.replace(",", "").replace("*", "").strip()
    m = re.search(r"(\d+(?:\.\d+)?)", s)
    return float(m.group(1)) if m else None


def parse_infobox_stats(wikitext: str) -> dict[str, dict[str, Any]]:
    """Extract ODI, T20I, and Test stats from Wikipedia Infobox cricketer."""
    idx = wikitext.find("{{Infobox cricketer")
    if idx < 0:
        idx = wikitext.find("{{infobox cricketer")
    if idx < 0:
        return {}
    block = wikitext[idx : idx + 12000]
    kv: dict[str, str] = {}
    for line in block.splitlines():
        m = re.match(r"^\|\s*([a-zA-Z0-9_]+)\s*=\s*(.*)$", line)
        if m:
            kv[m.group(1).lower()] = m.group(2).strip()
        elif line.strip() == "}}" and len(kv) > 5:
            break

    out: dict[str, dict[str, Any]] = {}
    for col in range(1, 7):
        col_name = kv.get(f"column{col}", "").lower()
        fmt = None
        if "twenty20 international" in col_name or col_name.strip() == "t20i":
            fmt = "T20I"
        elif "one day international" in col_name or col_name.strip() == "odi":
            fmt = "ODI"
        elif "test" in col_name and "first" not in col_name:
            fmt = "TEST"
        if not fmt:
            continue

        matches = parse_number(kv.get(f"matches{col}"))
        runs = parse_number(kv.get(f"runs{col}"))
        bat_avg = parse_number(kv.get(f"bat_avg{col}"))
        wickets = parse_number(kv.get(f"wickets{col}"))
        deliveries = parse_number(kv.get(f"deliveries{col}"))
        bowl_avg = parse_number(kv.get(f"bowl_avg{col}"))

        economy = None
        if deliveries and deliveries >= 6 and bowl_avg is not None and wickets and wickets > 0:
            econ_calc = (6.0 * bowl_avg * wickets) / deliveries
            if 0.5 <= econ_calc <= 20.0:
                economy = round(econ_calc, 2)

        out[fmt] = {
            "matches": int(matches) if matches is not None else 0,
            "runs": int(round(runs)) if runs is not None else 0,
            "average": round(bat_avg, 2) if bat_avg is not None else 0.0,
            "wickets": int(round(wickets)) if wickets is not None else 0,
            "economy": economy,
        }
    return out


def fetch_wiki_batch(titles: list[str]) -> tuple[dict[str, dict[str, dict[str, Any]]], dict[str, str]]:
    """Return (title -> {FMT: stats}, title -> thumb_url)."""
    stats_out: dict[str, dict[str, dict[str, Any]]] = {}
    thumbs_out: dict[str, str] = {}

    unique_titles = list(dict.fromkeys(titles))
    for i in range(0, len(unique_titles), 30):
        chunk = unique_titles[i : i + 30]
        params = urllib.parse.urlencode(
            {
                "action": "query",
                "titles": "|".join(chunk),
                "prop": "revisions|pageimages",
                "rvprop": "content",
                "rvslots": "main",
                "rvsection": "0",
                "pithumbsize": "480",
                "pilimit": "max",
                "redirects": "1",
                "format": "json",
            }
        )
        url = f"https://en.wikipedia.org/w/api.php?{params}"
        data = None
        for attempt in range(3):
            try:
                data = json.loads(fetch_url(url, WIKI_UA, timeout=25))
                break
            except urllib.error.HTTPError as exc:
                wait = 8 * (attempt + 1)
                print(f"  Wiki HTTP {exc.code}, sleeping {wait}s...")
                time.sleep(wait)
            except Exception as exc:
                print(f"  Wiki err: {exc}")
                break
        if not data:
            continue

        query = data.get("query", {})
        norm_map = {n["from"]: n["to"] for n in query.get("normalized", [])}
        redir_map = {r["from"]: r["to"] for r in query.get("redirects", [])}

        page_stats: dict[str, dict[str, dict[str, Any]]] = {}
        page_thumbs: dict[str, str] = {}
        for pg in query.get("pages", {}).values():
            title = pg.get("title", "")
            revs = pg.get("revisions") or []
            if revs:
                txt = revs[0].get("slots", {}).get("main", {}).get("*", "")
                parsed = parse_infobox_stats(txt)
                if parsed:
                    page_stats[title] = parsed
            thumb = pg.get("thumbnail", {}).get("source")
            if thumb:
                page_thumbs[title] = thumb

        for raw_t in chunk:
            t = norm_map.get(raw_t, raw_t.replace("_", " "))
            t = redir_map.get(t, t)
            if t in page_stats:
                stats_out[raw_t] = page_stats[t]
            if t in page_thumbs:
                thumbs_out[raw_t] = page_thumbs[t]

        print(f"  Batch {i // 30 + 1}/{(len(unique_titles) + 29) // 30}: stats={len(stats_out)} thumbs={len(thumbs_out)}")
        time.sleep(1.1)

    return stats_out, thumbs_out


def main() -> int:
    existing_raw = json.loads(DATA_FILE.read_text(encoding="utf-8")) if DATA_FILE.exists() else {"formats": {}}
    existing_by_fmt: dict[str, dict[str, dict[str, Any]]] = {}
    existing_wiki: dict[str, str] = {}
    for fmt, fdata in existing_raw.get("formats", {}).items():
        existing_by_fmt[fmt] = {}
        for p in fdata.get("players", []):
            existing_by_fmt[fmt][p["id"]] = p
            if p.get("wiki"):
                existing_wiki[p["id"]] = p["wiki"]

    # 1. Scrape all 9 live ranking pages
    by_format: dict[str, dict[str, dict[str, Any]]] = {"ODI": {}, "T20I": {}, "TEST": {}}
    print("Scraping 9 ICC ranking pages from iccrankings.in...")
    for fmt, role, role_label, url in RANK_PAGES:
        rows = parse_ranking_page(url)
        print(f"  {fmt:4s} {role:4s}: {len(rows)} rows")
        for r in rows:
            pid = slugify(r["name"])
            if not pid:
                continue
            code, flag = country_info(r["country"])
            entry = by_format[fmt].get(pid)
            if entry is None:
                by_format[fmt][pid] = {
                    "id": pid,
                    "name": r["name"],
                    "country": r["country"],
                    "code": code,
                    "flag": flag,
                    "role": role,
                    "roleLabel": role_label,
                    "iccRank": r["rank"],
                    "iccRating": r["rating"],
                    "wiki": WIKI_OVERRIDES.get(pid) or existing_wiki.get(pid) or r["name"].replace(" ", "_"),
                }
            else:
                # Keep the player's best (lowest) ICC rank; prefer AR label if high AR & close
                if r["rank"] < entry["iccRank"] or (
                    role == "AR" and r["rank"] <= entry["iccRank"] + 3 and entry["role"] != "AR"
                ):
                    if r["rank"] < entry["iccRank"]:
                        entry["iccRank"] = r["rank"]
                        entry["iccRating"] = r["rating"]
                        entry["role"] = role
                        entry["roleLabel"] = role_label
                    elif role == "AR" and r["rank"] <= 15:
                        entry["role"] = "AR"
                        entry["roleLabel"] = "All-Rounder"
        time.sleep(0.3)

    for fmt in ("ODI", "T20I", "TEST"):
        print(f"Unique players in {fmt}: {len(by_format[fmt])}")

    # 2. Collect unique wiki titles across all formats
    all_players: dict[str, dict[str, Any]] = {}
    for fmt in ("ODI", "T20I", "TEST"):
        for pid, p in by_format[fmt].items():
            all_players[pid] = p

    titles = [p["wiki"] for p in all_players.values()]
    print(f"\nTotal unique players across all 3 formats: {len(all_players)}")
    print("Fetching Wikipedia infobox stats & thumbnails in batches...")
    wiki_stats, wiki_thumbs = fetch_wiki_batch(titles)

    # 3. Retry missing ones with "<Name>_(cricketer)"
    retry_map: dict[str, str] = {}
    for pid, p in all_players.items():
        if p["wiki"] not in wiki_stats and not p["wiki"].endswith("_(cricketer)"):
            retry_map[pid] = p["wiki"] + "_(cricketer)"
    if retry_map:
        print(f"\nRetrying {len(retry_map)} ambiguous titles with _(cricketer)...")
        r_stats, r_thumbs = fetch_wiki_batch(list(retry_map.values()))
        for pid, alt_title in retry_map.items():
            if alt_title in r_stats:
                all_players[pid]["wiki"] = alt_title
                wiki_stats[alt_title] = r_stats[alt_title]
                if alt_title in r_thumbs:
                    wiki_thumbs[alt_title] = r_thumbs[alt_title]
                # Propagate wiki title
                for fmt in ("ODI", "T20I", "TEST"):
                    if pid in by_format[fmt]:
                        by_format[fmt][pid]["wiki"] = alt_title

    # 4. Assemble final players.json
    manifest = {}
    if IMG_MANIFEST.exists():
        try:
            manifest = json.loads(IMG_MANIFEST.read_text(encoding="utf-8"))
        except Exception:
            manifest = {}

    thumb_urls: dict[str, str] = {}
    final_formats: dict[str, Any] = {}
    meta_labels = {
        "ODI": ("ODI", "One Day Internationals"),
        "T20I": ("T20I", "Twenty20 Internationals"),
        "TEST": ("Test", "Test Cricket"),
    }

    for fmt in ("ODI", "T20I", "TEST"):
        players_list = []
        skipped_no_stats = 0
        for pid, p in by_format[fmt].items():
            wtitle = p["wiki"]
            if wtitle in wiki_thumbs:
                thumb_urls[pid] = wiki_thumbs[wtitle]

            st = wiki_stats.get(wtitle, {}).get(fmt)
            old = existing_by_fmt.get(fmt, {}).get(pid)
            if st and (st["runs"] > 0 or st["wickets"] > 0 or st["matches"] > 0):
                runs = st["runs"]
                average = st["average"]
                wickets = st["wickets"]
                economy = st["economy"]
            elif old:
                runs = old["runs"]
                average = old["average"]
                wickets = old["wickets"]
                economy = old["economy"]
            else:
                skipped_no_stats += 1
                continue

            card = {
                "id": pid,
                "name": p["name"],
                "country": p["country"],
                "code": p["code"],
                "flag": p["flag"],
                "role": p["role"],
                "roleLabel": p["roleLabel"],
                "iccRank": p["iccRank"],
                "iccRating": p["iccRating"],
                "runs": runs,
                "average": average,
                "wickets": wickets,
                "economy": economy,
                "wiki": wtitle,
            }
            if pid in manifest:
                card["image"] = manifest[pid]
            players_list.append(card)

        # Ensure any verified existing player not scraped is retained too
        present = {c["id"] for c in players_list}
        for pid, old in existing_by_fmt.get(fmt, {}).items():
            if pid not in present:
                players_list.append(old)

        # Sort cleanly by role order then iccRank
        role_order = {"BAT": 0, "BOWL": 1, "AR": 2}
        players_list.sort(key=lambda x: (x["iccRank"], role_order.get(x["role"], 3), -x["iccRating"]))

        label, full_name = meta_labels[fmt]
        final_formats[fmt] = {
            "label": label,
            "fullName": full_name,
            "updated": "Dec 2026",
            "players": players_list,
        }
        with_econ = sum(1 for c in players_list if c["economy"] is not None)
        print(f"FINAL {fmt:4s}: {len(players_list)} players (skipped w/o stats: {skipped_no_stats}, with economy: {with_econ})")

    output = {
        "meta": {
            "updated": "December 2026",
            "source": "ICC Men's Player Rankings (ODI, T20I & Test) + Wikipedia/ESPNcricinfo Career Format Stats",
            "note": "ICC Rank reflects each player's best rank in their listed discipline (BAT, BOWL, or AR). Economy is null for non-bowlers / negligible bowling.",
        },
        "formats": final_formats,
    }
    DATA_FILE.write_text(json.dumps(output, indent=2, ensure_ascii=False), encoding="utf-8")
    THUMB_CACHE.write_text(json.dumps(thumb_urls, indent=2), encoding="utf-8")
    print(f"\nSaved {DATA_FILE} and {len(thumb_urls)} thumb URLs to {THUMB_CACHE}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
