"""ARERA Tariffe: corrispettivi di luce e gas e prezzo finito."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import (CONF_GAS, CONF_LUCE, CONF_ORIGINE, CONF_REGIONE)
from .coordinator import AreraCoordinator
from .imposte import REGIONI

PLATFORMS = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinatori = {}
    for tipo, chiave in (("luce", CONF_LUCE), ("gas", CONF_GAS)):
        if entry.data[chiave]:
            coordinatori[tipo] = AreraCoordinator(hass, entry, tipo)
            await coordinatori[tipo].async_prepara()
    entry.runtime_data = coordinatori
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Dalla versione 1: la regione sostituisce l'ambito del gas."""
    if entry.version == 1:
        dati = dict(entry.data)
        ambito = dati.pop("ambito", "nord_orientale")
        dati.pop("entita_consumo_gas", None)
        dati[CONF_REGIONE] = next(k for k, v in REGIONI.items() if v[1] == ambito)
        dati.setdefault(CONF_ORIGINE, "manuale")
        hass.config_entries.async_update_entry(entry, data=dati, version=2)
    return True
