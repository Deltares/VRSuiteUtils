# Handoff: context, beslissingen en opdracht voor vervolgwerk

Dit document bevat de context van de ontwerpsessie voor `vrlite` ("VRTOOL-Lite"), bedoeld voor een ontwikkelaar of
coding-assistent die het pakket in een bestaande repository integreert en uitbreidt. Plaats het als `docs/HANDOFF.md`.
Zie ook `README.md` (rekenregels) en `docs/ontwerp.md` (fasering) in het pakket `vrlite.zip`.

## 1. Doel
Een lokaal testbare, later voor beheerders inzetbare tool (zonder kosten) die voor een dijktraject laat zien welke vakken tot
welke betrouwbaarheid versterkt moeten worden en wat het effect is van **ontzien** van vakken, bij een vaste R/N maar ook met
variatie daarin. Basis: een Excel-POC (SHZ: Westeinde E, Korenaer G1, Ketensedijk M) die is gegeneraliseerd.
Geen veiligheidsrendement en geen kosten. Later: kaart (GeoJSON met LineStrings per vak, klikbaar) en STPH-uittredepunten.

## 2. Vastgelegde beslissingen
| Onderwerp | Beslissing |
|---|---|
| Omgeving | Eerst lokaal, later ook voor beheerders (server/inlog later). |
| Mechanismen | STBI, STPH, GEKB als basis; mechanismen zijn data (uitbreidbaar). |
| Assemblage | Volgens "Handleiding Overstromingskansanalyse" (2026_09_14): STBI en STPH = SOM over vakken; GEKB = MAX per oriëntatie, daarna SOM over oriëntaties. |
| GEKB | Oriëntatie per **vak** invoeren. Meerdere profielen in één vak: zwakste profiel. Niet aannemen of overloop/overslag dominant is (kolom `IsOvertoppingDominant` negeren). |
| Invoerniveau | Kans op doorsnede, opgeschaald naar vak: `P_vak = P_dsn * max(1, a*L/dL)`; a default 1 (instelbaar); dL = 50 m (STBI), 300 m (STPH). STPH-uittredepunten komen later (GeoJSON, aparte `punten`-tabel). |
| Invoer | Alleen β. Geen veiligheidsfactoren omrekenen. |
| Normtrajecten | Analyse altijd per normtraject; elk vak hoort bij één normtraject. |
| Streefwaarde | Eén streefwaarde per vak (geen maatregelen/kosten). **Standaard via N**: `P = p_norm*budget*lengteaandeel/N/R`; ook via `target_beta` (vaste β per normtraject). Beide moeten kunnen. |
| N en R | N per mechanisme instelbaar; R heeft een standaard, per vak overschrijfbaar (`R_override`); alleen van toepassing als `robuustheid_mogelijk`. |
| Overig | Instelbaar per normtraject (fractie van de norm of absolute waarde). |
| Zichtjaren | Configureerbaar: lijst van vrije getallen (2035/2085, 35/85, of één jaar). |
| Versterken in de tijd | De hele β-lijn schuift omhoog met `dbeta = streef-β(ontwerpjaar) − β(ontwerpjaar)`. Voorbeeld: GEKB β 4 (2035) en 3 (2085), ontwerp 2085 op β 4 geeft 5 en 4. |
| **Nooit verslechteren** | **Een betrouwbaarheid mag nooit omlaag gaan door een ingreep.** Standaard `allow_weakening=False`. De vlag bestaat alleen om de Excel-POC exact te reproduceren (daar wordt vak 37 wel verlaagd). In de UI niet aanbieden. |
| Vakindeling | Eigen vaknamen van de gebruiker blijven behouden. Geen automatische herindeling; inconsistenties flaggen met voorstel voor oplossing (`validate`). |
| Voorstelmotor (fase 4) | Methoden uit de Handreiking Veiligheidsrendement (kader p. 28/29): faalkans per vak, voorwaarts, **terugredenerend (default)**. Maat voor "kleinste ingreep": **kleinste absolute toename van de trajectkans** (lengte is arbitrair). Ontzien-vakken blijven ontzien; de norm per normtraject moet worden gehaald. |
| Relatie VRTOOL | Zelfstandig, maar datamodel zo veel mogelijk in lijn (vakindeling, β per mechanisme en jaar, `a_piping`/`a_stabiliteit`). Export naar VRTOOL-invoer is een latere optie. |

## 3. Bronnen en testcases
* **POC (SHZ)**: originele data en oorspronkelijke referenties staan uitsluitend lokaal in
  `examples/original/poc/` en `examples/original/reference/` (Git-genegeerd).
  `src/vrlite/examples/data/poc_vakken.csv` bevat uitsluitend fictieve kansen.
