"""Costanti di ARERA Tariffe."""

DOMAIN = "arera_tariffe"
ISSUE_URL = ("https://github.com/Menelao147/HomeAssistant-ARERA-Tariffe/issues/new"
             "?template=formato-arera.yml")

CONF_LUCE = "luce"
CONF_GAS = "gas"
CONF_ORIGINE = "origine_prezzi"
CONF_RESIDENTE = "residente"
CONF_POTENZA = "potenza_kw"
CONF_ACCISA_LUCE = "accisa_luce"
CONF_REGIONE = "regione"
CONF_CLASSE = "classe_contatore"
CONF_SCAGLIONE = "scaglione"
CONF_CONTATORE = "contatore_gas"
CONF_CONTATORE_LUCE = "contatore_luce"
CONF_LETTURA = "lettura_31_12"
CONF_ANNO_LETTURA = "anno_lettura"
CONF_CORREGGI = "correggi_imposte"
CONF_MEZZOGIORNO = "mezzogiorno"
CONF_ADDIZIONALI = ("addizionale_1", "addizionale_2", "addizionale_3", "addizionale_4")

# Prezzo di materia e quota fissa del venditore: da entità o scritti a mano
def chiave(voce: str, tipo: str, origine: str) -> str:
    """Es. chiave("prezzo", "gas", "entita") -> "prezzo_gas_entita"."""
    return f"{voce}_{tipo}_{origine}"
