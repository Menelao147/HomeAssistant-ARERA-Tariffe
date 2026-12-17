"""Sensori di ARERA Tariffe."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (SensorEntity, SensorEntityDescription,
                                             SensorStateClass)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_track_state_change_event
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_ENTITA_GAS, CONF_POTENZA, CONF_SCAGLIONE, DOMAIN


@dataclass(frozen=True, kw_only=True)
class Descrizione(SensorEntityDescription):
    valore: Callable
    attributi: Callable = lambda d, conf: {}
    a_scaglioni: bool = False


def _prezzo(key, unita, valore, **altro):
    return Descrizione(key=key, translation_key=key, native_unit_of_measurement=unita,
                       state_class=SensorStateClass.MEASUREMENT,
                       suggested_display_precision=6, valore=valore, **altro)


def _mensile(key, valore, **altro):
    return Descrizione(key=key, translation_key=key, native_unit_of_measurement="€/mese",
                       state_class=SensorStateClass.MEASUREMENT,
                       suggested_display_precision=2, valore=valore, **altro)


_MESE = Descrizione(key="mese", translation_key="mese", valore=lambda d, c: d.mese)


def _potenza_mese(d, conf):
    return d.potenza_kw_anno * conf[CONF_POTENZA] / 12


SENSORI = {
    "luce": (
        _prezzo("cdispd", "€/kWh", lambda d, c: d.cdispd),
        _prezzo("rete_energia", "€/kWh", lambda d, c: d.rete_energia),
        _prezzo("oneri_energia", "€/kWh", lambda d, c: d.oneri_energia),
        _prezzo("totale_variabile", "€/kWh", lambda d, c: round(d.variabile, 6),
                attributi=lambda d, c: {"componenti": d.componenti}),
        _mensile("quota_fissa", lambda d, c: d.fissa_anno / 12),
        _mensile("quota_potenza", _potenza_mese),
        _mensile("totale_fisso", lambda d, c: d.fissa_anno / 12 + _potenza_mese(d, c)),
        _MESE,
    ),
    # Per queste voci del gas il valore riceve (rete, oneri) dello scaglione in corso
    "gas": (
        _prezzo("rete_energia", "€/Smc", lambda s, c: s[0], a_scaglioni=True),
        _prezzo("oneri_energia", "€/Smc", lambda s, c: s[1], a_scaglioni=True),
        _prezzo("totale_variabile", "€/Smc", lambda s, c: round(s[0] + s[1], 6),
                a_scaglioni=True,
                attributi=lambda d, c: {"scaglioni": {
                    k: round(r + o, 6) for k, (r, o) in d.scaglioni.items()}}),
        _mensile("quota_fissa", lambda d, c: d.fissa_anno / 12),
        _MESE,
    ),
}


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities(
        AreraSensor(coordinatore, descrizione)
        for tipo, coordinatore in entry.runtime_data.items()
        for descrizione in SENSORI[tipo])


class AreraSensor(CoordinatorEntity, SensorEntity):
    _attr_has_entity_name = True
    entity_description: Descrizione

    def __init__(self, coordinator, descrizione: Descrizione) -> None:
        super().__init__(coordinator)
        self.entity_description = descrizione
        voce = coordinator.config_entry.entry_id
        self._attr_unique_id = f"{voce}_{coordinator.tipo}_{descrizione.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{voce}_{coordinator.tipo}")},
            name=f"ARERA {coordinator.tipo}", manufacturer="ARERA",
            entry_type=DeviceEntryType.SERVICE)

    @property
    def available(self) -> bool:
        # Se ARERA non risponde resta l'ultimo valore letto (vedi "mese")
        return self.coordinator.data is not None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        entita = self.coordinator.config_entry.data.get(CONF_ENTITA_GAS)
        if self.entity_description.a_scaglioni and entita:
            @callback
            def aggiorna(evento):
                self.async_write_ha_state()

            self.async_on_remove(async_track_state_change_event(
                self.hass, [entita], aggiorna))

    def _scaglione(self) -> tuple[int, float, float]:
        """Dal sensore dei consumi; se manca o non è leggibile, quello scelto."""
        conf = self.coordinator.config_entry.data
        entita = conf.get(CONF_ENTITA_GAS)
        stato = self.hass.states.get(entita) if entita else None
        try:
            consumo = float(stato.state)
        except (AttributeError, ValueError):
            limite = int(conf.get(CONF_SCAGLIONE, 480))
            return (limite, *self.coordinator.data.scaglioni[limite])
        return self.coordinator.data.scaglione(consumo)

    @property
    def native_value(self):
        dati = self.coordinator.data
        if self.entity_description.a_scaglioni:
            dati = self._scaglione()[1:]
        return self.entity_description.valore(dati, self.coordinator.config_entry.data)

    @property
    def extra_state_attributes(self):
        attributi = {"mese": self.coordinator.data.mese,
                     **self.entity_description.attributi(
                         self.coordinator.data, self.coordinator.config_entry.data)}
        if self.entity_description.a_scaglioni:
            attributi["scaglione_fino_a"] = self._scaglione()[0]
        return attributi
