"""Prove del lettore con un file costruito qui (valori inventati)."""

import importlib.util
import io
import sys
import unittest
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

_percorso = Path(__file__).parents[1] / "custom_components/arera_tariffe/arera.py"
_spec = importlib.util.spec_from_file_location("arera", _percorso)
arera = importlib.util.module_from_spec(_spec)
sys.modules["arera"] = arera
_spec.loader.exec_module(arera)

_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
_REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def _xlsx(fogli):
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


def _foglio_luce(cdispd):
    return {
        "B10": "ABITAZIONI DI RESIDENZE ANAGRAFICHE",
        "I11": "Tariffa per l'uso della rete elettrica", "L11": "Oneri generali di sistema",
        "C12": "dispacciamento", "D12": "σ1", "F12": "σ3", "J12": "ASOS",
        "B14": "Quota energia (euro/kWh)", "C14": cdispd, "F14": 0.01,
        "I14": 0.02, "J14": 0.03, "L14": 0.03,
        "B15": "Quota fissa (euro/anno)", "D15": 24, "I15": 24, "L15": 0,
        "B16": "Quota potenza (euro/kW/anno)", "I16": 12, "L16": 0,
    }


class TestArera(unittest.TestCase):
    def test_luce_mese_piu_recente(self):
        dati = _xlsx({"ottobre 2026": _foglio_luce(0.5), "gennaio 2027": _foglio_luce(0.1)})
        luce = arera.leggi_luce(dati)
        self.assertEqual(luce.mese, "2027-01")
        self.assertEqual(luce.cdispd, 0.1)
        self.assertAlmostEqual(luce.variabile, 0.15)
        self.assertEqual((luce.fissa_anno, luce.potenza_kw_anno), (24, 12))

    def test_gas_scaglione(self):
        foglio = {
            "B9": "Lombardia", "K10": "Tariffa per l'uso della rete", "O10": "Oneri generali",
            "C11": "τ1", "B12": "Quota energia (euro/Smc)",
            "B19": "Quota fissa (euro/anno)", "C20": 60, "K20": 60, "O20": -12, "K21": 500,
        }
        for i in range(6):
            foglio[f"K{13 + i}"] = 0.2 + i / 100
            foglio[f"O{13 + i}"] = 0.05
        gas = arera.leggi_gas(_xlsx({"marzo 2027": foglio}), "nord_orientale")
        # Scaglione in base ai consumi dal 1° gennaio: ai limiti si passa al successivo
        for consumo, limite in ((0, 120), (119, 120), (120, 480), (400, 480),
                                (480, 1560), (10**6, 200000)):
            self.assertEqual(gas.scaglione(consumo)[0], limite, consumo)
        self.assertAlmostEqual(sum(gas.scaglione(400)[1:]), 0.26)
        self.assertEqual(gas.fissa_anno, 48)
        self.assertEqual(len(gas.scaglioni), 6)

    def test_link_piu_recente(self):
        html = ('<a href="/x/Corrispettivi_libero_gas_domestico_2026.xlsx">'
                '<a href="/x/Corrispettivi_libero_gas_domestico_2027.xlsx">')
        self.assertEqual(arera.trova_link("gas", html),
                         "https://www.arera.it/x/Corrispettivi_libero_gas_domestico_2027.xlsx")

    def test_formato_inatteso(self):
        with self.assertRaises(arera.FormatoInatteso):
            arera.leggi_luce(_xlsx({"Note": {"B1": "x"}}))


if __name__ == "__main__":
    unittest.main()
