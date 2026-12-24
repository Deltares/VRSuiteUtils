---
applyTo: "vrlite/**"
---
# vrlite (VRTOOL-Lite)

Lees voor inhoudelijk werk `vrlite/docs/HANDOFF.md` (beslissingen, afspraken, vervolgstappen), `vrlite/README.md` (rekenregels) en `vrlite/docs/ontwerp.md` (fasering).

## Harde regels
* Een betrouwbaarheid (β) mag nooit omlaag gaan door een versterkingsingreep. `allow_weakening` is alleen voor POC-reproductie en wordt in de UI niet aangeboden.
* Invoer is alleen β. Rekenwijze: `P_vak = P_dsn * max(1, a*L/dL)`; assemblage per mechanisme via `assembly.RULES` (STBI/STPH = SOM, GEKB = GROEP_MAX_SOM). Analyse altijd per normtraject.
* Streefwaarde standaard via N (`p_norm*budget*lengteaandeel/N/R`); `target_beta` moet ook kunnen.
* Versterken schuift de hele β-lijn door de tijd omhoog met dbeta (zie README).
* Vaknamen van de gebruiker blijven behouden; inconsistenties flaggen (`validate`), nooit stilzwijgend herindelen.
* Rekenkern blijft vrij van UI-code. Nieuwe mechanismen = data (rij in `Mechanismen`) + evt. `register_rule`.

## Kwaliteit
* `pixi run -e test pytest vrlite/tests` moet blijven slagen, met name `test_poc_acceptance.py` en `test_zwo_acceptance.py`. Bij refactors mogen rekenresultaten niet veranderen.
* Elke nieuwe rekenregel krijgt een test tegen een bekende referentie (Excel-POC, ZWO-memo); noteer de bron in de test. Meld afwijkingen van bron of memo met een getal.

## Streamlit-dashboard (fase 3)
* Streamlit is de optionele `ui`-dependency. De UI roept alleen de rekenkern aan; geen rekenlogica in de UI.
* Gebruikers zijn dijkbeheerders en adviseurs. Kernvragen: welke vakken moeten tot welke β versterkt worden, en wat is het effect van ontzien van vakken, per normtraject en zichtjaar.
* Toon eerst het trajectoordeel per normtraject, dan details per vak en mechanisme; toon meldingen uit `validate` zichtbaar.
* Kleuren uit het Deltares-palet (`postprocessing/common_functions/Deltares_colors.py`); sluit visueel aan bij het VRTOOL-dashboard (`vr-dash`).
