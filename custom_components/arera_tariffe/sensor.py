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

from .const import (CONF_ACCISA_LUCE, CONF_ADDIZIONALI, CONF_CONTATORE,
                    CONF_CONTATORE_LUCE, CONF_MEZZOGIORNO, CONF_POTENZA, CONF_REGIONE,
                    CONF_RESIDENTE, CONF_SCAGLIONE, DOMAIN, chiave)
from .imposte import (ACCISA_LUCE, IVA_LUCE, REGIONI, accisa_marginale, prezzo_gas,
                      prezzo_luce)


@dataclass(frozen=True, kw_only=True)
class Descrizione(SensorEntityDescription):
    valore: Callable  # riceve il sensore
    attributi: Callable = lambda s: {}
    presente: Callable = lambda conf: True


def _sensore(key, unita, valore, decimali=6, **altro):
    return Descrizione(key=key, translation_key=key, native_unit_of_measurement=unita,
                       state_class=SensorStateClass.MEASUREMENT,
                       suggested_display_precision=decimali, valore=valore, **altro)


def _ha(voce, tipo):
    return lambda conf: any(conf.get(chiave(voce, tipo, o)) is not None
                            for o in ("entita", "numero"))


def _potenza_mese(s):
    return s.dati.potenza_kw_anno * s.conf[CONF_POTENZA] / 12


def _accisa_luce(s):
    """Accisa sul prossimo kWh; piena se non si conoscono i consumi del mese."""
    piena = s.conf.get(CONF_ACCISA_LUCE, ACCISA_LUCE)
    consumo = s.coordinator.consumo_mese
    if consumo is None:
        return piena
    return accisa_marginale(consumo, s.conf[CONF_POTENZA], piena)


def _finito_luce(s):
    materia = s.venditore("prezzo", "luce")
    if materia is None:
        return None
    return round(prezzo_luce(materia, s.dati.cdispd, s.dati.rete_energia,
                             s.dati.oneri_energia, _accisa_luce(s)), 6)


def _fisso_luce(s):
    mese = s.venditore("fisso", "luce")
    if mese is None:
        return None
    return (mese + s.dati.fissa_anno / 12 + _potenza_mese(s)) * (1 + IVA_LUCE)


def _finito_gas(s):
    materia = s.venditore("prezzo", "gas")
    if materia is None:
        return None
    _, _, sud, addizionali = REGIONI[s.conf[CONF_REGIONE]]
    sud = s.conf.get(CONF_MEZZOGIORNO, sud)
    addizionali = [s.conf.get(c, v) for c, v in zip(CONF_ADDIZIONALI, addizionali)]
    limite, rete, oneri = s.scaglione()
    return round(prezzo_gas(materia, rete, oneri, limite, sud, addizionali), 6)


def _fisso_gas(s):
    mese = s.venditore("fisso", "gas")
    # IVA al 22% sulle quote fisse del gas
    return None if mese is None else (mese + s.dati.fissa_anno / 12) * 1.22


def _con_scaglione(s):
    return {"scaglione_fino_a": s.scaglione()[0]}


_MESE = Descrizione(
    key="mese", translation_key="mese", valore=lambda s: s.dati.mese,
    attributi=lambda s: {"errore": s.coordinator.errore})

