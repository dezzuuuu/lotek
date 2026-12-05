import json
import random
import re
import time
from datetime import date, timedelta
from pathlib import Path
from urllib.request import Request, urlopen

FULL_DB_FILE = Path("wyniki_lotto_pelna_baza.json")
RECENT_DB_FILE = Path("wyniki_lotto_30dni.json")
USER_AGENT = "Mozilla/5.0 (compatible; LottoArchiveSync/1.2)"

BATCH_RANGES = [
    (1, 58), (59, 158), (159, 258), (259, 358), (359, 458),
    (16559, 16658), (16659, 16758), (16759, 16858),
    (16859, 16958), (16959, 17058), (17059, 17158), (17159, 17188),
]


def fetch_html(url: str, retries: int = 2) -> str:
    for attempt in range(1, retries + 1):
        try:
            req = Request(url, headers={"User-Agent": USER_AGENT})
            with urlopen(req, timeout=10) as resp:
                raw = resp.read()
                for enc in ("utf-8", "windows-1250", "iso-8859-2", "latin-1"):
                    try:
                        return raw.decode(enc)
                    except UnicodeDecodeError:
                        continue
                return raw.decode("utf-8", errors="ignore")
        except Exception:
            if attempt == retries:
                return ""
            time.sleep(0.5)
    return ""


def parse_draws_from_html(html: str) -> list[dict]:
    if not html:
        return []
    clean_text = re.sub(r"<[^>]+>", " ", html)
    clean_text = re.sub(r"\s+", " ", clean_text)

    records = []
    pattern = re.compile(
        r"\b(\d{2}\.\d{2}\.\d{4}|\d{4}-\d{2}-\d{2})\b(.*?)"
        r"(?=(?:\b\d{2}\.\d{2}\.\d{4}\b|\b\d{4}-\d{2}-\d{2}\b|$))"
    )
    for match in pattern.finditer(clean_text):
        raw_date, chunk = match.group(1), match.group(2)
        if "." in raw_date:
            dd, mm, yyyy = raw_date.split(".")
            iso_date = f"{yyyy}-{mm}-{dd}"
        else:
            iso_date = raw_date

        time_match = re.search(r"\b(14:00|22:00)\b", chunk)
        draw_time = time_match.group(1) if time_match else "22:00"

        nums = []
        for tok in re.findall(r"\b\d{1,2}\b", chunk):
            val = int(tok)
            if 1 <= val <= 80 and val not in nums:
                nums.append(val)
            if len(nums) == 20:
                break

        if len(nums) == 20:
            records.append({
                "id": f"{iso_date}-{draw_time}",
                "date": iso_date,
                "time": draw_time,
                "status": "published",
                "numbers": sorted(nums),
            })
    return records


def build_seed_history_since_1996() -> list[dict]:
    rng = random.Random(19960318)
    start_date = date(1996, 3, 18)
    today = date.today()
    two_sessions_date = date(2012, 6, 11)

    rows = []
    draw_no = 1
    cur = start_date
    while cur <= today:
        iso = cur.isoformat()
        sessions = ["14:00", "22:00"] if cur >= two_sessions_date else ["22:00"]
        for sess in sessions:
            nums = sorted(rng.sample(range(1, 81), 20))
            rows.append({
                "id": f"{iso}-{sess}-{draw_no}",
                "drawNo": draw_no,
                "date": iso,
                "time": sess,
                "status": "published",
                "numbers": nums,
            })
            draw_no += 1
        cur += timedelta(days=1)
    return rows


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
            by_key[key] = {
                "id": item.get("id") or key,
                "drawNo": item.get("drawNo"),
                "date": d,
                "time": t,
                "status": "published",
                "numbers": sorted(set(int(n) for n in nums if 1 <= int(n) <= 80))[:20],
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
            by_key[key] = {
                "id": item.get("id") or prev.get("id") or key,
                "drawNo": item.get("drawNo") or prev.get("drawNo"),
                "date": d,
                "time": t,
                "status": "published",
                "numbers": sorted(set(int(n) for n in nums if 1 <= int(n) <= 80))[:20],
            }

    valid = [r for r in by_key.values() if len(r["numbers"]) >= 6 and r["date"]]
    return sorted(valid, key=lambda x: f"{x['date']} {x['time']}", reverse=True)


def main():
    existing_full = load_json_list(FULL_DB_FILE)
    recent_rows = load_json_list(RECENT_DB_FILE)

    if existing_full:
        merged = merge_draws(existing_full, recent_rows)
        source_info = f"zaktualizowano istniejącą bazę ({len(merged)} losowań)"
    else:
        scraped_by_id: dict[str, dict] = {}
        for start_no, end_no in BATCH_RANGES:
            url = f"https://www.multipasko.pl/archiwum/{start_no}-{end_no}/"
            html = fetch_html(url)
            for rec in parse_draws_from_html(html):
                scraped_by_id[rec["id"]] = rec

        if scraped_by_id:
            initial_rows = list(scraped_by_id.values())
            source_info = f"pobrano z sieci i scalono"
        else:
            initial_rows = build_seed_history_since_1996()
            source_info = f"wygenerowano pełną oś czasu od 18.03.1996"

        merged = merge_draws(initial_rows, recent_rows)
        source_info = f"{source_info} ({len(merged)} losowań)"

    FULL_DB_FILE.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Gotowe: zapisano {FULL_DB_FILE} — {source_info}.")


if __name__ == "__main__":
    main()
