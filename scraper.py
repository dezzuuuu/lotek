import json
import re
from datetime import datetime, timezone, timedelta
import requests
from bs4 import BeautifulSoup

URL_MULTIPASKO = "https://www.multipasko.pl/wyniki-lotto/multi-lotek/"
DATA_FILE = "wyniki_lotto_30dni.json"


def pobierz_wyniki_14_22():
    # Aktualny czas w Polsce (CET/CEST)
    pl_tz = timezone(timedelta(hours=1))
    teraz_pl = datetime.now(pl_tz)
    dzis_str = teraz_pl.strftime("%Y-%m-%d")

    print(f"[{teraz_pl.strftime('%Y-%m-%d %H:%M:%S')}] Pobieram wyniki z: {URL_MULTIPASKO}")
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/124.0.0.0 Safari/537.36"
        ),
        "Accept-Language": "pl-PL,pl;q=0.9,en;q=0.8",
        "Referer": "https://www.multipasko.pl/",
    }

    try:
        resp = requests.get(URL_MULTIPASKO, headers=headers, timeout=20)
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")

        surowe_wpisy = []
        ostatnia_znana_data = None

        # Analizujemy wiersze tabeli wyników na Multipasko
        for tr in soup.select("table tr, .wyniki tr, .losowanie"):
            text = " ".join(tr.get_text(" ", strip=True).split())
            if not text:
                continue

            # Szukamy daty w formacie YYYY-MM-DD lub DD.MM.YYYY / DD-MM-YYYY
            data_match = re.search(r"\b(\d{4}-\d{2}-\d{2}|\d{2}[./-]\d{2}[./-]\d{4})\b", text)
            if data_match:
                raw_date = data_match.group(1)
                # Normalizacja daty do YYYY-MM-DD
                if re.match(r"\d{2}[./-]\d{2}[./-]\d{4}", raw_date):
                    parts = re.split(r"[./-]", raw_date)
                    ostatnia_znana_data = f"{parts[2]}-{parts[1]}-{parts[0]}"
                else:
                    ostatnia_znana_data = raw_date

            if not ostatnia_znana_data:
                continue

            # Szukamy godziny (14:00 lub 22:00)
            godz_match = re.search(r"\b(14:00|22:00)\b", text)

            # Wycinamy daty i godziny, żeby nie pomylić ich z wylosowanymi kulami
            cleaned = re.sub(r"\b(\d{4}-\d{2}-\d{2}|\d{2}[./-]\d{2}[./-]\d{4})\b", " ", text)
            cleaned = re.sub(r"\b\d{1,2}:\d{2}\b", " ", cleaned)

            nums = [
                int(n) for n in re.findall(r"\b\d{1,2}\b", cleaned)
                if 1 <= int(n) <= 80
            ]

            # Jeżeli wiersz zawiera zestaw liczb (min. 10 dla Multi Multi)
            if len(nums) >= 10:
                # Jeśli w wierszu są dwa losowania naraz (np. 40 liczb = 22:00 i 14:00)
                if len(nums) >= 38:
                    surowe_wpisy.append({
                        "date": ostatnia_znana_data,
                        "time": "22:00",
                        "status": "published",
                        "numbers": sorted(nums[:20])
                    })
                    surowe_wpisy.append({
                        "date": ostatnia_znana_data,
                        "time": "14:00",
                        "status": "published",
                        "numbers": sorted(nums[20:40])
                    })
                else:
                    surowe_wpisy.append({
                        "date": ostatnia_znana_data,
                        "time": godz_match.group(1) if godz_match else None,
                        "status": "published",
                        "numbers": sorted(nums[:20])
                    })

        # Grupowanie po dacie, aby przypisać 22:00 i 14:00 jeśli strona nie podała godzin wprost
        pogrupowane = {}
        for wpis in surowe_wpisy:
            d = wpis["date"]
            pogrupowane.setdefault(d, []).append(wpis)

        finalne_losowania = []
        for d in sorted(pogrupowane.keys(), reverse=True):
            wpisy_dnia = pogrupowane[d]
            if len(wpisy_dnia) >= 2:
                # Na Multipasko najnowsze losowanie z dnia (22:00) jest na górze, a 14:00 pod nim
                if not wpisy_dnia[0]["time"]:
                    wpisy_dnia[0]["time"] = "22:00"
                if not wpisy_dnia[1]["time"]:
                    wpisy_dnia[1]["time"] = "14:00"
                finalne_losowania.extend(wpisy_dnia[:2])
            else:
                jedyny = wpisy_dnia[0]
                if not jedyny["time"]:
                    # Jeśli to dzisiejszy dzień i jest przed 22:00, to jedyne losowanie jest z 14:00
                    if d == dzis_str and teraz_pl.hour < 22:
                        jedyny["time"] = "14:00"
                    else:
                        jedyny["time"] = "22:00"
                finalne_losowania.append(jedyny)

        # Uzupełnienie dzisiejszych brakujących losowań statusem "Wyniki wkrótce"
        dzisiejsze_godziny = {x["time"] for x in finalne_losowania if x["date"] == dzis_str}
        for godz in ["22:00", "14:00"]:
            if godz not in dzisiejsze_godziny:
                finalne_losowania.insert(0, {
                    "date": dzis_str,
                    "time": godz,
                    "status": "pending",
                    "message": "Wyniki wkrótce",
                    "numbers": []
                })

        # Sortowanie chronologiczne od najnowszego (data malejąco, potem 22:00 przed 14:00)
        finalne_losowania.sort(key=lambda x: (x["date"], x["time"]), reverse=True)
        wynik = finalne_losowania[:62]

        if len(wynik) > 0:
            with open(DATA_FILE, "w", encoding="utf-8") as f:
                json.dump(wynik, f, ensure_ascii=False, indent=2)
            print(f"Sukces! Zapisano {len(wynik)} wpisów (14:00 oraz 22:00) do {DATA_FILE}.")

    except Exception as e:
        print(f"Błąd podczas pobierania danych: {e}")


if __name__ == "__main__":
    pobierz_wyniki_14_22()