SENSORI = {
    "luce": (
        _sensore("cdispd", "€/kWh", lambda s: s.dati.cdispd),
        _sensore("rete_energia", "€/kWh", lambda s: s.dati.rete_energia),
        _sensore("oneri_energia", "€/kWh", lambda s: s.dati.oneri_energia),
        _sensore("totale_variabile", "€/kWh", lambda s: round(s.dati.variabile, 6),
                 attributi=lambda s: {"componenti": s.dati.componenti}),
        _sensore("quota_fissa", "€/mese", lambda s: s.dati.fissa_anno / 12, 2),
        _sensore("quota_potenza", "€/mese", _potenza_mese, 2),
        _sensore("totale_fisso", "€/mese",
                 lambda s: s.dati.fissa_anno / 12 + _potenza_mese(s), 2),
        _sensore("prezzo_finito", "€/kWh", _finito_luce, presente=_ha("prezzo", "luce"),
                 attributi=lambda s: {"accisa": round(_accisa_luce(s), 6)}),
        _sensore("consumo_mese", "kWh", lambda s: s.coordinator.consumo_mese, 0,
                 presente=lambda conf: bool(conf.get(CONF_CONTATORE_LUCE))
                 and conf[CONF_RESIDENTE] and conf[CONF_POTENZA] <= 3),
        _sensore("fisso_finito", "€/mese", _fisso_luce, 2, presente=_ha("fisso", "luce")),
        _MESE,
    ),
    "gas": (
        _sensore("rete_energia", "€/Smc", lambda s: s.scaglione()[1],
                 attributi=_con_scaglione),
        _sensore("oneri_energia", "€/Smc", lambda s: s.scaglione()[2],
                 attributi=_con_scaglione),
        _sensore("totale_variabile", "€/Smc", lambda s: round(sum(s.scaglione()[1:]), 6),
                 attributi=lambda s: {**_con_scaglione(s), "scaglioni": {
                     k: round(r + o, 6) for k, (r, o) in s.dati.scaglioni.items()}}),
        _sensore("quota_fissa", "€/mese", lambda s: s.dati.fissa_anno / 12, 2),
        _sensore("consumo_anno", "m³", lambda s: s.coordinator.consumo_anno, 0,
                 presente=lambda conf: bool(conf.get(CONF_CONTATORE))),
        # In €/m³ per la dashboard Energia (1 m³ = 1 Smc a coefficiente 1)
        _sensore("prezzo_finito", "€/m³", _finito_gas, presente=_ha("prezzo", "gas"),
                 attributi=_con_scaglione),
        _sensore("fisso_finito", "€/mese", _fisso_gas, 2, presente=_ha("fisso", "gas")),
        _MESE,
    ),
}


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry,
                            async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities(
        AreraSensor(coordinatore, descrizione)
        for tipo, coordinatore in entry.runtime_data.items()
        for descrizione in SENSORI[tipo] if descrizione.presente(entry.data))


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
    def conf(self):
        return self.coordinator.config_entry.data

    @property
    def dati(self):
        return self.coordinator.data

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        tipo = self.coordinator.tipo
        entita = [e for v in ("prezzo", "fisso")
                  if (e := self.conf.get(chiave(v, tipo, "entita")))]
        if entita and self.entity_description.key.endswith("_finito"):
            @callback
            def aggiorna(evento):
                self.async_write_ha_state()

            self.async_on_remove(
                async_track_state_change_event(self.hass, entita, aggiorna))

    def venditore(self, voce: str, tipo: str) -> float | None:
        """Prezzo di materia, o quota fissa in €/mese, del proprio fornitore."""
        numero = self.conf.get(chiave(voce, tipo, "numero"))
        entita = self.conf.get(chiave(voce, tipo, "entita"))
        if not entita:
            return numero
        stato = self.hass.states.get(entita)
        try:
            valore = float(stato.state)
        except (AttributeError, ValueError):
            return None
        unita = stato.attributes.get("unit_of_measurement", "")
        if voce == "fisso" and "mese" not in unita:
            return valore / 12  # €/anno
        return valore

    def scaglione(self) -> tuple[int, float, float]:
        """Dal contatore; se non si sa il consumo dell'anno, quello scelto."""
        consumo = self.coordinator.consumo_anno
        if consumo is None:
            limite = int(self.conf.get(CONF_SCAGLIONE, 480))
            return (limite, *self.dati.scaglioni[limite])
        return self.dati.scaglione(consumo)

    @property
    def available(self) -> bool:
        # Se ARERA non risponde resta l'ultimo valore buono (vedi "mese")
        return self.coordinator.data is not None

    @property
    def native_value(self):
        return self.entity_description.valore(self)

    @property
    def extra_state_attributes(self):
        return {"mese": self.dati.mese, **self.entity_description.attributi(self)}
