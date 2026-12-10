import csv
import os
import time
import webbrowser
from urllib.parse import quote_plus

FILE_GIOCHI = "giochi.csv"

SITI = {
    "1": ("eBay.it (Solo Italia, Compralo Subito, dal più economico)",
          lambda q: f"https://www.ebay.it/sch/i.html?_nkw={quote_plus(q + ' gioco da tavolo')}&LH_PrefLoc=1&LH_BIN=1&_sop=15"),
    "2": ("Subito.it (Usato Italia)",
          lambda q: f"https://www.subito.it/annunci-italia/vendita/usato/?q={quote_plus(q)}"),
    "3": ("Vinted.it (Dal più recente)",
          lambda q: f"https://www.vinted.it/catalog?search_text={quote_plus(q)}&order=newest_last"),
    "4": ("Amazon.it (Ricerca per trovare ASIN)",
          lambda q: f"https://www.amazon.it/s?k={quote_plus(q + ' gioco da tavolo')}"),
}


def crea_csv_esempio():
    with open(FILE_GIOCHI, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(["nome", "query_ricerca", "asin"])
        writer.writerow(["Brass Birmingham", "Brass Birmingham", "B07KR4V73T"])
        writer.writerow(["La Guerra dell'Anello", "La Guerra dell'Anello", ""])
        writer.writerow(["Dune Imperium", "Dune Imperium", ""])
    print(f"Creato file di esempio '{FILE_GIOCHI}'. Modificalo con i tuoi giochi e rilancia!")


def carica_giochi():
    if not os.path.exists(FILE_GIOCHI):
        crea_csv_esempio()
        return []

    giochi = []
    with open(FILE_GIOCHI, "r", newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f, delimiter=";")
        for row in reader:
            nome = (row.get("nome") or "").strip()
            if not nome:
                continue
            query = (row.get("query_ricerca") or "").strip() or nome
            asin = (row.get("asin") or "").strip()
            giochi.append({"nome": nome, "query": query, "asin": asin})
    return giochi


def seleziona_indici(testo, totale):
    testo = testo.strip().lower()
    if not testo or testo == "tutti":
        return list(range(totale))

    scelti = set()
    for parte in testo.split(","):
        parte = parte.strip()
        if "-" in parte:
            try:
                inizio, fine = parte.split("-", 1)
                for n in range(int(inizio), int(fine) + 1):
                    if 1 <= n <= totale:
                        scelti.add(n - 1)
            except ValueError:
                pass
        elif parte.isdigit():
            n = int(parte)
            if 1 <= n <= totale:
                scelti.add(n - 1)
    return sorted(scelti)


def main():
    giochi = carica_giochi()
    if not giochi:
        return

    print("\n=== LISTA PRODOTTI IN giochi.csv ===")
    for i, g in enumerate(giochi, start=1):
        asin_info = g["asin"] if g["asin"] else "mancante"
        print(f" {i:2d}. {g['nome']}  (cerca: '{g['query']}' | ASIN: {asin_info})")

    scelta_prod = input("\nQuali prodotti vuoi aprire? [INVIO = tutti, oppure es: 1,3,5-8]: ")
    indici = seleziona_indici(scelta_prod, len(giochi))
    if not indici:
        print("Nessun prodotto valido selezionato.")
        return

    print("\n=== SCEGLI IL SITO ===")
    for k, (desc, _) in SITI.items():
        print(f" [{k}] {desc}")

    scelta_siti = input("\nSeleziona uno o più siti (es: 2 oppure 1,2): ").strip()
    chiavi_siti = [s.strip() for s in scelta_siti.split(",") if s.strip() in SITI]
    if not chiavi_siti:
        print("Nessun sito valido selezionato.")
        return

    clock_str = input("Secondi di attesa (clock) tra un'apertura e l'altra [default 3]: ").strip()
    try:
        clock = max(0.5, float(clock_str)) if clock_str else 3.0
    except ValueError:
        clock = 3.0

    tot_schede = len(indici) * len(chiavi_siti)
    conferma = input(f"\nSto per aprire {tot_schede} schede nel browser (1 ogni {clock}s). Continuare? [s/N]: ")
    if conferma.strip().lower() != "s":
        print("Operazione annullata.")
        return

    contatore = 0
    for idx in indici:
        gioco = giochi[idx]
        for k in chiavi_siti:
            contatore += 1
            nome_sito, build_url = SITI[k]
            url = build_url(gioco["query"])
            print(f"[{contatore}/{tot_schede}] Apro ({nome_sito.split(' ')[0]}): {gioco['nome']}")
            webbrowser.open_new_tab(url)
            if contatore < tot_schede:
                time.sleep(clock)

    print("\nFatto! Tutte le schede sono state aperte.")


if __name__ == "__main__":
    main()