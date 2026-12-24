# Ontwerp en vervolgfasen

## Principes
* **Mechanismen zijn data.** Een mechanisme = rij in `Mechanismen` (assemblageregel, lengte-effect, ΔL, groepering). Extra
  mechanismen (GEBU, bekleding, …) vragen geen codewijziging; een nieuwe regel is één `register_rule()`.
* **Eigen vaknamen blijven staan.** Sleutel is de vaknaam; de tool controleert en flagt, maar herindeelt niet.
* **Alles per normtraject**, scenario's zijn een verzameling keuzes (acties + N/R/budget) op dezelfde invoer.
* **Platte tabellen** (pandas) = Excel-tabbladen = SQLite-tabellen = kaartattributen. De rekenkern kent geen UI.

## Aansluiting op de VRTOOL
| vrlite | VRTOOL |
|---|---|
| `vakken` (+ `start_m`/`eind_m`) | `vakindeling.csv` / `sections` (uniforme vakindeling voor alle mechanismen) |
| `betas` per mechanisme en jaar | assessment-resultaten per vak, mechanisme en tijdstap (`T`) |
| `a_toets`, `a_versterkt` | `a_piping`, `a_stabiliteit` in de vakindeling |
| β-lijn in de tijd schuiven | maatregel: faalkans na versterking voor de hele analyseperiode |
Een export naar VRTOOL-invoer (`vakindeling.csv` + invoerbestand per mechanisme) kan later worden toegevoegd; kosten en
optimalisatie horen bewust niet bij vrlite.

## Fase 3 – UI (Streamlit)
Pagina's: Invoer (bewerkbaar raster per tabel, plak uit Excel) · Controle (`issues_frame`, knoppen voor `fix_*`) ·
Scenario (acties per vak, N/R/budget per mechanisme, R-override) · Gevoeligheid (`nr_matrix`, `min_R_for_norm`, `bandwidth`) ·
Vergelijking (`scenario_table`, `top_contributors`) · Export (`save_results`). Alle logica blijft in het pakket.

## Fase 4 – Voorstelmotor (zonder kosten)
API-schets: `propose(project, scenario, method, spare=[], max_R=None) -> Scenario`. Methoden uit de Handreiking VR (p. 28/29):
* `faalkans_per_vak` – rangorde op vakkans (= `top_contributors`);
* `terugredenerend` (standaard) – start met alles versterkt tot de streefwaarde, zet stap voor stap het vak op `spare` met de
  **kleinste absolute toename van de trajectkans**, tot de norm net wordt gehaald (greedy, dus per stap een `evaluate`);
* `voorwaarts` – voeg de versterking met de grootste reductie toe; met waarschuwing bij GEKB (afhankelijkheid).
Uitkomst is een gewoon `Scenario` dat handmatig kan worden bijgesteld en vergeleken.

## Fase 5 – Kaart
GeoJSON met LineStrings per vak (sleutel = vaknaam, of `vak` in de properties). `vakken` krijgt een optionele kolom `geometrie`;
`Result.vakken` kleurt per mechanisme op `p_vak`, `aandeel_traject`, `dbeta` of actie. Klikken om te ontzien = `Scenario.spare()`.
Voorgesteld: pydeck/folium in Streamlit, export naar GeoPackage voor QGIS.

## Fase 6 – Uittredepunten (STPH)
Aparte tabel `punten` (id, positie_m, vak, β). Een extra assemblagemodule (worst-first met window; of vakindelingsgemiddelde)
levert per vak een `P_vak` die de doorsnede-opschaling vervangt (zoals in het ZWO-memo). Open vraag uit het memo: welke
methode de voorkeur heeft.

## Open punten
* Moet `Δβ` ook voor mechanismen zonder β in het ontwerpjaar worden bepaald (nu: versterkactie wordt gemeld, vak telt niet mee)?
* Streefwaarde per mechanisme en normtraject als β (`target_beta`) of via N: beide ondersteund; welke wordt de standaard in de UI?
* Deeltrajecteis voor STBI+STPH gezamenlijk (28%-aanpak uit het memo) is nu alleen via `lengteaandeel` en `budget` te modelleren.
