import json
import re
import time
from pathlib import Path
from urllib.request import Request, urlopen

FULL_DB_FILE = Path("wyniki_lotto_pelna_baza.json")
RECENT_DB_FILE = Path("wyniki_lotto_30dni.json")
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
)

ARCHIVE_URLS = [
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/17188/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/17158/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/17058/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/16958/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/16957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/16857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/16757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/16657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/16557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/16457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/16357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/16257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/16157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/16057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/15957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/15857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/15757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/15657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/15557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/15457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/15357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/15257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/15157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/15057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/14957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/14857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/14757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/14657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/14557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/14457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/14357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/14257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/14157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/14057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/13957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/13857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/13757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/13657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/13557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/13457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/13357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/13257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/13157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/13057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/12957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/12857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/12757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/12657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/12557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/12457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/12357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/12257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/12157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/12057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/11957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/11857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/11757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/11657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/11557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/11457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/11357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/11257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/11157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/11057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/10957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/10857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/10757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/10657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/10557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/10457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/10357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/10257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/10157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/10057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/9957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/9857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/9757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/9657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/9557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/9457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/9357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/9257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/9157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/9057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/8957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/8857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/8757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/8657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/8557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/8457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/8357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/8257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/8157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/8057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/7957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/7857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/7757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/7657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/7557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/7457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/7357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/7257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/7157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/7057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/6957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/6857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/6757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/6657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/6557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/6457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/6357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/6257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/6157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/6057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/5957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/5857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/5757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/5657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/5557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/5457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/5357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/5257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/5157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/5057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/4957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/4857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/4757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/4657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/4557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/4457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/4357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/4257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/4157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/4057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/3957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/3857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/3757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/3657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/3557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/3457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/3357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/3257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/3157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/3057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/2957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/2857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/2757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/2657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/2557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/2457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/2357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/2257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/2157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/2057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/1957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/1857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/1757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/1657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/1557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/1457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/1357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/1257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/1157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/1057/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/957/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/857/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/757/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/657/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/557/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/457/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/357/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/257/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/157/",
    "https://www.multipasko.pl/wyniki-lotto/multi-lotek/sortowane/57/",
]


def fetch_html(url: str, retries: int = 3) -> str:
    for attempt in range(1, retries + 1):
        try:
            req = Request(
                url,
                headers={
                    "User-Agent": USER_AGENT,
                    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
                    "Accept-Language": "pl-PL,pl;q=0.9,en;q=0.8",
                },
            )
            with urlopen(req, timeout=20) as resp:
                raw = resp.read()
                for enc in ("utf-8", "windows-1250", "iso-8859-2", "latin-1"):
                    try:
                        return raw.decode(enc)
                    except UnicodeDecodeError:
                        continue
                return raw.decode("utf-8", errors="ignore")
        except Exception as exc:
            if attempt == retries:
                print(f"[WARN] Nie udało się pobrać {url}: {exc}")
                return ""
            time.sleep(1.2 * attempt)
    return ""


