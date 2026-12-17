"""Accise, addizionali, IVA e prezzo finito per i clienti domestici."""

from __future__ import annotations

# Fonti: italiangas.it e luce-gas.it (dicembre 2026), non ufficiali.
# Regione: (nome, ambito gas, Mezzogiorno, addizionale per scaglione €/Smc)
# Alcune regioni hanno valori diversi per zona climatica o comune: si correggono
# nella configurazione.
_A = 0.030987
REGIONI = {
    "abruzzo": ("Abruzzo", "centro_sud_orientale", True, (0.019, 0.023241, 0.025823, 0.025823)),
    "basilicata": ("Basilicata", "centro_sud_orientale", True, (0.019, 0.025823, 0.025823, 0.025823)),
    "calabria": ("Calabria", "meridionale", True, (0.019, 0.02582, 0.02582, _A)),
    "campania": ("Campania", "centro_sud_occidentale", True, (0.019, _A, _A, _A)),
    "emilia_romagna": ("Emilia-Romagna", "nord_orientale", False, (0.022, 0.03099, 0.03099, 0.03099)),
    "friuli_venezia_giulia": ("Friuli-Venezia Giulia", "nord_orientale", False, (0, 0, 0, 0)),
    "lazio": ("Lazio", "centro_sud_occidentale", False, (0.022, _A, _A, _A)),
    "liguria": ("Liguria", "nord_occidentale", False, (0.022, 0.0258, 0.0258, 0.0258)),
    "lombardia": ("Lombardia", "nord_orientale", False, (0, 0, 0, 0)),
    "marche": ("Marche", "centrale", False, (0.0155, 0.0181, 0.0207, 0.0258)),
    "molise": ("Molise", "centro_sud_orientale", True, (0.019, _A, _A, _A)),
    "piemonte": ("Piemonte", "nord_occidentale", False, (0.022, 0.0258, 0.0258, 0.0258)),
    "puglia": ("Puglia", "centro_sud_orientale", True, (0.019, _A, _A, _A)),
    "sardegna": ("Sardegna", "sardegna", True, (0, 0, 0, 0)),
    "sicilia": ("Sicilia", "meridionale", True, (0, 0, 0, 0)),
    "toscana": ("Toscana", "centrale", False, (0.022, _A, _A, _A)),
    "trentino_alto_adige": ("Trentino-Alto Adige", "nord_orientale", False, (0, 0, 0, 0)),
    "umbria": ("Umbria", "centrale", False, (0.005165, 0.005165, 0.005165, 0.005165)),
    "valle_d_aosta": ("Valle d'Aosta", "nord_occidentale", False, (0, 0, 0, 0)),
    "veneto": ("Veneto", "nord_orientale", False, (0.007747, 0.023241, 0.025823, _A)),
}
# Accisa erariale gas per scaglione; la chiave dice se è Mezzogiorno
ACCISA_GAS = {False: (0.044, 0.175, 0.170, 0.186), True: (0.038, 0.135, 0.120, 0.150)}
ACCISA_LUCE = 0.0227
IVA_LUCE = 0.10


def kwh_tassati(consumo: float, potenza: float) -> float:
    """kWh del mese con accisa, per un residente (art. 52 c.3 lett. e TUA).

    Fino a 3 kW i primi 150 kWh sono esenti. Oltre 150 kWh (potenza fino a
    1,5 kW) o 220 kWh (fino a 3 kW) ogni kWh in più toglie un kWh esente.
    """
    if potenza > 3:
        return consumo
    if consumo <= 150:
        return 0.0
    soglia = 150 if potenza <= 1.5 else 220
    esenti = max(150 - max(consumo - soglia, 0), 0)
    return consumo - esenti


def accisa_marginale(consumo: float, potenza: float, accisa: float) -> float:
    """Accisa sul prossimo kWh: 0, una o due volte l'aliquota.

    Moltiplicata kWh per kWh, la somma del mese è quella della bolletta.
    """
    return (kwh_tassati(consumo + 1, potenza) - kwh_tassati(consumo, potenza)) * accisa


def indice(limite: int) -> int:
    """Posizione dello scaglione nelle tabelle di accisa e addizionale."""
    return {120: 0, 480: 1, 1560: 2}.get(limite, 3)


def iva_gas(limite: int) -> float:
    """10% fino a 480 Smc l'anno, 22% oltre."""
    return 0.10 if limite <= 480 else 0.22


def prezzo_luce(materia, cdispd, rete, oneri, accisa=ACCISA_LUCE) -> float:
    return (materia + cdispd + rete + oneri + accisa) * (1 + IVA_LUCE)


def prezzo_gas(materia, rete, oneri, limite, mezzogiorno, addizionali) -> float:
    i = indice(limite)
    return (materia + rete + oneri + ACCISA_GAS[mezzogiorno][i]
            + addizionali[i]) * (1 + iva_gas(limite))