* **ZWO Weurt-Deest**: `20261125_Overzicht_resultaten STBI_STPH_WeDe.xlsx` en `Faalkans_gecombineerd.xlsx`, vergeleken met
  `Memo trajectfaalkans.docx`. Bouwscript: lokaal in `examples/original/reference/build_zwo_example.py`;
  echte invoer en resultaten
  bewaren in `examples/original/zwo/`, nooit in de deelbare dataset.
* **Openbare tests** gebruiken uitsluitend `examples/dummy/` en de fictieve POC-CSV.
  `scripts/build_dummy_data.py` kiest beta's onafhankelijk van de originele waarden; structuur,
  jaren en inconsistenties blijven behouden. De oorspronkelijke numerieke acceptatiereferenties
  zijn lokaal bewaard; de openbare tests claimen geen gelijkheid aan de oorspronkelijke memo.
* Documentatie: Handreiking Veiligheidsrendement fase 2; Handleiding Overstromingskansanalyse;
  VRTOOL-documentatie (https://deltares-research.github.io/VrtoolDocumentation/).

## 4. Bekende afwijkingen
* ZWO-vaklengtes zijn afgeleid uit ND-posities (benadering van de Pecto-lengte).
* ZWO-STBI met volledige opschaling is conservatiever dan het memo, omdat STBI-rijen die in één
  ZWO-vak vallen worden samengevoegd tot de zwakste β (8 vakken, gemeld als `BETA_DUBBEL`).
* ZWO-GEKB 41-2 wijkt af omdat het maatgevende profiel (ND144) buiten de vakindeling ligt (14 profielen niet toegewezen).
* ZWO-oriëntatie voor GEKB ontbreekt in de aangeleverde data: alle vakken in één groep ("alle").
* Aangenomen β's (status `aanname`) blijven herkenbaar, maar zijn in de openbare dataset fictief.
* POC-gelijkheid vraagt `allow_weakening=True` (zie "Nooit verslechteren").

## 5. Gevraagde vervolgstappen (volgorde)
1. **Integreren in de bestaande repository.** Behoud de scheiding: rekenkern zonder UI in `src/vrlite`. De 52 tests moeten
   blijven slagen. Pas pakketnaam, structuur en datamodel aan waar de repo dat vraagt, maar behoud de acceptatietests tegen
   POC en ZWO als regressiebewaking met dummydata. Originele referenties zijn alleen lokaal bewaard.
   Hergebruik van VRTOOL-klassen of databaseschema: zie "Relatie VRTOOL".
   *Uitgevoerd:* vrlite staat als zelfstandig pakket in `vrlite/` van VRSuiteUtils (pixi, editable); rekenkern en
   datamodel zijn ongewijzigd, zonder hergebruik van VRTOOL-klassen. Definitieve plek volgt bij de herstructurering.
2. UI (Streamlit): invoer (bewerkbaar raster, plakken uit Excel), controle, scenario (acties per vak, N/R/budget, R-override),
   gevoeligheid (`nr_matrix`, `min_R_for_norm`, `bandwidth`), vergelijking, export.
   *Eerste versie uitgevoerd:* lokale Streamlit-app (`src/vrlite/ui.py`) met dummyvoorbeelden
   en Excel-upload in sessiegeheugen, controle, N/R/budget en acties, en resultaten per normtraject/zichtjaar.
   Geen verzwakking, ook niet in het uitgangsscenario. Bewerkbare invoertabellen,
   gevoeligheid en export blijven vervolgstappen.
3. Voorstelmotor (`propose(...) -> Scenario`) zoals in `docs/ontwerp.md`.
4. Kaart: GeoJSON, kleur per vak op `p_vak`, `aandeel_traject`, `dbeta` of actie; klikken om te ontzien = `Scenario.spare()`.
5. STPH-uittredepunten: aparte tabel `punten` en assemblagemodule (worst-first met window of vakgemiddelde; keuze nog open).

## 6. Werkafspraken met de gebruiker (Deltares, flood-risk engineering)
* Taal: Nederlands voor documentatie en UI-teksten; code en identifiers volgens de bestaande repo.
* Rigoureus en systematisch: aannames expliciet, onzekerheid benoemen, gedocumenteerd feit en inferentie scheiden.
* Wijzig alleen wat gevraagd is; behoud bestaande, goedgekeurde delen. Meld afwijkingen van bron of memo met een getal.
* Nieuwe rekenregels altijd met een test tegen een bekende referentie (Excel-POC of memo).
