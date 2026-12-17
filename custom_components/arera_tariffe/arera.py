"""Lettura dei file ARERA con i corrispettivi per i clienti domestici (solo libreria standard)."""

from __future__ import annotations

import io
import re
import zipfile
from dataclasses import dataclass
from xml.etree import ElementTree as ET

BASE = "https://www.arera.it"
PAGINE = {
    "luce": f"{BASE}/consumatori/valori-rete-oneri-domestici-ee",
    "gas": f"{BASE}/consumatori/valori-rete-oneri-domestici-gas",
}
_LINK = {
    "luce": r"[^\"']*Corrispettivi_libero_elettrico_domestico_(\d{4})\.xlsx",
    "gas": r"[^\"']*Corrispettivi_libero_gas_domestico_(\d{4})\.xlsx",
}
MESI = ("gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio",
        "agosto", "settembre", "ottobre", "novembre", "dicembre")
# Chiave -> inizio dell'intestazione del blocco nel file del gas
AMBITI = {
    "nord_occidentale": "Valle d'Aosta",
    "nord_orientale": "Lombardia",
    "centrale": "Toscana",
    "centro_sud_orientale": "Abruzzo",
    "centro_sud_occidentale": "Lazio",
    "meridionale": "Calabria",
    "sardegna": "Sardegna",
}
# Limite superiore (Smc/anno) di ogni scaglione del gas
SCAGLIONI = (120, 480, 1560, 5000, 80000, 200000)
CLASSI = ("fino_a_g6", "g10_g40", "oltre_g40")
_MAX_BYTE = 10_000_000

_N = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


class FormatoInatteso(ValueError):
    """Il file o la pagina di ARERA non hanno la struttura prevista."""


def trova_link(tipo: str, html: str) -> str:
    """URL del file più recente collegato dalla pagina ARERA."""
    trovati = [(int(m.group(1)), m.group(0))
               for m in re.finditer(_LINK[tipo], html)]
    if not trovati:
        # Il nome è cambiato: qualunque foglio "libero domestico" della fornitura
        parola = "elettric" if tipo == "luce" else "gas"
        trovati = [(int(max(re.findall(r"20\d\d", u), default="0")), u)
                   for u in re.findall(r'href="([^"]+\.xlsx)"', html)
                   if all(p in u.lower() for p in ("libero", "domestic", parola))]
    if not trovati:
        raise FormatoInatteso(f"nessun file {tipo} nella pagina ARERA")
    url = max(trovati)[1]
    return url if url.startswith("https://") else BASE + url


def candidati(tipo: str, anno: int) -> list[str]:
    """Indirizzi previsti se la pagina non dà il link: anno in corso e precedente."""
    nome = "elettrico" if tipo == "luce" else "gas"
    return [f"{BASE}/fileadmin/area_operatori/prezzi_e_tariffe/"
            f"Corrispettivi_libero_{nome}_domestico_{a}.xlsx" for a in (anno, anno - 1)]


def _mese(nome: str) -> tuple[int, int] | None:
    parti = nome.lower().split()
    if len(parti) == 2 and parti[0] in MESI and parti[1].isdigit():
        return int(parti[1]), MESI.index(parti[0]) + 1
    return None


def _posizione(rif: str) -> tuple[int, str]:
    colonna, riga = re.match(r"([A-Z]+)(\d+)", rif).groups()
    return int(riga), colonna


