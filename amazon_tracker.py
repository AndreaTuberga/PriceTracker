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


def estrai_codice_asin(valore: str) -> str:
    """Accetta sia un ASIN puro (es. B09PSWVJDJ) sia un link Amazon completo."""
    valore = valore.strip()
    match_url = re.search(r"/(?:dp|gp/product)/([A-Z0-9]{10})", valore, re.IGNORECASE)
    if match_url:
        return match_url.group(1).upper()
    return valore.upper()


def carica_giochi_con_asin():
    if not os.path.exists(FILE_GIOCHI):
        print(f"File '{FILE_GIOCHI}' non trovato. Esegui prima apri_ricerche.py o crealo.")
        return []

    giochi = []
    with open(FILE_GIOCHI, "r", newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f, delimiter=";")
        for row in reader:
            nome = (row.get("nome") or "").strip()
            raw_asin = (row.get("asin") or "").strip()
            if not nome or not raw_asin:
                continue

            # Supporta più ASIN separati da virgola: es. B09PSWVJDJ, B0863QSLQ4
            lista_asin = [
                estrai_codice_asin(a)
                for a in raw_asin.split(",")
                if a.strip()
            ]
            # Rimuove eventuali duplicati mantenendo l'ordine
            lista_asin = list(dict.fromkeys(lista_asin))
            if lista_asin:
                giochi.append({"nome": nome, "asins": lista_asin})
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

    tot_asin = sum(len(g["asins"]) for g in giochi)
    print(f"Trovati {len(giochi)} giochi ({tot_asin} codici ASIN totali). Avvio controllo Amazon...")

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
            print(f"\n[{i}/{tot}] {g['nome']}")
            risultati_validi = []
            ultimo_esito = ("", "NON_DISPONIBILE", g["asins"][0], f"https://www.amazon.it/dp/{g['asins'][0]}")

            for j, asin in enumerate(g["asins"]):
                print(f"   - Controllo ASIN {asin}...", end=" ", flush=True)
                try:
                    prezzo, stato, url = leggi_prezzo_pagina(page, asin)
                except Exception as e:
                    prezzo, stato, url = "", f"ERRORE: {type(e).__name__}", f"https://www.amazon.it/dp/{asin}"

                if prezzo:
                    print(f"{prezzo} € ({stato})")
                    risultati_validi.append((float(prezzo), prezzo, stato, asin, url))
                else:
                    print(f"- ({stato})")
                    ultimo_esito = ("", stato, asin, url)

                # Pausa tra un ASIN e l'altro
                if j < len(g["asins"]) - 1:
                    time.sleep(random.uniform(3.0, 5.5))

            adesso = datetime.now()
            if risultati_validi:
                # Sceglie l'ASIN con il prezzo più basso
                _, best_prezzo, best_stato, best_asin, best_url = min(risultati_validi, key=lambda x: x[0])
                print(f"   => Migliore salvato: {best_prezzo} € (ASIN: {best_asin})")
                salva_riga_storico([
                    adesso.strftime("%Y-%m-%d"),
                    adesso.strftime("%H:%M:%S"),
                    g["nome"],
                    best_asin,
                    best_prezzo,
                    best_stato,
                    best_url,
                ])
            else:
                _, stato_err, asin_err, url_err = ultimo_esito
                salva_riga_storico([
                    adesso.strftime("%Y-%m-%d"),
                    adesso.strftime("%H:%M:%S"),
                    g["nome"],
                    ",".join(g["asins"]),
                    "",
                    stato_err,
                    url_err,
                ])

            # Pausa tra un gioco e l'altro
            if i < tot:
                time.sleep(random.uniform(4.0, 8.0))

        context.close()

    print(f"\nFinito! Storico aggiornato in '{FILE_STORICO}'.")


if __name__ == "__main__":
    main()