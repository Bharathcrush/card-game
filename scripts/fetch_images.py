"""Fetch real cricketer portraits from Wikipedia pageimages API (batched) into public/images/."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_FILE = ROOT / "data" / "players.json"
OUT_DIR = ROOT / "public" / "images"
USER_AGENT = "CricketTrumpCardGame/1.0 (https://localhost; educational local friends card game)"


def fetch_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def download_file(url: str, dest: Path) -> int:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=25) as resp:
        data = resp.read()
    dest.write_bytes(data)
    return len(data)


def batch_lookup_thumbnails(titles: list[str]) -> dict[str, str]:
    """Query up to 50 Wikipedia titles in a single request. Returns normalized title -> thumb URL."""
    result: dict[str, str] = {}
    for start in range(0, len(titles), 40):
        chunk = titles[start : start + 40]
        params = urllib.parse.urlencode(
            {
                "action": "query",
                "titles": "|".join(chunk),
                "prop": "pageimages",
                "format": "json",
                "pithumbsize": "480",
                "pilimit": "max",
                "redirects": "1",
            }
        )
        url = f"https://en.wikipedia.org/w/api.php?{params}"
        data = fetch_json(url)
        query = data.get("query", {})

        # Map input title -> final redirected title
        norm_map = {n["from"]: n["to"] for n in query.get("normalized", [])}
        redir_map = {r["from"]: r["to"] for r in query.get("redirects", [])}

        pages_by_title: dict[str, str] = {}
        for page in query.get("pages", {}).values():
            thumb = page.get("thumbnail", {}).get("source")
            if thumb:
                pages_by_title[page["title"]] = thumb

        for raw_title in chunk:
            t = raw_title
            t = norm_map.get(t, t.replace("_", " "))
            t = redir_map.get(t, t)
            if t in pages_by_title:
                result[raw_title] = pages_by_title[t]
        time.sleep(1.0)
    return result


def main() -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    raw = json.loads(DATA_FILE.read_text(encoding="utf-8"))

    unique: dict[str, dict] = {}
    for fmt_data in raw["formats"].values():
        for p in fmt_data["players"]:
            unique[p["id"]] = p

    need_lookup: list[tuple[str, str]] = []
    skipped = 0
    for pid, player in sorted(unique.items()):
        existing = list(OUT_DIR.glob(f"{pid}.*"))
        if existing and existing[0].stat().st_size > 1500:
            skipped += 1
        else:
            wiki_title = player.get("wiki", player["name"].replace(" ", "_"))
            need_lookup.append((pid, wiki_title))

    print(f"Unique players: {len(unique)} | Already cached: {skipped} | To fetch: {len(need_lookup)}")

    ok = 0
    missing: list[str] = []

    if need_lookup:
        thumb_cache_file = ROOT / "data" / "thumb_cache.json"
        cached_urls: dict[str, str] = {}
        if thumb_cache_file.exists():
            try:
                cached_urls = json.loads(thumb_cache_file.read_text(encoding="utf-8"))
            except Exception:
                cached_urls = {}

        missing_titles = [t for pid, t in need_lookup if pid not in cached_urls]
        thumbs: dict[str, str] = {}
        if missing_titles:
            for attempt in range(3):
                try:
                    thumbs = batch_lookup_thumbnails(missing_titles)
                    break
                except urllib.error.HTTPError as exc:
                    wait_s = 12 * (attempt + 1)
                    print(f"Lookup HTTP {exc.code}, waiting {wait_s}s before retry...")
                    time.sleep(wait_s)
                except Exception as exc:
                    print(f"Lookup error: {exc}")
                    break

        print(f"Using {sum(1 for pid, _ in need_lookup if pid in cached_urls)} cached URLs + {len(thumbs)} fresh lookups.")

        for idx, (pid, wiki_title) in enumerate(need_lookup, start=1):
            thumb = cached_urls.get(pid) or thumbs.get(wiki_title)
            if not thumb:
                missing.append(unique[pid]["name"])
                print(f"[{idx:02d}/{len(need_lookup)}] MISS {pid}")
                continue

            parsed_path = urllib.parse.urlparse(thumb).path.lower()
            ext = ".png" if parsed_path.endswith(".png") else (".webp" if parsed_path.endswith(".webp") else ".jpg")
            dest = OUT_DIR / f"{pid}{ext}"

            downloaded = False
            for attempt in range(2):
                try:
                    nbytes = download_file(thumb, dest)
                    ok += 1
                    downloaded = True
                    print(f"[{idx:02d}/{len(need_lookup)}] OK   {pid}{ext} ({nbytes // 1024} KB)")
                    break
                except urllib.error.HTTPError as exc:
                    if exc.code == 429 and attempt == 0:
                        time.sleep(8)
                        continue
                    print(f"[{idx:02d}/{len(need_lookup)}] FAIL {pid}: HTTP {exc.code}")
                    break
                except Exception as exc:
                    print(f"[{idx:02d}/{len(need_lookup)}] FAIL {pid}: {exc}")
                    break

            if not downloaded:
                missing.append(unique[pid]["name"])
            time.sleep(0.35)

    # Write manifest
    manifest = {}
    for pid in sorted(unique.keys()):
        matches = list(OUT_DIR.glob(f"{pid}.*"))
        if matches and matches[0].stat().st_size > 1500:
            manifest[pid] = f"/images/{matches[0].name}"

    manifest_path = OUT_DIR / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"\nDone! Downloaded: {ok}, Skipped: {skipped}, Missing: {len(missing)}, Mapped: {len(manifest)}/{len(unique)}")
    if missing:
        print("Missing:", ", ".join(missing))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