def _foglio_recente(dati: bytes) -> tuple[str, dict[int, dict]]:
    """Restituisce (AAAA-MM, {riga: {colonna: valore}}) del mese più recente."""
    with zipfile.ZipFile(io.BytesIO(dati)) as z:
        if sum(i.file_size for i in z.infolist()) > 5 * _MAX_BYTE:
            raise FormatoInatteso("file troppo grande")
        testi = []
        if "xl/sharedStrings.xml" in z.namelist():
            testi = ["".join(t.text or "" for t in s.iter(f"{_N}t"))
                     for s in ET.fromstring(z.read("xl/sharedStrings.xml"))]
        rel = {r.get("Id"): r.get("Target")
               for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
        fogli = []
        for s in ET.fromstring(z.read("xl/workbook.xml")).iter(f"{_N}sheet"):
            if mese := _mese(s.get("name", "")):
                fogli.append((mese, rel[s.get(f"{_R}id")]))
        if not fogli:
            raise FormatoInatteso("nessun foglio mensile")
        (anno, mese), percorso = max(fogli)
        percorso = percorso.lstrip("/").removeprefix("xl/")
        radice = ET.fromstring(z.read(f"xl/{percorso}"))

    righe: dict[int, dict] = {}
    for c in radice.iter(f"{_N}c"):
        v = c.find(f"{_N}v")
        if v is None or v.text is None:
            continue
        riga, colonna = _posizione(c.get("r"))
        if c.get("t") == "s":
            valore = " ".join(testi[int(v.text)].split())
        elif c.get("t") == "str":
            valore = v.text.strip()
        else:
            valore = float(v.text)
        righe.setdefault(riga, {})[colonna] = valore

    # Le celle unite valgono per tutte le righe che coprono
    for unione in radice.iter(f"{_N}mergeCell"):
        inizio, fine = unione.get("ref").split(":")
        r1, col = _posizione(inizio)
        r2, col2 = _posizione(fine)
        if col == col2 and col in righe.get(r1, {}):
            for r in range(r1 + 1, r2 + 1):
                righe.setdefault(r, {}).setdefault(col, righe[r1][col])
    return f"{anno}-{mese:02d}", righe


def _cerca(righe: dict, inizio: str, da: int = 0) -> int:
    """Prima riga dopo `da` che ha in colonna B un testo che inizia così."""
    for n in sorted(righe):
        b = righe[n].get("B")
        if n > da and isinstance(b, str) and b.lower().startswith(inizio.lower()):
            return n
    raise FormatoInatteso(f"riga non trovata: {inizio}")


def _colonne(righe: dict, prima_di: int, simbolo: str) -> dict[str, str]:
    """Colonne delle componenti e dei totali, dalle intestazioni del blocco."""
    for n in range(prima_di - 1, 1, -1):
        riga = righe.get(n, {})
        if simbolo not in riga.values():
            continue
        colonne = {v.rstrip("*"): c for c, v in riga.items() if isinstance(v, str)}
        for c, v in righe.get(n - 1, {}).items():
            if str(v).startswith("Tariffa per"):
                colonne["rete"] = c
            elif str(v).startswith("Oneri"):
                colonne["oneri"] = c
        if "rete" in colonne and "oneri" in colonne:
            return colonne
    raise FormatoInatteso(f"intestazioni non trovate ({simbolo})")


def _num(riga: dict, colonna: str) -> float:
    valore = riga.get(colonna)
    if isinstance(valore, float):
        return valore
    if valore in (None, "-"):
        return 0.0
    raise FormatoInatteso(f"valore non numerico: {valore!r}")


def _totale(riga: dict, colonne: dict, chiave: str) -> float:
    if colonne[chiave] not in riga:
        raise FormatoInatteso(f"manca il totale {chiave}")
    return _num(riga, colonne[chiave])


@dataclass(frozen=True)
class Luce:
    mese: str
    cdispd: float          # €/kWh
    rete_energia: float    # €/kWh
    oneri_energia: float   # €/kWh
    fissa_anno: float      # €/anno
    potenza_kw_anno: float # €/kW/anno
    componenti: dict

    @property
    def variabile(self) -> float:
        return self.cdispd + self.rete_energia + self.oneri_energia


def leggi_luce(dati: bytes, residente: bool = True) -> Luce:
    mese, righe = _foglio_recente(dati)
    inizio = _cerca(righe, "ABITAZIONI DI RESIDENZ" if residente else "ABITAZIONI DIVERSE")
    r_energia = _cerca(righe, "Quota energia", inizio)
    energia = righe[r_energia]
    fissa = righe[_cerca(righe, "Quota fissa", r_energia)]
    potenza = righe[_cerca(righe, "Quota potenza", r_energia)]
    col = _colonne(righe, r_energia, "σ1")
    if not isinstance(energia.get(col.get("dispacciamento")), float):
        raise FormatoInatteso("CdispD non trovato")
    nomi = ("σ3", "UC3", "UC6", "ASOS", "ARIM")
    return Luce(
        mese=mese,
        cdispd=energia[col["dispacciamento"]],
        rete_energia=_totale(energia, col, "rete"),
        oneri_energia=_totale(energia, col, "oneri"),
        fissa_anno=_totale(fissa, col, "rete") + _totale(fissa, col, "oneri"),
        potenza_kw_anno=_totale(potenza, col, "rete") + _totale(potenza, col, "oneri"),
        componenti={k: _num(energia, col[k]) for k in nomi if k in col},
    )


@dataclass(frozen=True)
class Gas:
    mese: str
    fissa_anno: float      # €/anno
    scaglioni: dict        # limite superiore -> (rete, oneri) €/Smc

    def scaglione(self, consumo: float) -> tuple[int, float, float]:
        """(limite, rete, oneri) del prossimo Smc.

        `consumo` è quello progressivo dal 1° gennaio, non quello annuo.
        """
        limite = next((s for s in self.scaglioni if consumo < s), max(self.scaglioni))
        return (limite, *self.scaglioni[limite])


def leggi_gas(dati: bytes, ambito: str, classe: str = CLASSI[0]) -> Gas:
    mese, righe = _foglio_recente(dati)
    r_energia = _cerca(righe, "Quota energia", _cerca(righe, AMBITI[ambito]))
    col = _colonne(righe, r_energia, "τ1")
    scaglioni = {}
    for i, limite in enumerate(SCAGLIONI, start=1):
        riga = righe.get(r_energia + i, {})
        scaglioni[limite] = (_totale(riga, col, "rete"), _totale(riga, col, "oneri"))
    r_fissa = _cerca(righe, "Quota fissa", r_energia)
    fissa = righe.get(r_fissa + 1 + CLASSI.index(classe), {})
    # Per le classi oltre G6 gli oneri fissi sono in una cella unita con la prima
    oneri_fissi = _num(fissa, col["oneri"]) if col["oneri"] in fissa \
        else _num(righe.get(r_fissa + 1, {}), col["oneri"])
    return Gas(
        mese=mese,
        fissa_anno=_totale(fissa, col, "rete") + oneri_fissi,
        scaglioni=scaglioni,
    )


# Intervalli plausibili: fuori da qui il file è stato letto dalla colonna sbagliata
_LIMITI = {
    "cdispd": (0.001, 0.2), "rete_energia": (0.0, 0.2), "oneri_energia": (0.0, 0.2),
    "fissa_anno": (0.0, 500.0), "potenza_kw_anno": (1.0, 200.0),
}


def controlla(dati: Luce | Gas) -> None:
    """Scarta valori impossibili, piuttosto che mostrarli."""
    if isinstance(dati, Luce):
        for nome, (minimo, massimo) in _LIMITI.items():
            if not minimo <= getattr(dati, nome) <= massimo:
                raise FormatoInatteso(f"{nome} fuori scala: {getattr(dati, nome)}")
        return
    if not -100 <= dati.fissa_anno <= 3000:
        raise FormatoInatteso(f"quota fissa gas fuori scala: {dati.fissa_anno}")
    for limite, (rete, oneri) in dati.scaglioni.items():
        if not (0.01 <= rete <= 1.0 and -0.5 <= oneri <= 0.5):
            raise FormatoInatteso(f"scaglione {limite} fuori scala: {rete}, {oneri}")


def da_dizionario(tipo: str, d: dict) -> Luce | Gas:
    """Ricrea i dati salvati su disco (in JSON le chiavi diventano testo)."""
    if tipo == "luce":
        return Luce(**d)
    return Gas(**{**d, "scaglioni": {int(k): tuple(v) for k, v in d["scaglioni"].items()}})
