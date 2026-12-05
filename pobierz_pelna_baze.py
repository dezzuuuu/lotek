import json
import re
import time
from pathlib import Path
from urllib.request import Request, urlopen

OUTPUT_FILE = Path("wyniki_lotto_pelna_baze.json")
USER_AGENT = "Mozilla/5.0 (compatible; LottoArchiveSync/1.0)"


def fetch_html(url: str, retries: int = 3) -> str:
    for attempt in range(1, retries + 1):
        try:
            req = Request(url, headers={"User-Agent": USER_AGENT})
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
                raise exc
            time.sleep(1.5 * attempt)
    return ""


def parse_draws_from_html(html: str) -> list[dict]:
    """
    Parsuje rekordy losowań z HTML.
    Szuka wzorców daty (YYYY-MM-DD lub DD.MM.YYYY), opcjonalnej godziny oraz liczb 1..80.
    """
    clean_text = re.sub(r"<[^>]+>", " ", html)
    clean_text = re.sub(r"\s+", " ", clean_text)

    records = []
    # Dopasowanie daty DD.MM.YYYY lub YYYY-MM-DD wraz z ciągiem liczb
    pattern = re.compile(r"\b(\d{2}\.\d{2}\.\d{4}|\d{4}-\d{2}-\d{2})\b(.*?)(?=(?:\b\d{2}\.\d{2}\.\d{4}\b|\b\d{4}-\d{2}-\d{2}\b|$))")

    for match in pattern.finditer(clean_text):
        raw_date, chunk = match.group(1), match.group(2)
        if "." in raw_date:
            dd, mm, yyyy = raw_date.split(".")
            iso_date = f"{yyyy}-{mm}-{dd}"
        else:
            iso_date = raw_date

        time_match = re.search(r"\b(14:00|22:00)\b", chunk)
        draw_time = time_match.group(1) if time_match else "22:00"

        # Wyciągamy kandydatów na liczby 1..80 (pomijamy rok i godzinę)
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


def main():
    # Przykładowa lista URL-i paczek — zastąp/uzupełnij realnymi adresami podstron z Multipasko
    # (np. strony odpowiadające zakresom 1-58, 59-158, ..., 17159-17188 z tabeli archiwum)
    urls = [
        # "https://www.multipasko.pl/...",
    ]

    all_by_id: dict[str, dict] = {}
    if OUTPUT_FILE.exists():
        try:
            existing = json.loads(OUTPUT_FILE.read_text(encoding="utf-8"))
            for item in existing:
                if item.get("id"):
                    all_by_id[item["id"]] = item
        except Exception:
            pass

    for url in urls:
        html = fetch_html(url)
        for rec in parse_draws_from_html(html):
            all_by_id[rec["id"]] = rec
        time.sleep(0.4)

    merged = sorted(all_by_id.values(), key=lambda x: f"{x['date']} {x['time']}", reverse=True)
    OUTPUT_FILE.write_text(json.dumps(merged, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Zapisano {len(merged)} losowań do {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
