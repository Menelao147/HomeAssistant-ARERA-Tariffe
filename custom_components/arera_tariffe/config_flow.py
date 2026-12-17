"""Configurazione dall'interfaccia."""

from __future__ import annotations

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.helpers import selector

from .arera import AMBITI, CLASSI, SCAGLIONI
from .const import (CONF_AMBITO, CONF_CLASSE, CONF_ENTITA_GAS, CONF_GAS, CONF_LUCE,
                    CONF_POTENZA, CONF_RESIDENTE, CONF_SCAGLIONE, DOMAIN)

_PREDEFINITI = {
    CONF_LUCE: True, CONF_RESIDENTE: True, CONF_POTENZA: 3.0,
    CONF_GAS: False, CONF_AMBITO: "nord_orientale", CONF_SCAGLIONE: "480",
    CONF_CLASSE: CLASSI[0],
}


def _numero(minimo, massimo, passo, unita):
    return selector.NumberSelector(selector.NumberSelectorConfig(
        min=minimo, max=massimo, step=passo, unit_of_measurement=unita,
        mode=selector.NumberSelectorMode.BOX))


def _elenco(chiave, opzioni):
    return selector.SelectSelector(selector.SelectSelectorConfig(
        options=list(opzioni), translation_key=chiave))


def _schema(valori):
    campi = {
        CONF_LUCE: selector.BooleanSelector(),
        CONF_RESIDENTE: selector.BooleanSelector(),
        CONF_POTENZA: _numero(1, 30, 0.5, "kW"),
        CONF_GAS: selector.BooleanSelector(),
        CONF_AMBITO: _elenco(CONF_AMBITO, AMBITI),
        CONF_SCAGLIONE: _elenco(CONF_SCAGLIONE, map(str, SCAGLIONI)),
        CONF_CLASSE: _elenco(CONF_CLASSE, CLASSI),
    }
    schema = {vol.Required(k, default=valori.get(k, _PREDEFINITI[k])): v
              for k, v in campi.items()}
    # Facoltativo: sensore con gli Smc consumati dal 1° gennaio
    suggerito = {"suggested_value": valori.get(CONF_ENTITA_GAS)}
    schema[vol.Optional(CONF_ENTITA_GAS, description=suggerito)] = (
        selector.EntitySelector(selector.EntitySelectorConfig(domain="sensor")))
    return vol.Schema(schema)


class AreraConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1

    async def async_step_user(self, user_input=None) -> ConfigFlowResult:
        errori = {}
        if user_input is not None:
            if user_input[CONF_LUCE] or user_input[CONF_GAS]:
                return self.async_create_entry(title="ARERA Tariffe", data=user_input)
            errori["base"] = "nessuna_fornitura"
        return self.async_show_form(
            step_id="user", errors=errori,
            data_schema=_schema(user_input or _PREDEFINITI))

    async def async_step_reconfigure(self, user_input=None) -> ConfigFlowResult:
        voce = self._get_reconfigure_entry()
        errori = {}
        if user_input is not None:
            if user_input[CONF_LUCE] or user_input[CONF_GAS]:
                return self.async_update_reload_and_abort(voce, data=user_input)
            errori["base"] = "nessuna_fornitura"
        return self.async_show_form(
            step_id="reconfigure", errors=errori,
            data_schema=_schema(user_input or voce.data))
