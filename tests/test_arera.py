"""Prove del lettore con un file costruito qui (valori inventati)."""

import importlib.util
import sys
import unittest
from datetime import date
from pathlib import Path

_radice = Path(__file__).parents[1]
sys.path.insert(0, str(_radice / "tests"))
from fabbrica import foglio_gas, foglio_luce as _foglio_luce, xlsx as _xlsx  # noqa: E402


def _carica(nome):
    percorso = _radice / f"custom_components/arera_tariffe/{nome}.py"
    spec = importlib.util.spec_from_file_location(nome, percorso)
    modulo = importlib.util.module_from_spec(spec)
    sys.modules[nome] = modulo
    spec.loader.exec_module(modulo)
    return modulo


arera, imposte, contatore = (_carica(n) for n in ("arera", "imposte", "contatore"))


class TestArera(unittest.TestCase):
    def test_luce_mese_piu_recente(self):
        dati = _xlsx({"ottobre 2026": _foglio_luce(0.5), "gennaio 2027": _foglio_luce(0.1)})
        luce = arera.leggi_luce(dati)
        self.assertEqual(luce.mese, "2027-01")
        self.assertEqual(luce.cdispd, 0.1)
        self.assertAlmostEqual(luce.variabile, 0.15)
        self.assertEqual((luce.fissa_anno, luce.potenza_kw_anno), (24, 12))

    def test_gas_scaglione(self):
        foglio = foglio_gas()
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


    def test_cambio_anno_e_nome(self):
        nomi = arera.candidati("luce", 2027)
        self.assertTrue(nomi[0].endswith("_2027.xlsx") and nomi[1].endswith("_2026.xlsx"))
        nuovo = '<a href="/x/corrispettivi-libero-domestico-gas-2027.xlsx">'
        self.assertTrue(arera.trova_link("gas", nuovo).endswith("gas-2027.xlsx"))

    def test_fuori_scala_e_salvataggio(self):
        luce = arera.leggi_luce(_xlsx({"marzo 2027": _foglio_luce(0.01)}))
        arera.controlla(luce)
        with self.assertRaises(arera.FormatoInatteso):
            arera.controlla(arera.leggi_luce(_xlsx({"marzo 2027": _foglio_luce(23.0)})))
        gas = arera.leggi_gas(_xlsx({"marzo 2027": foglio_gas()}), "nord_orientale")
        arera.controlla(gas)
        import dataclasses, json
        ritorno = json.loads(json.dumps(dataclasses.asdict(gas)))
        self.assertEqual(arera.da_dizionario("gas", ritorno), gas)


class TestContatore(unittest.TestCase):
    def test_anno(self):
        letture = {}
        self.assertIsNone(contatore.consumo(letture, date(2026, 12, 1)))
        contatore.registra(letture, 1000, date(2025, 12, 31))
        contatore.registra(letture, 1400, date(2026, 11, 30))
        self.assertEqual(contatore.consumo(letture, date(2026, 12, 17)), 400)
        # La lettura di dicembre arriva a gennaio: non va nell'anno nuovo
        self.assertEqual(contatore.consumo(letture, date(2027, 1, 5)), None)
        contatore.registra(letture, 1500, date(2026, 12, 31))
        self.assertEqual(contatore.consumo(letture, date(2027, 1, 20)), 0)
        contatore.registra(letture, 1620, date(2027, 1, 31))
        self.assertEqual(contatore.consumo(letture, date(2027, 2, 10)), 120)
        self.assertFalse(contatore.registra(letture, 1, date(2027, 1, 1)))


class TestEsenzione(unittest.TestCase):
    def test_fino_a_1_5_kw(self):
        for consumo, tassati in ((100, 0), (150, 0), (200, 100), (300, 300), (400, 400)):
            self.assertEqual(imposte.kwh_tassati(consumo, 1.5), tassati, consumo)

    def test_fino_a_3_kw(self):
        for consumo, tassati in ((150, 0), (200, 50), (220, 70), (300, 230), (370, 370), (500, 500)):
            self.assertEqual(imposte.kwh_tassati(consumo, 3), tassati, consumo)
        self.assertEqual(imposte.kwh_tassati(100, 4.5), 100)

    def test_somma_dei_prezzi_marginali(self):
        for potenza in (1.5, 3, 4.5):
            for totale in (120, 210, 260, 500):
                somma = sum(imposte.accisa_marginale(c, potenza, 1) for c in range(totale))
                self.assertEqual(somma, imposte.kwh_tassati(totale, potenza))


class TestPrezzi(unittest.TestCase):
    def test_scaglioni_e_iva(self):
        add = imposte.REGIONI["emilia_romagna"][3]
        for limite, accisa, addizionale, iva in ((120, 0.044, 0.022, 1.10),
                                                 (480, 0.175, 0.03099, 1.10),
                                                 (1560, 0.170, 0.03099, 1.22)):
            self.assertAlmostEqual(
                imposte.prezzo_gas(0.3, 0.2, 0.1, limite, False, add),
                (0.6 + accisa + addizionale) * iva)
        self.assertAlmostEqual(imposte.prezzo_luce(0.1, 0.01, 0.02, 0.03),
                               (0.16 + 0.0227) * 1.1)


if __name__ == "__main__":
    unittest.main()
