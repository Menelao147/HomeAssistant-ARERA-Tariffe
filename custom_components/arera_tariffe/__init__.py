"""ARERA Tariffe: corrispettivi di luce e gas pubblicati da ARERA."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import CONF_GAS, CONF_LUCE
from .coordinator import AreraCoordinator

PLATFORMS = [Platform.SENSOR]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    coordinatori = {}
    for tipo, chiave in (("luce", CONF_LUCE), ("gas", CONF_GAS)):
        if entry.data[chiave]:
            coordinatori[tipo] = AreraCoordinator(hass, entry, tipo)
            await coordinatori[tipo].async_config_entry_first_refresh()
    entry.runtime_data = coordinatori
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
