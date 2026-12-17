# ARERA Tariffe

Integrazione **non ufficiale** per Home Assistant: legge i corrispettivi di luce e gas per i clienti domestici del mercato libero, pubblicati da ARERA ([luce](https://www.arera.it/consumatori/valori-rete-oneri-domestici-ee), [gas](https://www.arera.it/consumatori/valori-rete-oneri-domestici-gas)). Non è affiliata ad ARERA.

## Cosa crea

| Luce | Gas |
|---|---|
| CdispD (€/kWh) | |
| Rete e oneri, quota energia (€/kWh) | Rete e oneri, quota energia (€/Smc) |
| Totale variabile (€/kWh) | Totale variabile (€/Smc) |
| Quota fissa, quota potenza, totale fisso (€/mese) | Quota fissa (€/mese) |
| Mese di riferimento | Mese di riferimento |

I file vengono controllati ogni 12 ore. Viene usato il mese più recente pubblicato, che può essere precedente a quello in corso. Se ARERA non risponde resta l'ultimo valore letto.

## Cosa non comprende

Prezzo della materia prima e commercializzazione (li decide il venditore), accise, addizionali e IVA.

Per il gas il valore è quello dello scaglione in cui ricade il consumo annuo indicato; i valori di tutti gli scaglioni sono negli attributi. La voce QT è calcolata da ARERA per un potere calorifico di 0,03852 GJ/Smc.

## Installazione

In HACS: *Repository personalizzati* → questo repository, categoria *Integrazione*. Oppure copia `custom_components/arera_tariffe` in `config/custom_components/`. Riavvia Home Assistant e aggiungi l'integrazione **ARERA Tariffe**.

## Prezzo finito di un kWh

Sensore template di esempio. Sostituisci i nomi delle entità con le tue; accisa e IVA vanno controllate sulla tua bolletta.

```jinja
{{ ((states('sensor.prezzo_materia_energia') | float
     + states('sensor.arera_luce_totale_variabile') | float
     + 0.0227) * 1.10) | round(6) }}
```

## Prove

```bash
python3 -m unittest discover tests
```
