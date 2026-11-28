import requests
from bs4 import BeautifulSoup
import json
from datetime import datetime

URL_MULTIPASKO = "https://www.multipasko.pl/wyniki-lotto/multi-multi/"
DATA_FILE = "wyniki_lotto_30dni.json"

def pobierz_wyniki_14_22():
    print(f"[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Rozpoczynam pobieranie wyników...")
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }

    try:
        response = requests.get(URL_MULTIPASKO, headers=headers, timeout=15)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")

        nowe_losowania = []
        wiersze = soup.select("table.wyniki tr")

        for wiersz in wiersze[:60]:
            data_el = wiersz.select_one(".data")
            godzina_el = wiersz.select_one(".godzina")
            liczby_el = wiersz.select(".liczba")

            if data_el and liczby_el:
                liczby = sorted([int(x.text.strip()) for x in liczby_el if x.text.strip().isdigit()])
                godzina = godzina_el.text.strip() if godzina_el else "22:00"

                nowe_losowania.append({
                    "date": data_el.text.strip(),
                    "time": godzina,
                    "numbers": liczby
                })

        with open(DATA_FILE, "w", encoding="utf-8") as f:
            json.dump(nowe_losowania, f, ensure_ascii=False, indent=2)

        print(f"Zapisano pomyślnie {len(nowe_losowania)} losowań do {DATA_FILE}.")

    except Exception as e:
        print(f"Błąd podczas pobierania danych: {e}")

if __name__ == "__main__":
    pobierz_wyniki_14_22()