def parse_draws_from_html(html: str) -> list[dict]:
    if not html:
        return []

    clean_text = re.sub(r"<[^>]+>", " ", html)
    clean_text = re.sub(r"&nbsp;|&#160;", " ", clean_text)
    clean_text = re.sub(r"\s+", " ", clean_text)

    records: list[dict] = []
    date_pattern = re.compile(r"\b(\d{2}\.\d{2}\.\d{4}|\d{4}-\d{2}-\d{2})\b")
    matches = list(date_pattern.finditer(clean_text))

    for idx, match in enumerate(matches):
        raw_date = match.group(1)
        start_pos = match.end()
        end_pos = matches[idx + 1].start() if idx + 1 < len(matches) else len(clean_text)
        chunk = clean_text[start_pos:end_pos]

        if "." in raw_date:
            dd, mm, yyyy = raw_date.split(".")
            iso_date = f"{yyyy}-{mm}-{dd}"
        else:
            iso_date = raw_date

        time_match = re.search(r"\b(14:00|22:00)\b", chunk)
        draw_time = time_match.group(1) if time_match else "22:00"

        # Wyciągamy unikalne liczby z zakresu 1..80 po dacie (pomijając samą godzinę)
        chunk_no_time = re.sub(r"\b(?:14:00|22:00)\b", " ", chunk)
        nums: list[int] = []
        for tok in re.findall(r"\b\d{1,2}\b", chunk_no_time):
            val = int(tok)
            if 1 <= val <= 80 and val not in nums:
                nums.append(val)
            if len(nums) == 20:
                break

        if len(nums) == 20:
            draw_no_match = re.search(r"\b(\d{3,6})\b", chunk)
            draw_no = int(draw_no_match.group(1)) if draw_no_match else None
            records.append({
                "id": f"{iso_date}-{draw_time}",
                "drawNo": draw_no,
                "date": iso_date,
                "time": draw_time,
                "status": "published",
                "numbers": sorted(nums),
            })

    return records


def load_json_list(path: Path) -> list[dict]:
    if not path.exists():
        return []
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except Exception:
        return []


def merge_draws(base_rows: list[dict], incoming_rows: list[dict]) -> list[dict]:
    by_key: dict[str, dict] = {}
    for item in base_rows:
        if not isinstance(item, dict):
            continue
        nums = item.get("numbers")
        if isinstance(nums, list) and len(nums) >= 6:
            d = str(item.get("date", ""))
            t = "14:00" if item.get("time") == "14:00" else "22:00"
            key = f"{d}-{t}"
            cleaned = sorted(set(int(n) for n in nums if 1 <= int(n) <= 80))[:20]
            if len(cleaned) >= 6 and d:
                by_key[key] = {
                    "id": item.get("id") or key,
                    "drawNo": item.get("drawNo"),
                    "date": d,
                    "time": t,
                    "status": "published",
                    "numbers": cleaned,
                }

    for item in incoming_rows:
        if not isinstance(item, dict):
            continue
        if item.get("status") not in (None, "published"):
            continue
        nums = item.get("numbers")
        if isinstance(nums, list) and len(nums) >= 6:
            d = str(item.get("date", ""))
            t = "14:00" if item.get("time") == "14:00" else "22:00"
            key = f"{d}-{t}"
            prev = by_key.get(key, {})
            cleaned = sorted(set(int(n) for n in nums if 1 <= int(n) <= 80))[:20]
            if len(cleaned) >= 6 and d:
                by_key[key] = {
                    "id": item.get("id") or prev.get("id") or key,
                    "drawNo": item.get("drawNo") or prev.get("drawNo"),
                    "date": d,
                    "time": t,
                    "status": "published",
                    "numbers": cleaned,
                }

    return sorted(by_key.values(), key=lambda x: f"{x['date']} {x['time']}", reverse=True)


def main():
    existing_full = load_json_list(FULL_DB_FILE)
    recent_rows = load_json_list(RECENT_DB_FILE)

    scraped_rows: list[dict] = []
    if not existing_full:
        for idx, url in enumerate(ARCHIVE_URLS, start=1):
            html = fetch_html(url)
            parsed = parse_draws_from_html(html)
            scraped_rows.extend(parsed)
            if idx % 25 == 0 or idx == len(ARCHIVE_URLS):
                print(f"[INFO] Przetworzono {idx}/{len(ARCHIVE_URLS)} stron (dotąd {len(scraped_rows)} losowań).")
            time.sleep(0.25)

    merged = merge_draws(existing_full if existing_full else scraped_rows, recent_rows)

    if merged or FULL_DB_FILE.exists():
        FULL_DB_FILE.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"Gotowe: zapisano {FULL_DB_FILE} ({len(merged)} prawdziwych losowań).")
    else:
        print("[WARN] Nie pobrano żadnych prawdziwych losowań — plik pełnej bazy nie został utworzony.")


if __name__ == "__main__":
    main()
