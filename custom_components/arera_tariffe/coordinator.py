"""Scarica i file ARERA, tiene l'ultimo valore buono e conta il gas."""

from __future__ import annotations

import logging
from dataclasses import asdict
from datetime import date, timedelta
from functools import partial

from aiohttp import ClientError, ClientTimeout

from homeassistant.components.recorder import get_instance
from homeassistant.components.recorder.statistics import statistics_during_period
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import (async_track_state_change_event,
                                         async_track_time_change)
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from . import arera, contatore
from .const import (CONF_ANNO_LETTURA, CONF_CLASSE, CONF_CONTATORE,
                    CONF_CONTATORE_LUCE, CONF_LETTURA, CONF_POTENZA, CONF_REGIONE,
                    CONF_RESIDENTE, DOMAIN, ISSUE_URL)
from .imposte import REGIONI

_LOGGER = logging.getLogger(__name__)
_MAX_BYTE = 10_000_000
_NORMALE = timedelta(hours=12)
_RIPROVA = timedelta(hours=1)


class AreraCoordinator(DataUpdateCoordinator):
    """Un coordinatore per la luce e uno per il gas, indipendenti."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, tipo: str) -> None:
        super().__init__(hass, _LOGGER, config_entry=entry,
                         name=f"{DOMAIN}_{tipo}", update_interval=_NORMALE)
        self.tipo = tipo
        self.errore: str | None = None
        self.letture: dict = {}
        self.consumo_mese: float | None = None
        self._dati = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.{tipo}")
        self._contatore = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}.contatore")

    @property
    def _scelte(self) -> list:
        """Se cambiano, i dati salvati non valgono più."""
        conf = self.config_entry.data
        if self.tipo == "luce":
            return [conf[CONF_RESIDENTE]]
        return [REGIONI[conf[CONF_REGIONE]][1], conf[CONF_CLASSE]]

    async def async_prepara(self) -> None:
        salvato = await self._dati.async_load()
        if salvato and salvato.get("scelte") == self._scelte:
            self.data = arera.da_dizionario(self.tipo, salvato["dati"])
        if self.tipo == "gas":
            await self._prepara_contatore()
        elif self.esenzione:
            await self._conta_mese()
            self.config_entry.async_on_unload(async_track_time_change(
                self.hass, self._conta_mese, minute=13, second=0))
        if self.data is None:
            await self.async_refresh()
        else:
            # I sensori partono dai dati salvati, senza aspettare ARERA
            self.config_entry.async_create_background_task(
                self.hass, self.async_refresh(), f"{DOMAIN}_{self.tipo}_aggiorna")

    @property
    def esenzione(self) -> bool:
        """Residente fino a 3 kW con un contatore per i consumi del mese."""
        conf = self.config_entry.data
        return (self.tipo == "luce" and conf[CONF_RESIDENTE]
                and conf[CONF_POTENZA] <= 3 and bool(conf.get(CONF_CONTATORE_LUCE)))

    async def _conta_mese(self, adesso=None) -> None:
        """kWh dal primo del mese, dalle statistiche del registratore."""
        entita = self.config_entry.data[CONF_CONTATORE_LUCE]
        consumo = None
        stato = self.hass.states.get(entita)
        if "recorder" in self.hass.config.components:
            inizio = dt_util.start_of_local_day().replace(day=1)
            righe = (await get_instance(self.hass).async_add_executor_job(
                statistics_during_period, self.hass, dt_util.as_utc(inizio), None,
                {entita}, "hour", {"energy": "kWh"}, {"change"})).get(entita)
            if righe:
                consumo = max(sum(r.get("change") or 0 for r in righe), 0.0)
            elif stato and str(stato.attributes.get("state_class", "")).startswith("total"):
                consumo = 0.0  # prima ora del mese
        if consumo != self.consumo_mese:
            self.consumo_mese = consumo
            self.async_update_listeners()

    async def _prepara_contatore(self) -> None:
        conf = self.config_entry.data
        entita = conf.get(CONF_CONTATORE)
        if not entita:
            return
        salvato = await self._contatore.async_load() or {}
        if salvato.get("entita") == entita:
            self.letture = salvato["letture"]
        if conf.get(CONF_LETTURA) is not None:
            contatore.registra(self.letture, conf[CONF_LETTURA],
                               date(conf[CONF_ANNO_LETTURA], 12, 31))

        @callback
        def leggi(evento=None) -> None:
            stato = self.hass.states.get(entita)
            try:
                valore = float(stato.state)
            except (AttributeError, ValueError):
                return
            try:
                giorno = date.fromisoformat(str(stato.attributes["recorded_at"])[:10])
            except (KeyError, ValueError):
                giorno = dt_util.now().date()
            if contatore.registra(self.letture, valore, giorno):
                self._contatore.async_delay_save(
                    lambda: {"entita": entita, "letture": self.letture}, 30)
                self.async_update_listeners()

        leggi()
        self.config_entry.async_on_unload(
            async_track_state_change_event(self.hass, [entita], leggi))

    @property
    def consumo_anno(self) -> float | None:
        return contatore.consumo(self.letture, dt_util.now().date())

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

    async def _file(self) -> bytes:
        """Il link si legge dalla pagina; se non c'è, si prova il nome previsto."""
        try:
            pagina = await self._scarica(arera.PAGINE[self.tipo])
            return await self._scarica(
                arera.trova_link(self.tipo, pagina.decode("utf-8", "replace")))
        except (ClientError, TimeoutError, arera.FormatoInatteso) as errore:
            for url in arera.candidati(self.tipo, dt_util.now().year):
                try:
                    return await self._scarica(url)
                except (ClientError, TimeoutError):
                    continue
            raise errore

    async def _nuovi(self):
        dati = await self._file()
        conf = self.config_entry.data
        if self.tipo == "luce":
            leggi = partial(arera.leggi_luce, dati, conf[CONF_RESIDENTE])
        else:
            leggi = partial(arera.leggi_gas, dati, *self._scelte)
        nuovi = await self.hass.async_add_executor_job(leggi)
        arera.controlla(nuovi)
        if self.data is not None and nuovi.mese < self.data.mese:
            raise arera.FormatoInatteso(f"mese più vecchio di quello noto: {nuovi.mese}")
        return nuovi

    async def _async_update_data(self):
        avviso = f"formato_{self.tipo}"
        try:
            nuovi = await self._nuovi()
        except (ClientError, TimeoutError) as errore:
            return self._tieni(f"ARERA non raggiungibile: {errore!r}")
        except Exception as errore:  # file o pagina cambiati
            ir.async_create_issue(
                self.hass, DOMAIN, avviso, is_fixable=False,
                severity=ir.IssueSeverity.WARNING, translation_key="formato",
                translation_placeholders={"tipo": self.tipo, "errore": str(errore)},
                learn_more_url=ISSUE_URL)
            return self._tieni(f"file ARERA non leggibile: {errore!r}")
        ir.async_delete_issue(self.hass, DOMAIN, avviso)
        self.errore = None
        self.update_interval = _NORMALE
        await self._dati.async_save({"scelte": self._scelte, "dati": asdict(nuovi)})
        return nuovi

    def _tieni(self, errore: str):
        """Resta l'ultimo valore buono, se c'è; si riprova fra un'ora."""
        self.errore = errore
        self.update_interval = _RIPROVA
        if self.data is None:
            raise UpdateFailed(errore)
        _LOGGER.warning("%s: %s. Resta il mese %s", self.tipo, errore, self.data.mese)
        return self.data
