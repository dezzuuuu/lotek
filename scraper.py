import json
import re
from datetime import datetime
import requests
from bs4 import BeautifulSoup

URL_MULTIPASKO = "https://www.multipasko.pl/wyniki-lotto/multi-lotek/"
DATA_FILE = "wyniki_lotto_30dni.json"


def pobierz_wyniki_14_22():
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Pobieram: {URL_MULTIPASKO}")
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "pl-PL,pl;q=0.9,en-US;q=0.8,en;q=0.7",
        "Referer": "https://www.multipasko.pl/",
    }

    try:
        resp = requests.get(URL_MULTIPASKO, headers=headers, timeout=20)
        print(f"Status HTTP: {resp.status_code} | Końcowy URL: {resp.url} | Rozmiar HTML: {len(resp.text)}")
        resp.raise_for_status()

        soup = BeautifulSoup(resp.text, "html.parser")
        nowe_losowania = []

        # Przeszukujemy wiersze tabel i bloki wyników
        kandydaci = soup.select("table tr, .wyniki tr, .losowanie, .wynik")
        for box in kandydaci:
            text = " ".join(box.get_text(" ", strip=True).split())
            if not text:
                continue

            data_match = re.search(r"\b(\d{2}[./-]\d{2}[./-]\d{4}|\d{4}-\d{2}-\d{2})\b", text)
            godz_match = re.search(r"\b(14:00|22:00)\b", text)

            cleaned = text
            if data_match:
                cleaned = cleaned.replace(data_match.group(1), " ")
            if godz_match:
                cleaned = cleaned.replace(godz_match.group(1), " ")

            # Usuwamy ewentualne godziny typu HH:MM przed wyłuskaniem liczb 1..80
            cleaned = re.sub(r"\b\d{1,2}:\d{2}\b", " ", cleaned)

            nums = [
                int(n) for n in re.findall(r"\b\d{1,2}\b", cleaned)
                if 1 <= int(n) <= 80
            ]

            # Multi Multi ma 20 liczb wylosowanych (czasem też plus)
            if data_match and len(nums) >= 10:
                nowe_losowania.append({
                    "date": data_match.group(1),
                    "time": godz_match.group(1) if godz_match else "22:00",
                    "numbers": nums[:20],
                })

        unikalne = {}
        for item in nowe_losowania:
            key = f"{item['date']}_{item['time']}"
            if key not in unikalne:
                unikalne[key] = item

        wynik = list(unikalne.values())[:60]

        if len(wynik) > 0:
            with open(DATA_FILE, "w", encoding="utf-8") as f:
                json.dump(wynik, f, ensure_ascii=False, indent=2)
            print(f"Sukces! Zapisano {len(wynik)} losowań do {DATA_FILE}.")
        else:
            print("Uwaga: nie znaleziono losowań bieżącymi selektorami. Nie nadpisuję pliku JSON.")
            print("TITLE:", soup.title.string.strip() if soup.title and soup.title.string else "brak")
            print("SAMPLE:", " ".join(soup.get_text(" ", strip=True).split())[:700])

    except Exception as e:
        print(f"Błąd podczas pobierania danych: {e}")


if __name__ == "__main__":
    pobierz_wyniki_14_22()
