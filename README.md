<p align="center">
  <img src="custom_components/arera_tariffe/brand/icon@2x.png" width="256" alt="ARERA Tariffe">
</p>

<h1 align="center">ARERA Tariffe per Home Assistant</h1>

<p align="center">Quanto costa davvero un kWh di luce e un metro cubo di gas, aggiornato da solo.</p>

<p align="center">
  <a href="https://my.home-assistant.io/redirect/marketplace_repository/?owner=Menelao147&repository=HomeAssistant-ARERA-Tariffe&category=integration"><img src="https://my.home-assistant.io/badges/marketplace_repository.svg" alt="Apri il repository nel Marketplace di Home Assistant"></a>
</p>

> **Integrazione non ufficiale.** Non è realizzata, approvata o sostenuta da ARERA (Autorità di Regolazione per Energia Reti e Ambiente), e non è affiliata in alcun modo all'Autorità né ai fornitori citati. Usa solo dati che ARERA pubblica sul proprio sito.

> **I calcoli sono una stima.** Le letture di gas e corrente spesso arrivano in ritardo (per il gas anche una volta al mese), e alcune voci non sono considerate (vedi [Limiti](#limiti)). Fa fede la bolletta.

Il prezzo del fornitore è solo una parte della bolletta. Il resto (rete, oneri, accise, addizionali, IVA) cambia nel tempo. Questa integrazione legge i corrispettivi pubblicati da [ARERA](https://www.arera.it/) e li somma al tuo prezzo, pronto per la dashboard **Energia**.

Per i **clienti domestici del mercato libero**.

## Installazione

Serve Home Assistant **2026.3** o successivo.

### 1. Scarica l'integrazione

**Home Assistant 2026.11 o successivo (Marketplace):** premi il pulsante qui sopra. In alternativa: *Impostazioni → Marketplace → Aggiungi da link* (*Add from link*), incolla `Menelao147/HomeAssistant-ARERA-Tariffe`, apri il repository e installalo. La prima volta il Marketplace chiede di collegare un account GitHub.

**Versioni precedenti (HACS):** *HACS → ⋮ → Repository personalizzati*, incolla l'indirizzo di questo repository, tipo *Integrazione*, poi scarica.

**A mano:** copia `custom_components/arera_tariffe` nella cartella `config/custom_components/`.

### 2. Riavvia Home Assistant

### 3. Aggiungi l'integrazione

[![Aggiungi ARERA Tariffe](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=arera_tariffe)

Oppure *Impostazioni → Dispositivi e servizi → Aggiungi integrazione → ARERA Tariffe*.

## Configurazione

La configurazione è a passi e mostra solo quello che serve.

| Passo | Cosa scegli |
|---|---|
| **Forniture** | Luce, gas o entrambe; prezzi del fornitore **scritti a mano** o presi da **entità** |
| **Luce** | Residenza, potenza impegnata, prezzo e quota fissa del fornitore |
| **Gas** | Regione, classe del contatore, prezzo e quota fissa, contatore |
| **Imposte** | Solo se vuoi correggere quelle della tua regione |

Il prezzo del fornitore è la voce "materia energia" (o "materia gas") del contratto, senza IVA. Se hai [Octopus Energy Italy](https://github.com/samuelebistoletti/HomeAssistant-OctopusEnergyIT), viene rilevata e i prezzi si collegano da soli. Dopo un aggiornamento ricarica la pagina del browser (Ctrl+F5) per vedere i testi nuovi.

**Per cambiare una scelta dopo l'installazione** (potenza, regione, prezzi, contatore): *Impostazioni → Dispositivi e servizi → ARERA Tariffe*, menu **⋮** accanto alla voce, **Riconfigura**. Il modulo si riapre con i valori attuali.

## Cosa ottieni

| Luce | Gas |
|---|---|
| **Prezzo finito** (€/kWh) | **Prezzo finito** (€/m³) |
| **Fisso finito** mensile | **Fisso finito** mensile |
| CdispD, rete e oneri | Rete e oneri dello scaglione in corso |
| Quota fissa e quota potenza | Quota fissa |
| Consumo del mese (solo con l'esenzione) | Consumo dal 1° gennaio |
| Mese di riferimento | Mese di riferimento |

I due **Prezzo finito** comprendono accise, addizionali e IVA. Gli altri valori sono senza IVA, come li pubblica ARERA.

## Dashboard Energia

Scegli *Usa un'entità con il prezzo attuale* e seleziona il **Prezzo finito**. È più preciso di un prezzo fisso scritto a mano, perché segue le tariffe, ma **resta una stima**.

**Come calcola Home Assistant.** Ogni volta che il sensore dei consumi si aggiorna, moltiplica l'aumento per il prezzo di **quel momento** e lo somma al totale.

- **Il passato non viene ricalcolato:** un prezzo nuovo vale solo per i consumi registrati da lì in poi.
- **Conta quando il dato arriva, non quando hai consumato.** Se le letture sono in ritardo, i consumi di fine mese possono essere pagati col prezzo del mese dopo.
- **Gas con una lettura al mese:** tutto il mese compare in un solo giorno, al prezzo di quel giorno, anche se nel frattempo è cambiato lo scaglione o l'anno.
- **Le quote fisse non sono comprese:** le trovi a parte nei sensori **Fisso finito** mensile.

Un misuratore in tempo reale riduce gli errori dovuti al ritardo. La bolletta resta il riferimento.

### Luce: esenzione dall'accisa fino a 3 kW

Chi ha la fornitura nella casa di residenza, con potenza fino a 3 kW, non paga l'accisa su una parte dei consumi:

| Potenza | Senza accisa | L'esenzione si riduce oltre | Si azzera a |
|---|---|---|---|
| fino a 1,5 kW | primi 150 kWh al mese | 150 kWh | 300 kWh |
| fino a 3 kW | primi 150 kWh al mese | 220 kWh | 370 kWh |

Per calcolarla, indica il sensore dell'energia prelevata dalla rete (kWh). L'integrazione legge il consumo del mese dalle statistiche di Home Assistant e il prezzo finito segue le soglie, aggiornandosi ogni ora. Meglio un misuratore in tempo reale: con letture giornaliere il passaggio da un mese all'altro è approssimato.

### Gas: scaglioni

Accise, rete e IVA del gas dipendono da quanto hai consumato **dal 1° gennaio**. Indica il sensore con la lettura totale del contatore e, solo la prima volta, la lettura al 31/12. Se il sensore ha l'attributo `recorded_at`, vale la data della lettura. Senza contatore si usa lo scaglione che scegli tu.

## Limiti

- **PCS** (potere calorifico del gas): cambia ogni mese e il piccolo adeguamento che ne deriva non è calcolato.
- **Addizionali regionali**: valori da fonti non ufficiali ([Italiangas](https://www.italiangas.it/informazioni-utili/aliquote-delle-imposte/), [luce-gas.it](https://luce-gas.it/guida/bolletta/gas/imposte)). Alcune regioni variano per zona: correggili in configurazione.
- Sconti, bonus, canone RAI e fasce orarie non sono considerati.
- La bolletta resta il riferimento: confronta i primi mesi.

## Se ARERA cambia i file

Restano gli ultimi valori buoni, anche dopo un riavvio, e compare un avviso in **Riparazioni** con il link per segnalarlo. Allega la diagnostica (*Dispositivi e servizi → ARERA Tariffe → Scarica diagnostica*): prezzi ed entità sono oscurati. Un controllo automatico legge ogni giorno i file veri.

## Versioni

`ANNO.SETTIMANA.PROGRESSIVO`, con una quarta cifra per le correzioni: `2026.51.1` è la prima release della settimana 51 del 2026, `2026.51.1.1` una sua correzione. Cosa cambia è scritto nelle note di ogni [release](https://github.com/Menelao147/HomeAssistant-ARERA-Tariffe/releases).

Per contribuire vedi [CONTRIBUTING](CONTRIBUTING.md).

Licenza [MIT](LICENSE).
