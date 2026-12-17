"""Configurazione a passi, sensori e protezioni dentro Home Assistant."""

import asyncio
from datetime import timedelta
from unittest.mock import patch

import pytest

from aiohttp import ClientError

from fabbrica import foglio_gas, foglio_luce, xlsx
from homeassistant.components.recorder.models import StatisticMeanType
from homeassistant.data_entry_flow import section
from homeassistant.components.recorder.statistics import async_import_statistics
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.components.recorder.common import (
    async_wait_recording_done)
from pytest_homeassistant_custom_component.common import MockConfigEntry
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import issue_registry as ir

from custom_components.arera_tariffe.coordinator import AreraCoordinator

DOMINIO = "arera_tariffe"
FILE = {"luce": xlsx({"novembre 2026": foglio_luce()}),
        "gas": xlsx({"novembre 2026": foglio_gas()})}


def _finto(contenuti):
    async def _file(self):
        dato = contenuti[self.tipo]
        if isinstance(dato, Exception):
            raise dato
        return dato
    return patch.object(AreraCoordinator, "_file", _file)


async def _passo(hass, esito, dati):
    dati = dict(dati)
    for nome, valore in esito["data_schema"].schema.items():
        if isinstance(valore, section):
            dati[str(nome)] = {str(k): dati.pop(str(k)) for k in valore.schema.schema
                               if str(k) in dati}
    return await hass.config_entries.flow.async_configure(esito["flow_id"], dati)


async def _configura(hass):
    hass.states.async_set("sensor.lettura", "1400", {"recorded_at": "2026-11-30"})
    esito = await hass.config_entries.flow.async_init(DOMINIO, context={"source": "user"})
    esito = await _passo(hass, esito, {"luce": True, "gas": True, "origine_prezzi": "manuale"})
    assert esito["step_id"] == "luce"
    esito = await _passo(hass, esito, {"residente": True, "potenza_kw": 3, "accisa_luce": 0.0227,
                                       "prezzo_luce_numero": 0.1, "fisso_luce_numero": 6})
    assert esito["step_id"] == "gas"
    with patch("homeassistant.util.dt.now") as adesso:
        from datetime import datetime
        adesso.return_value = datetime(2026, 12, 17, 12)
        esito = await _passo(hass, esito, {
            "regione": "lombardia", "classe_contatore": "fino_a_g6", "scaglione": "120",
            "correggi_imposte": False, "contatore_gas": "sensor.lettura",
            "lettura_31_12": 1000, "prezzo_gas_numero": 0.3, "fisso_gas_numero": 7})
        await hass.async_block_till_done()
    assert esito["type"] == "create_entry", esito
    assert esito["data"]["anno_lettura"] == 2025
    return esito["result"]


def _stato(hass, voce, tipo, chiave):
    from homeassistant.helpers import entity_registry as er
    entita = er.async_get(hass).async_get_entity_id(
        "sensor", DOMINIO, f"{voce.entry_id}_{tipo}_{chiave}")
    return hass.states.get(entita) if entita else None


async def test_configurazione_e_prezzi(hass):
    with _finto(FILE):
        voce = await _configura(hass)
    assert float(_stato(hass, voce, "luce", "prezzo_finito").state) == round(
        (0.1 + 0.01 + 0.02 + 0.03 + 0.0227) * 1.1, 6)
    assert _stato(hass, voce, "gas", "mese").state == "2026-11"
    assert _stato(hass, voce, "gas", "prezzo_finito") is not None


async def test_solo_luce_da_entita(hass):
    hass.states.async_set("sensor.prezzo", "0.2", {"unit_of_measurement": "€/kWh"})
    hass.states.async_set("sensor.fisso", "72", {"unit_of_measurement": "€/anno"})
    with _finto(FILE):
        esito = await hass.config_entries.flow.async_init(DOMINIO, context={"source": "user"})
        esito = await _passo(hass, esito, {"luce": True, "gas": False, "origine_prezzi": "entita"})
        esito = await _passo(hass, esito, {
            "residente": True, "potenza_kw": 3, "accisa_luce": 0.0227,
            "prezzo_luce_entita": "sensor.prezzo", "fisso_luce_entita": "sensor.fisso"})
        await hass.async_block_till_done()
        voce = esito["result"]
        assert float(_stato(hass, voce, "luce", "fisso_finito").state) == pytest.approx((6 + 2 + 3) * 1.1)
        hass.states.async_set("sensor.prezzo", "0.3", {"unit_of_measurement": "€/kWh"})
        await hass.async_block_till_done()
    assert float(_stato(hass, voce, "luce", "prezzo_finito").state) == round(
        (0.3 + 0.06 + 0.0227) * 1.1, 6)


