# Contribuire

Le modifiche passano da una pull request.

## Prove

```bash
python3 -m unittest discover tests
pytest tests_ha   # richiede pytest-homeassistant-custom-component e i requisiti di recorder
python3 tools/controllo.py   # legge i file veri di ARERA
```

## Release

La versione in `manifest.json` cambia solo quando si fa una release, con il formato `ANNO.SETTIMANA.PROGRESSIVO[.CORREZIONE]` (settimana ISO). Il tag è uguale alla versione: al suo arrivo GitHub crea la release con le note automatiche.
