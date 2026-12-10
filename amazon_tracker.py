import csv
import os
import random
import re
import time
from datetime import datetime
from playwright.sync_api import sync_playwright

FILE_GIOCHI = "giochi.csv"
FILE_STORICO = "storico_amazon.csv"
CARTELLA_PROFILO = "browser_profile"

# Metti True se non vuoi vedere la finestra del browser (sconsigliato ai primi giri)
HEADLESS = False


def parse_prezzo(testo: str) -> str:
    if not testo:
        return ""
    match = re.search(r"(\d{1,3}(?:\.\d{3})*(?:,\d{1,2})|\d+(?:[.,]\d{1,2})?)", testo)
    if not match:
        return ""
    num = match.group(1)
    if "," in num and "." in num:
        num = num.replace(".", "").replace(",", ".")
    elif "," in num:
        num = num.replace(",", ".")
    try:
        return f"{float(num):.2f}"
    except ValueError:
        return ""


def carica_giochi_con_asin():
    if not os.path.exists(FILE_GIOCHI):
        print(f"File '{FILE_GIOCHI}' non trovato. Esegui prima apri_ricerche.py o crealo.")
        return []

    giochi = []
    with open(FILE_GIOCHI, "r", newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f, delimiter=";")
        for row in reader:
            nome = (row.get("nome") or "").strip()
            asin = (row.get("asin") or "").strip().upper()
            if nome and asin:
                giochi.append({"nome": nome, "asin": asin})
    return giochi


def salva_riga_storico(riga: list):
    nuovo_file = not os.path.exists(FILE_STORICO)
    with open(FILE_STORICO, "a", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f, delimiter=";")
        if nuovo_file:
            writer.writerow(["data", "ora", "gioco", "asin", "prezzo", "stato", "url"])
        writer.writerow(riga)


def leggi_prezzo_pagina(page, asin: str):
    url = f"https://www.amazon.it/dp/{asin}"
    page.goto(url, wait_until="domcontentloaded", timeout=35000)
    time.sleep(random.uniform(2.0, 3.5))

    # Controllo CAPTCHA
    if page.locator("form[action*='validateCaptcha']").count() > 0:
        if not HEADLESS:
            input("\n[!] Amazon ha chiesto un CAPTCHA. Risolvilo nel browser e premi INVIO qui per continuare...")
            time.sleep(2.0)
        else:
            return "", "CAPTCHA", url

    # Controllo pagina rimossa / 404
    if "Siamo spiacenti" in page.title() or page.locator("img[alt*='Cani di Amazon']").count() > 0:
        return "", "PAGINA_NON_TROVATA", url

    # Controllo disponibilità
    avail = page.locator("#availability").first
    if avail.count() > 0 and "attualmente non disponibile" in avail.inner_text().lower():
        return "", "NON_DISPONIBILE", url

    selettori_prezzo = [
        "#corePriceDisplay_desktop_feature_div .a-price .a-offscreen",
        "#corePrice_feature_div .a-price .a-offscreen",
        ".apexPriceToPay .a-offscreen",
        "#priceblock_ourprice",
    ]
    for sel in selettori_prezzo:
        loc = page.locator(sel).first
        if loc.count() > 0:
            prezzo = parse_prezzo(loc.inner_text().strip())
            if prezzo:
                return prezzo, "OK", url

    return "", "PREZZO_NON_TROVATO", url


def main():
    giochi = carica_giochi_con_asin()
    if not giochi:
        print("Nessun gioco con codice ASIN trovato in giochi.csv.")
        return

    print(f"Trovati {len(giochi)} giochi con ASIN. Avvio controllo Amazon...")

    with sync_playwright() as p:
        context = p.chromium.launch_persistent_context(
            user_data_dir=CARTELLA_PROFILO,
            headless=HEADLESS,
            locale="it-IT",
            viewport={"width": 1280, "height": 800},
        )
        page = context.new_page()

        tot = len(giochi)
        for i, g in enumerate(giochi, start=1):
            print(f"[{i}/{tot}] Controllo {g['nome']} ({g['asin']})...", end=" ", flush=True)
            try:
                prezzo, stato, url = leggi_prezzo_pagina(page, g["asin"])
            except Exception as e:
                prezzo, stato, url = "", f"ERRORE: {type(e).__name__}", f"https://www.amazon.it/dp/{g['asin']}"

            adesso = datetime.now()
            salva_riga_storico([
                adesso.strftime("%Y-%m-%d"),
                adesso.strftime("%H:%M:%S"),
                g["nome"],
                g["asin"],
                prezzo,
                stato,
                url,
            ])

            if prezzo:
                print(f"{prezzo} € ({stato})")
            else:
                print(f"- ({stato})")

            # Pausa tra un prodotto e l'altro per non farsi bloccare
            if i < tot:
                time.sleep(random.uniform(4.0, 8.0))

        context.close()

    print(f"\nFinito! Storico aggiornato in '{FILE_STORICO}'.")


if __name__ == "__main__":
    main()