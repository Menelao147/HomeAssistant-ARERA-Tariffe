"""Gas consumato dal 1° gennaio, partendo dalle letture totali del contatore.

`letture` tiene l'ultima lettura di ogni anno: {"2026": ["2026-11-30", 1400.0]}.
La data è quella della lettura, non quella in cui arriva.
"""

from __future__ import annotations

from datetime import date


def registra(letture: dict, valore: float, giorno: date) -> bool:
    """Aggiunge una lettura; vero se qualcosa è cambiato."""
    anno = str(giorno.year)
    nuova = [giorno.isoformat(), valore]
    if anno in letture and (letture[anno][0] > nuova[0] or letture[anno] == nuova):
        return False
    letture[anno] = nuova
    return True


def consumo(letture: dict, oggi: date) -> float | None:
    """Consumo dell'anno in corso; None se manca la lettura di fine anno."""
    base = letture.get(str(oggi.year - 1))
    if not base or date.fromisoformat(base[0]).month != 12:
        return None
    attuale = letture.get(str(oggi.year))
    return max(attuale[1] - base[1], 0.0) if attuale else 0.0
