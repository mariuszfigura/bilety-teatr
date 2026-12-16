"""
Sprawdza strony spektakli Teatru Słowackiego w Krakowie i wysyła maila,
gdy pojawi się nowy termin z biletami w sprzedaży.

Jak to działa:
- Na stronie spektaklu termin z dostępnymi biletami ma link do
  https://bilety.teatrwkrakowie.pl/kup-bilet/...
- Wyprzedane terminy takiego linku nie mają (prowadzą do "#").
- Skrypt zapamiętuje w pliku widziane.json linki z poprzedniego sprawdzenia
  i wysyła maila tylko o tych, których wcześniej nie było.
"""

import json
import os
import re
import smtplib
import sys
import time
from email.message import EmailMessage
from pathlib import Path

import requests

# Spektakle do obserwowania: nazwa -> adres strony spektaklu
SPEKTAKLE = {
    "Antygona": "https://teatrwkrakowie.pl/spektakl/antygona",
    "1989": "https://teatrwkrakowie.pl/spektakl/1989",
}

PLIK_STANU = Path(__file__).with_name("widziane.json")
WZORZEC_LINKU = re.compile(r"https://bilety\.teatrwkrakowie\.pl/kup-bilet/[A-Za-z0-9\-_/]+")
NAGLOWKI = {"User-Agent": "Mozilla/5.0 (powiadomienia o biletach - prywatny skrypt)"}


def pobierz_strone(url: str) -> str | None:
    """Pobiera stronę; przy błędzie próbuje jeszcze 2 razy."""
    for proba in range(3):
        try:
            odp = requests.get(url, headers=NAGLOWKI, timeout=30)
            odp.raise_for_status()
            return odp.text
        except requests.RequestException as blad:
            print(f"  Próba {proba + 1}: nie udało się pobrać {url}: {blad}")
            time.sleep(10)
    return None


def znajdz_linki_do_biletow(html: str) -> list[str]:
    return sorted(set(WZORZEC_LINKU.findall(html)))


def opis_terminu(link: str) -> str:
    """Z linku .../1989-2026-12-18-19-00 robi '18.12.2026, godz. 19:00'."""
    m = re.search(r"(\d{4})-(\d{2})-(\d{2})-(\d{2})-(\d{2})$", link)
    if not m:
        return link
    rok, mies, dzien, godz, minuty = m.groups()
    return f"{dzien}.{mies}.{rok}, godz. {godz}:{minuty}"


def wyslij_maila(temat: str, tresc: str) -> None:
    nadawca = os.environ["GMAIL_USER"]
    haslo = os.environ["GMAIL_APP_PASSWORD"]
    odbiorca = os.environ.get("MAIL_TO") or nadawca

    wiadomosc = EmailMessage()
    wiadomosc["Subject"] = temat
    wiadomosc["From"] = nadawca
    wiadomosc["To"] = odbiorca
    wiadomosc.set_content(tresc)

    with smtplib.SMTP_SSL("smtp.gmail.com", 465) as serwer:
        serwer.login(nadawca, haslo)
        serwer.send_message(wiadomosc)
    print(f"  Wysłano maila do {odbiorca}")


def main() -> None:
    poprzednio = {}
    if PLIK_STANU.exists():
        poprzednio = json.loads(PLIK_STANU.read_text(encoding="utf-8"))

    teraz = {}
    nowosci = []  # (spektakl, link)

    for nazwa, url in SPEKTAKLE.items():
        print(f"Sprawdzam: {nazwa}")
        html = pobierz_strone(url)
        if html is None:
            # Strona chwilowo nie działa - zostawiamy poprzedni stan, żeby
            # po powrocie strony nie wysłać fałszywych powiadomień.
            teraz[nazwa] = poprzednio.get(nazwa, [])
            continue

        linki = znajdz_linki_do_biletow(html)
        teraz[nazwa] = linki
        print(f"  Terminy z biletami: {len(linki)}")

        for link in linki:
            if link not in poprzednio.get(nazwa, []):
                nowosci.append((nazwa, link))

    if nowosci:
        tytuly = sorted({n for n, _ in nowosci})
        temat = "Bilety dostępne: " + ", ".join(tytuly)
        linie = ["Pojawiły się bilety w Teatrze Słowackiego!", ""]
        for nazwa, link in nowosci:
            linie.append(f"{nazwa} – {opis_terminu(link)}")
            linie.append(f"  Kup tutaj: {link}")
            linie.append("")
        linie.append("Bilety szybko znikają, więc warto kliknąć od razu.")
        wyslij_maila(temat, "\n".join(linie))
    else:
        print("Brak nowych terminów z biletami.")

    PLIK_STANU.write_text(json.dumps(teraz, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    try:
        main()
    except KeyError as brak:
        print(f"Brakuje ustawienia {brak} - sprawdź sekrety w GitHubie (krok 4 instrukcji).")
        sys.exit(1)
