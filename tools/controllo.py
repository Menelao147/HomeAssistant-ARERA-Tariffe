"""Scarica i file veri di ARERA e li legge: fallisce se qualcosa è cambiato."""

import importlib.util
import sys
import urllib.request
from datetime import date
from pathlib import Path

_percorso = Path(__file__).parents[1] / "custom_components/arera_tariffe/arera.py"
_spec = importlib.util.spec_from_file_location("arera", _percorso)
arera = importlib.util.module_from_spec(_spec)
sys.modules["arera"] = arera
_spec.loader.exec_module(arera)


def scarica(url):
    richiesta = urllib.request.Request(url, headers={"User-Agent": "ha-arera-tariffe"})
    with urllib.request.urlopen(richiesta, timeout=60) as risposta:
        return risposta.read(10_000_000)


def main():
    for tipo in ("luce", "gas"):
        url = arera.trova_link(tipo, scarica(arera.PAGINE[tipo]).decode("utf-8", "replace"))
        dati = scarica(url)
        if tipo == "luce":
            letti = [arera.leggi_luce(dati, r) for r in (True, False)]
        else:
            letti = [arera.leggi_gas(dati, a, c) for a in arera.AMBITI for c in arera.CLASSI]
        for d in letti:
            arera.controlla(d)
        anno, mese = map(int, letti[0].mese.split("-"))
        ritardo = (date.today().year - anno) * 12 + date.today().month - mese
        if ritardo > 3:
            raise arera.FormatoInatteso(f"{tipo}: ultimo mese {letti[0].mese}, troppo vecchio")
        print(f"{tipo}: ok, mese {letti[0].mese}, {url}")


if __name__ == "__main__":
    main()
