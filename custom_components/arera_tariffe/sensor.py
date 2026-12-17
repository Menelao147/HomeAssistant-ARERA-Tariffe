"""Sensori di ARERA Tariffe."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from homeassistant.components.sensor import (SensorEntity, SensorEntityDescription,
                                             SensorStateClass)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_POTENZA, DOMAIN


@dataclass(frozen=True, kw_only=True)
class Descrizione(SensorEntityDescription):
    valore: Callable
    attributi: Callable = lambda d, conf: {}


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
    "gas": (
        _prezzo("rete_energia", "€/Smc", lambda d, c: d.rete_energia),
        _prezzo("oneri_energia", "€/Smc", lambda d, c: d.oneri_energia),
        _prezzo("totale_variabile", "€/Smc", lambda d, c: round(d.variabile, 6),
                attributi=lambda d, c: {"scaglioni": d.scaglioni}),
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

    @property
    def native_value(self):
        return self.entity_description.valore(
            self.coordinator.data, self.coordinator.config_entry.data)

    @property
    def extra_state_attributes(self):
        return {"mese": self.coordinator.data.mese,
                **self.entity_description.attributi(
                    self.coordinator.data, self.coordinator.config_entry.data)}