async def test_formato_cambiato_e_riavvio(hass):
    with _finto(FILE):
        voce = await _configura(hass)
    # File illeggibile per la luce, rete assente per il gas, poi ricarica
    with _finto({"luce": b"non e un file", "gas": ClientError("giu")}):
        assert await hass.config_entries.async_reload(voce.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
    assert _stato(hass, voce, "luce", "cdispd").state == "0.01"
    assert _stato(hass, voce, "gas", "mese").state == "2026-11"
    assert ir.async_get(hass).async_get_issue(DOMINIO, "formato_luce")
    assert not ir.async_get(hass).async_get_issue(DOMINIO, "formato_gas")


async def test_riconfigurazione(hass):
    with _finto(FILE):
        voce = await _configura(hass)
        esito = await hass.config_entries.flow.async_init(
            DOMINIO, context={"source": "reconfigure", "entry_id": voce.entry_id})
        esito = await _passo(hass, esito, {"luce": False, "gas": True, "origine_prezzi": "manuale"})
        assert esito["step_id"] == "gas"
        esito = await _passo(hass, esito, {
            "regione": "emilia_romagna", "classe_contatore": "fino_a_g6", "scaglione": "480",
            "correggi_imposte": True})
        assert esito["step_id"] == "imposte"
        esito = await _passo(hass, esito, {
            "mezzogiorno": False, "addizionale_1": 0.022, "addizionale_2": 0.03,
            "addizionale_3": 0.03, "addizionale_4": 0.03})
        await hass.async_block_till_done()
    assert esito["reason"] == "reconfigure_successful"
    assert "contatore_gas" not in voce.data and "anno_lettura" not in voce.data


async def test_migrazione_dalla_0_2(hass):
    voce = MockConfigEntry(domain=DOMINIO, version=1, data={
        "luce": True, "residente": True, "potenza_kw": 3, "gas": True,
        "ambito": "nord_orientale", "scaglione": "480", "classe_contatore": "fino_a_g6"})
    voce.add_to_hass(hass)
    with _finto(FILE):
        assert await hass.config_entries.async_setup(voce.entry_id)
        await hass.async_block_till_done()
    assert voce.version == 2 and voce.data["regione"] and "ambito" not in voce.data
    assert _stato(hass, voce, "gas", "totale_variabile") is not None
    assert _stato(hass, voce, "gas", "prezzo_finito") is None


async def test_esenzione_dalle_statistiche(hass):
    """Il consumo del mese viene dalle statistiche vere del registratore."""
    inizio = dt_util.start_of_local_day().replace(day=1)
    ore = [dt_util.as_utc(inizio) + timedelta(hours=h) for h in (0, 1)]
    hass.states.async_set("sensor.energia", "5000", {
        "state_class": "total_increasing", "device_class": "energy",
        "unit_of_measurement": "kWh"})
    async_import_statistics(hass, {
        "has_mean": False, "mean_type": StatisticMeanType.NONE, "has_sum": True,
        "name": None, "source": "recorder", "statistic_id": "sensor.energia",
        "unit_class": "energy", "unit_of_measurement": "kWh",
    }, [{"start": ore[0], "state": 100, "sum": 100},
        {"start": ore[1], "state": 200, "sum": 200}])
    await async_wait_recording_done(hass)
    with _finto(FILE):
        esito = await hass.config_entries.flow.async_init(DOMINIO, context={"source": "user"})
        esito = await _passo(hass, esito, {"luce": True, "gas": False, "origine_prezzi": "manuale"})
        esito = await _passo(hass, esito, {
            "residente": True, "potenza_kw": 3, "accisa_luce": 0.0227,
            "contatore_luce": "sensor.energia", "prezzo_luce_numero": 0.1})
        await hass.async_block_till_done()
    voce = esito["result"]
    assert float(_stato(hass, voce, "luce", "consumo_mese").state) == 200
    prezzo = _stato(hass, voce, "luce", "prezzo_finito")
    assert prezzo.attributes["accisa"] == 0.0227  # fra 150 e 220 kWh: una volta
    assert float(prezzo.state) == round((0.1 + 0.06 + 0.0227) * 1.1, 6)


async def test_ricarica_senza_aspettare_arera(hass):
    with _finto(FILE):
        voce = await _configura(hass)
    fermo = asyncio.Event()

    async def _lento(self):
        await fermo.wait()
        return FILE[self.tipo]

    with patch.object(AreraCoordinator, "_file", _lento):
        async with asyncio.timeout(10):
            assert await hass.config_entries.async_reload(voce.entry_id)
            await hass.async_block_till_done()
        # ARERA non ha ancora risposto, i valori salvati ci sono già
        assert _stato(hass, voce, "luce", "cdispd").state == "0.01"
        assert _stato(hass, voce, "gas", "mese").state == "2026-11"
        fermo.set()
        await hass.async_block_till_done(wait_background_tasks=True)


async def test_prezzi_automatici_da_octopus(hass):
    registro = er.async_get(hass)
    for fine in ("electricity_price", "electricity_standing_charge"):
        registro.async_get_or_create("sensor", "octopus_energy_it", f"octopus_A-1_{fine}",
                                     suggested_object_id=fine)
    with _finto(FILE):
        esito = await hass.config_entries.flow.async_init(DOMINIO, context={"source": "user"})
        esito = await _passo(hass, esito, {"luce": True, "gas": False, "origine_prezzi": "octopus"})
        campi = [str(k) for k in esito["data_schema"].schema]
        assert "prezzi" not in campi  # niente da chiedere
        esito = await _passo(hass, esito, {"residente": True, "potenza_kw": 4.5,
                                           "accisa_luce": 0.0227})
        await hass.async_block_till_done()
    assert esito["data"]["prezzo_luce_entita"] == "sensor.electricity_price"
    assert esito["data"]["fisso_luce_entita"] == "sensor.electricity_standing_charge"
