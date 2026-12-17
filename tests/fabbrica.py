"""File ARERA finti, con valori inventati."""

import io
import zipfile
from xml.sax.saxutils import escape

_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def xlsx(fogli):
    def cella(rif, v):
        if isinstance(v, str):
            return f'<c r="{rif}" t="str"><v>{escape(v)}</v></c>'
        return f'<c r="{rif}"><v>{v}</v></c>'

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        elenco = "".join(f'<sheet name="{n}" r:id="r{i}"/>' for i, n in enumerate(fogli))
        z.writestr("xl/workbook.xml",
                   f'<workbook xmlns="{_NS}" xmlns:r="{_REL}"><sheets>{elenco}</sheets></workbook>')
        rel = "".join(f'<Relationship Id="r{i}" Target="worksheets/s{i}.xml"/>'
                      for i in range(len(fogli)))
        z.writestr("xl/_rels/workbook.xml.rels", f"<Relationships>{rel}</Relationships>")
        for i, righe in enumerate(fogli.values()):
            dati = "".join(cella(k, v) for k, v in righe.items())
            z.writestr(f"xl/worksheets/s{i}.xml",
                       f'<worksheet xmlns="{_NS}"><sheetData><row>{dati}</row></sheetData></worksheet>')
    return buf.getvalue()


def foglio_luce(cdispd=0.01):
    return {
        "B10": "ABITAZIONI DI RESIDENZE ANAGRAFICHE",
        "I11": "Tariffa per l'uso della rete elettrica", "L11": "Oneri generali di sistema",
        "C12": "dispacciamento", "D12": "σ1", "F12": "σ3", "J12": "ASOS",
        "B14": "Quota energia (euro/kWh)", "C14": cdispd, "F14": 0.01,
        "I14": 0.02, "J14": 0.03, "L14": 0.03,
        "B15": "Quota fissa (euro/anno)", "D15": 24, "I15": 24, "L15": 0,
        "B16": "Quota potenza (euro/kW/anno)", "I16": 12, "L16": 0,
    }


def foglio_gas(blocco="Lombardia"):
    foglio = {
        "B9": blocco, "K10": "Tariffa per l'uso della rete", "O10": "Oneri generali",
        "C11": "τ1", "B12": "Quota energia (euro/Smc)",
        "B19": "Quota fissa (euro/anno)", "C20": 60, "K20": 60, "O20": -12, "K21": 500,
    }
    for i in range(6):
        foglio[f"K{13 + i}"] = round(0.2 + i / 100, 2)
        foglio[f"O{13 + i}"] = 0.05
    return foglio
