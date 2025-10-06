[README.md](https://github.com/user-attachments/files/22719572/README.md)

# Comparateur tarifaire — Gîtes (MVP)

Prototype Streamlit pour filtrer des hébergements comparables par **département**, **rayon (km)**, **type**, **capacité**, **épis**, et calculer un **prix cible** (P50 ajusté) avec **markup**.

## Prérequis
- Python 3.10+
- `pip install streamlit pandas numpy openpyxl`

## Lancer l'app
```bash
streamlit run app.py
```

## Données
- Par défaut, l'app tente d'ouvrir `Modele_Pricing_Gites_Phase1_AVEC_PRIX.xlsx` (même dossier).
- Sinon, chargez un fichier via le **panneau latéral** (.xlsx ou .csv) contenant un onglet/colonnes **Base hébergements** avec au minimum :
  - `listing_id, listing_name, department, latitude, longitude, type, max_guests, epis_or_stars, base_rate, city, postcode`

## Remarques
- Ce MVP **n'appelle pas** Airbnb/Booking. Pour une intégration conforme, utilisez des **fournisseurs de données agréés** (AirDNA, PriceLabs, Key Data, Lighthouse/Transparent).
- L’algorithme de prix est volontairement simple (médiane du comp-set + ajustement épis). Il sera affiné en Phase 2.
