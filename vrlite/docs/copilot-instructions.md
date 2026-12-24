# Instructies voor GitHub Copilot (vrlite)

Lees eerst `docs/HANDOFF.md` (beslissingen, afspraken, vervolgstappen), `README.md` (rekenregels) en `docs/ontwerp.md`.

## Harde regels
* Een betrouwbaarheid (β) mag nooit omlaag gaan door een versterkingsingreep. `allow_weakening` is alleen voor POC-reproductie.
* Invoer is alleen β. Rekenwijze: `P_vak = P_dsn * max(1, a*L/dL)`; assemblage per mechanisme via `assembly.RULES`
  (STBI/STPH = SOM, GEKB = GROEP_MAX_SOM). Analyse altijd per normtraject.
* Streefwaarde standaard via N (`p_norm*budget*lengteaandeel/N/R`); `target_beta` moet ook kunnen.
* Versterken schuift de hele β-lijn door de tijd omhoog met dbeta (zie README).
* Vaknamen van de gebruiker blijven behouden; inconsistenties flaggen (`validate`), nooit stilzwijgend herindelen.
* Rekenkern blijft vrij van UI-code. Nieuwe mechanismen = data (rij in `Mechanismen`) + evt. `register_rule`.

## Kwaliteit
* `pytest` moet blijven slagen, met name `tests/test_poc_acceptance.py` en `tests/test_zwo_acceptance.py`.
* Elke nieuwe rekenregel krijgt een test tegen een bekende referentie. Meld afwijkingen van bron of memo met een getal.
