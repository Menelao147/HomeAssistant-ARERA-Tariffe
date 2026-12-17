"""Scarica il file ARERA e lo interpreta."""

from __future__ import annotations

import logging
from datetime import timedelta
from functools import partial

from aiohttp import ClientError, ClientTimeout

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from . import arera
from .const import (CONF_AMBITO, CONF_CLASSE, CONF_CONSUMO_GAS, CONF_RESIDENTE,
                    DOMAIN)

_LOGGER = logging.getLogger(__name__)
_MAX_BYTE = 10_000_000


class AreraCoordinator(DataUpdateCoordinator):
    """Un coordinatore per la luce e uno per il gas."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, tipo: str) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry,
                         name=f"{DOMAIN}_{tipo}", update_interval=timedelta(hours=12))
        self.tipo = tipo

    async def _scarica(self, url: str) -> bytes:
        session = async_get_clientsession(self.hass)
        dati = bytearray()
        async with session.get(url, timeout=ClientTimeout(total=60)) as risposta:
            risposta.raise_for_status()
            async for pezzo in risposta.content.iter_chunked(65536):
                dati.extend(pezzo)
                if len(dati) > _MAX_BYTE:
                    raise arera.FormatoInatteso("risposta troppo grande")
        return bytes(dati)

    async def _async_update_data(self):
        conf = self.config_entry.data
        try:
            # Il nome del file contiene l'anno: il link si legge dalla pagina
            pagina = await self._scarica(arera.PAGINE[self.tipo])
            url = arera.trova_link(self.tipo, pagina.decode("utf-8", "replace"))
            dati = await self._scarica(url)
            if self.tipo == "luce":
                leggi = partial(arera.leggi_luce, dati, conf[CONF_RESIDENTE])
            else:
                leggi = partial(arera.leggi_gas, dati, conf[CONF_AMBITO],
                                conf[CONF_CONSUMO_GAS], conf[CONF_CLASSE])
            return await self.hass.async_add_executor_job(leggi)
        except (ClientError, TimeoutError) as errore:
            raise UpdateFailed(f"ARERA non raggiungibile: {errore}") from errore
        except Exception as errore:
            raise UpdateFailed(f"file ARERA non leggibile: {errore!r}") from errore
