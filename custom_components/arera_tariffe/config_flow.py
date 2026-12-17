"""Configurazione a passi."""

from __future__ import annotations

import voluptuous as vol

from homeassistant.config_entries import SOURCE_RECONFIGURE, ConfigFlow, ConfigFlowResult
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import selector
from homeassistant.util import dt as dt_util

from .arera import CLASSI, SCAGLIONI
from .const import (CONF_ACCISA_LUCE, CONF_ADDIZIONALI, CONF_ANNO_LETTURA, CONF_CLASSE,
                    CONF_CONTATORE, CONF_CONTATORE_LUCE, CONF_CORREGGI, CONF_GAS, CONF_LETTURA, CONF_LUCE,
                    CONF_MEZZOGIORNO, CONF_ORIGINE, CONF_POTENZA, CONF_REGIONE,
                    CONF_RESIDENTE, CONF_SCAGLIONE, DOMAIN, chiave)
from .imposte import ACCISA_LUCE, REGIONI

# Fine dell'identificativo dei sensori di Octopus Energy Italy -> campo
_OCTOPUS = {
    "_electricity_price": "prezzo_luce_entita",
    "_electricity_standing_charge": "fisso_luce_entita",
    "_gas_price": "prezzo_gas_entita",
    "_gas_standing_charge": "fisso_gas_entita",
    "_gas_last_reading": CONF_CONTATORE,
    "_electricity_last_reading": CONF_CONTATORE_LUCE,
}


def _numero(minimo, massimo, unita, passo="any"):
    return selector.NumberSelector(selector.NumberSelectorConfig(
        min=minimo, max=massimo, step=passo, unit_of_measurement=unita,
        mode=selector.NumberSelectorMode.BOX))


def _elenco(chiave_testi, opzioni):
    return selector.SelectSelector(selector.SelectSelectorConfig(
        options=list(opzioni), translation_key=chiave_testi,
        mode=selector.SelectSelectorMode.DROPDOWN))


def _sensore():
    return selector.EntitySelector(selector.EntitySelectorConfig(
        domain=["sensor", "input_number", "number"]))


class AreraConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 2

    def __init__(self) -> None:
        self._dati: dict = {}
        self._octopus: dict = {}

    async def async_step_reconfigure(self, user_input=None) -> ConfigFlowResult:
        self._dati = dict(self._get_reconfigure_entry().data)
        return await self.async_step_user()

    def _cerca_octopus(self) -> dict:
        trovati = {}
        for voce in er.async_get(self.hass).entities.values():
            if voce.platform == "octopus_energy_it" and not voce.disabled:
                for fine, campo in _OCTOPUS.items():
                    if voce.unique_id.endswith(fine):
                        trovati.setdefault(campo, voce.entity_id)
        return trovati

    def _form(self, passo, richiesti, facoltativi=None, errori=None, extra=None):
        """richiesti: {campo: (selettore, predefinito)}; facoltativi: {campo: selettore}."""
        schema = {vol.Required(k, default=self._dati.get(k, d)): s
                  for k, (s, d) in richiesti.items()}
        for k, s in (facoltativi or {}).items():
            valore = self._dati.get(k, self._octopus.get(k))
            schema[vol.Optional(k, description={"suggested_value": valore})] = s
        return self.async_show_form(step_id=passo, data_schema=vol.Schema(schema),
                                    errors=errori or {},
                                    description_placeholders=extra)

    def _salva(self, campi, user_input) -> None:
        """I campi facoltativi svuotati devono sparire."""
        for campo in campi:
            self._dati.pop(campo, None)
        self._dati.update(user_input)

    async def async_step_user(self, user_input=None) -> ConfigFlowResult:
        self._octopus = self._cerca_octopus()
        errori = {}
        if user_input is not None:
            self._dati.update(user_input)
            if user_input[CONF_LUCE]:
                return await self.async_step_luce()
            if user_input[CONF_GAS]:
                return await self.async_step_gas()
            errori["base"] = "nessuna_fornitura"
        return self._form("user", {
            CONF_LUCE: (selector.BooleanSelector(), True),
            CONF_GAS: (selector.BooleanSelector(), False),
            CONF_ORIGINE: (_elenco(CONF_ORIGINE, ("entita", "manuale")),
                           "entita" if self._octopus else "manuale"),
        }, errori=errori,
            extra={"octopus": "✅ Octopus Energy Italy" if self._octopus else "-"})

    def _campi_prezzo(self, tipo) -> dict:
        if self._dati[CONF_ORIGINE] == "entita":
            return {chiave("prezzo", tipo, "entita"): _sensore(),
                    chiave("fisso", tipo, "entita"): _sensore()}
        unita = "€/kWh" if tipo == "luce" else "€/Smc"
        return {chiave("prezzo", tipo, "numero"): _numero(0, 10, unita),
                chiave("fisso", tipo, "numero"): _numero(0, 1000, "€/mese")}

    async def async_step_luce(self, user_input=None) -> ConfigFlowResult:
        campi = [chiave(v, "luce", o) for v in ("prezzo", "fisso")
                 for o in ("entita", "numero")]
        if user_input is not None and CONF_RESIDENTE in user_input:
            self._salva([*campi, CONF_CONTATORE_LUCE], user_input)
            if self._dati[CONF_GAS]:
                return await self.async_step_gas()
            return self._fine()
        return self._form("luce", {
            CONF_RESIDENTE: (selector.BooleanSelector(), True),
            CONF_POTENZA: (_numero(1, 30, "kW", 0.5), 3.0),
            CONF_ACCISA_LUCE: (_numero(0, 1, "€/kWh"), ACCISA_LUCE),
        }, {CONF_CONTATORE_LUCE: _sensore(), **self._campi_prezzo("luce")})

    async def async_step_gas(self, user_input=None) -> ConfigFlowResult:
        campi = [chiave(v, "gas", o) for v in ("prezzo", "fisso")
                 for o in ("entita", "numero")] + [CONF_CONTATORE, CONF_LETTURA]
        anno = dt_util.now().year - 1
        if user_input is not None and CONF_REGIONE in user_input:
            vecchia = self._dati.get(CONF_LETTURA)
            vecchio_anno = self._dati.pop(CONF_ANNO_LETTURA, None)
            self._salva(campi, user_input)
            nuova = self._dati.get(CONF_LETTURA)
            if nuova is not None:
                # Se la lettura non cambia resta riferita al suo anno
                self._dati[CONF_ANNO_LETTURA] = (
                    vecchio_anno if nuova == vecchia and vecchio_anno else anno)
            if user_input[CONF_CORREGGI]:
                return await self.async_step_imposte()
            for campo in (CONF_MEZZOGIORNO, *CONF_ADDIZIONALI):
                self._dati.pop(campo, None)
            return self._fine()
        facoltativi = {CONF_CONTATORE: _sensore(),
                       CONF_LETTURA: _numero(0, 9_999_999, "m³"),
                       **self._campi_prezzo("gas")}
        return self._form("gas", {
            CONF_REGIONE: (_elenco(CONF_REGIONE, REGIONI), "lombardia"),
            CONF_CLASSE: (_elenco(CONF_CLASSE, CLASSI), CLASSI[0]),
            CONF_SCAGLIONE: (_elenco(CONF_SCAGLIONE, map(str, SCAGLIONI)), "480"),
            CONF_CORREGGI: (selector.BooleanSelector(), False),
        }, facoltativi, extra={"anno": str(anno)})

    async def async_step_imposte(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None and CONF_MEZZOGIORNO in user_input:
            self._dati.update(user_input)
            return self._fine()
        _, _, sud, addizionali = REGIONI[self._dati[CONF_REGIONE]]
        richiesti = {CONF_MEZZOGIORNO: (selector.BooleanSelector(), sud)}
        for campo, valore in zip(CONF_ADDIZIONALI, addizionali):
            richiesti[campo] = (_numero(0, 1, "€/Smc"), valore)
        return self._form("imposte", richiesti)

    def _fine(self) -> ConfigFlowResult:
        if self.source == SOURCE_RECONFIGURE:
            return self.async_update_reload_and_abort(
                self._get_reconfigure_entry(), data=self._dati)
        return self.async_create_entry(title="ARERA Tariffe", data=self._dati)
