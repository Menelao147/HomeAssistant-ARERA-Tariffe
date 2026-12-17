# ARERA Tariffe

Integrazione **non ufficiale** per Home Assistant: legge i corrispettivi di luce e gas per i clienti domestici del mercato libero, pubblicati da ARERA ([luce](https://www.arera.it/consumatori/valori-rete-oneri-domestici-ee), [gas](https://www.arera.it/consumatori/valori-rete-oneri-domestici-gas)). Non è affiliata ad ARERA.

## Cosa crea

| Luce | Gas |
|---|---|
| CdispD, rete e oneri (€/kWh) | Rete e oneri dello scaglione in corso (€/Smc) |
| Quota fissa e quota potenza (€/mese) | Quota fissa (€/mese) |
| **Prezzo finito** (€/kWh) e fisso finito mensile | **Prezzo finito** (€/m³) e fisso finito mensile |
| Mese di riferimento | Consumo dal 1° gennaio, mese di riferimento |

## Installazione e configurazione

In HACS: *Repository personalizzati* → questo repository, categoria *Integrazione*. Oppure copia `custom_components/arera_tariffe` in `config/custom_components/`. Riavvia e aggiungi **ARERA Tariffe**.

La configurazione è a passi: forniture (luce, gas o entrambe), poi solo i campi che servono. I prezzi del venditore si scrivono a mano o si prendono da entità; con [Octopus Energy Italy](https://github.com/samuelebistoletti/HomeAssistant-OctopusEnergyIT) i campi sono già compilati. Tutto si cambia con *Riconfigura*.

### Gas: scaglioni

Accise, rete e IVA del gas dipendono da quanto si è consumato **dal 1° gennaio**. Indica il sensore con la lettura totale del contatore e, la prima volta, la lettura al 31/12: poi l'integrazione fa da sola. Se il sensore ha l'attributo `recorded_at`, conta la data della lettura.

## Limiti

- Accisa luce: l'esenzione dei residenti fino a 3 kW non è calcolata (correggi l'accisa a mano se serve).
- Addizionali regionali: valori da fonti non ufficiali ([Italiangas](https://www.italiangas.it/informazioni-utili/aliquote-delle-imposte/), [luce-gas.it](https://luce-gas.it/guida/bolletta/gas/imposte)); alcune regioni variano per zona, correggili in configurazione.
- Sconti, adeguamento PCS e fasce orarie non sono considerati.

## Se ARERA cambia i file

Restano gli ultimi valori buoni, anche dopo un riavvio, e compare un avviso in *Riparazioni* con il link per aprire una segnalazione. Un controllo automatico su GitHub legge ogni giorno i file veri e apre una issue se non ci riesce.

## Prove

```bash
python3 -m unittest discover tests
pytest tests_ha   # richiede pytest-homeassistant-custom-component
```
