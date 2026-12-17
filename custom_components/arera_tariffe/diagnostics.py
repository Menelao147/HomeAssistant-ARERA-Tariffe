"""Diagnostica da allegare a una issue."""

from __future__ import annotations

from dataclasses import asdict

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_CONTATORE, CONF_CONTATORE_LUCE, CONF_LETTURA, chiave

_RISERVATI = {CONF_CONTATORE, CONF_CONTATORE_LUCE, CONF_LETTURA} | {
    chiave(v, t, o) for v in ("prezzo", "fisso") for t in ("luce", "gas")
    for o in ("entita", "numero")}


async def async_get_config_entry_diagnostics(hass: HomeAssistant, entry: ConfigEntry):
    return {
        "configurazione": async_redact_data(dict(entry.data), _RISERVATI),
        "forniture": {
            tipo: {"errore": c.errore, "dati": asdict(c.data) if c.data else None}
            for tipo, c in entry.runtime_data.items()},
    }
