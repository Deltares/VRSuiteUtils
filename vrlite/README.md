# vrlite – VRTOOL-Lite

Verkenning van de **trajectfaalkans** bij het (gedeeltelijk) versterken en **ontzien** van dijkvakken, zonder kosten.
Gegeneraliseerd uit de Excel-POC voor SHZ (Westeinde / Korenaer / Ketensedijk) en getest op ZWO Weurt–Deest.

Dit omvat **fase 1 en 2** en de eerste lokale UI van **fase 3**: rekenkern, invoer (Excel), validatie/consistentiecheck, N×R-gevoeligheid,
scenario-vergelijking en acceptatietests. Verdere UI-uitbreidingen, voorstelmotor, kaart en uittredepunten staan in
[docs/ontwerp.md](docs/ontwerp.md).

## Snel starten

vrlite is een zelfstandig pakket binnen VRSuiteUtils en wordt met de pixi-omgeving van de repository mee-geïnstalleerd.
Voer de commando's uit vanuit de root van VRSuiteUtils:

```bash
pixi run -e test pytest vrlite/tests   # regressietests met uitsluitend dummydata

pixi run -e dev vrlite template mijn_project.xlsx --years 2035,2085   # lege invoerwerkmap
pixi run -e dev vrlite validate vrlite/examples/dummy/zwo/zwo_project.xlsx
pixi run -e dev vrlite run vrlite/examples/dummy/zwo/zwo_project.xlsx --out resultaten.xlsx
```

Zonder pixi: `pip install -e ./vrlite[test]`.

## Lokale UI

Start vanuit de repositoryroot:

```bash
pixi run -e ui vrlite-ui
```

Open `http://127.0.0.1:8501`. De taak bindt alleen op localhost en schakelt
Streamlit-gebruiksstatistieken uit. Zonder pixi: installeer `vrlite[ui,test]` en start
`python -m streamlit run vrlite/src/vrlite/ui.py --server.address=127.0.0.1 --browser.gatherUsageStats=false`.

1. Kies **POC dummy**, **ZWO dummy** of **Eigen Excel**, en klik **Open project**.
   Ook originele invoer kan expliciet via een upload worden geopend; de app opent deze nooit automatisch.
2. Kies uitgangsscenario, normtraject en zichtjaar. Bekijk **Controle**:
   fouten blokkeren doorrekenen, waarschuwingen en aannames blijven zichtbaar.
3. Pas op **Scenario** N, R en budget per mechanisme aan, en kies per vak/mechanisme
   behouden, versterken of ontzien. Vaknamen en invoer-beta's zijn niet bewerkbaar.
   Bestaande vaste streef-beta's, ontwerpjaren en R-overrides blijven behouden;
   bij vaste streef-beta's worden N en budget niet gebruikt.
4. Klik **Toepassen en doorrekenen** en bekijk **Resultaat**: trajectkans versus norm,
   vergelijking met het uitgangsscenario, mechanismebijdragen en vakdetails.

Beide scenario's gebruiken altijd `allow_weakening=False`. Een import met deze vlag
aan krijgt een expliciete waarschuwing. Alle scenariojaren worden doorgerekend;
het gekozen zichtjaar filtert alleen de weergave, niet het ontwerpjaar.

Uploads, wijzigingen en resultaten blijven in het lokale sessiegeheugen: geen
gedeelde datacache, automatische opslag of overschrijven van originele bestanden.
Een nieuw project of uitgangsscenario wist oude resultaten. Formulierwijzigingen
zijn pas na toepassen verwerkt; resultaten worden daarom als *laatst toegepast*
gelabeld. Ongeldige ingediende wijzigingen wissen het resultaat.
Deze eerste versie biedt geen download, spreadsheeteditor, kaart of voorstelmotor.

UI-tests (Streamlit AppTest) en de bestaande regressietests:

```bash
pixi run -e ui pytest vrlite/tests
```

De gewone testomgeving blijft zonder Streamlit bruikbaar; alleen de UI-tests
worden daar overgeslagen.

Leid je op Windows de uitvoer van de CLI om (naar een bestand of pipe), zet dan `PYTHONUTF8=1`; anders stopt het printen
van `β` met een `UnicodeEncodeError`.

```python
from vrlite import evaluate, top_contributors
from vrlite.io_excel import load_project
from vrlite.sensitivity import nr_matrix, min_R_for_norm, scenario_table, bandwidth
from vrlite.validate import validate, issues_frame

p = load_project("vrlite/examples/dummy/poc/poc_project.xlsx")
s0 = p.scenarios["Scenario 0"].with_setting("STBI", N=360, R=1)
r = evaluate(p, s0)
r.p_total()                                   # fictief resultaat, geen beoordeling
top_contributors(r, n=5, mechanism="STBI")    # top-5 vakken, vakkans en % van de trajectkans
nr_matrix(p, s0, [250, 360, 500], [1, 2, 10]) # zoals blok P6:R14 in de POC
min_R_for_norm(p, s0, [250, 360, 500])        # kleinste R die de norm haalt, NaN = niet haalbaar
issues_frame(validate(p, s0))                 # meldingen met voorstel voor oplossing
```

## Wat doet de rekenkern?

Per vak en mechanisme, per zichtjaar *y*:

1. **Beoordeelde β** uit tabel `betas`. Ontbreekt jaar *y*, dan geldt het dichtstbijzijnde jaar (met vlag).
2. **Versterken** (actie `versterken`): streef-doorsnedekans

   `P_t = p_norm · budget · lengteaandeel / N / R`  (of `Φ(−target_beta) / R`)

   *N* en *budget* (ω) zijn instelbaar **per mechanisme**; *R* heeft een standaardwaarde per mechanisme, is per vak te
   overschrijven (`R_override`) en geldt alleen als `robuustheid_mogelijk = ja`.
   De **hele β-lijn door de tijd** schuift mee: `Δβ = max(0, β_t − β(ontwerpjaar))`, `β(y) += Δβ`.
   Voorbeeld: GEKB β = 4 (2035) en 3 (2085), ontwerp 2085 op β = 4 → 5 en 4.
   Is een vak al beter dan de streefwaarde, dan blijft het ongewijzigd (`allow_weakening=False`, standaard).
3. **Doorsnede → vak**: `P_vak = P_dsn · max(1, a·L/ΔL)` met *a* = `a_toets` (niet-versterkt) of `a_versterkt`
   (versterkt); default a = 1, ΔL = 50 m (STBI) en 300 m (STPH). GEKB heeft geen lengte-effect.
   Per scenario te begrenzen met `a_mode='geen'` (ondergrens) of `'volledig'` (bovengrens) – zie `bandwidth()`.
4. **Assemblage per mechanisme** (uit `Mechanismen`, uitbreidbaar met `register_rule`):
   STBI/STPH = `SOM`; GEKB = `GROEP_MAX_SOM` (MAX per oriëntatie, SOM over oriëntaties). Vakken zonder oriëntatie tellen
   niet mee (of vormen één groep: `missing_orientation="one_group"`) en worden gemeld.
5. **Trajectkans** per normtraject en zichtjaar = Σ mechanismen + overig (`overig_fractie · p_norm + overig_p`).
   Elk vak hoort bij precies één normtraject; alles wordt per normtraject berekend.

Scenario's: `strengthen(vaks, mechs)` en `spare(vaks, mechs)` (= ontzien) geven een nieuw scenario terug.

## Invoerwerkmap (Excel)

| Tabblad | Inhoud |
|---|---|
| Normtrajecten | `normtraject`, `p_norm`, `lengteaandeel`, `overig_fractie`, `overig_p` |
| Mechanismen | `code`, `naam`, `assemblage`, `lengte_effect`, `delta_l_m`, `schaalt_met_lengteaandeel`, `groepering` |
| Vakken | `vak` (eigen naam, blijft behouden), `normtraject`, `lengte_m`, `start_m`, `eind_m` (optioneel) |
| VakMechanisme | `a_toets`, `a_versterkt`, `orientatie` (GEKB), `robuustheid_mogelijk` |
| Betas | `vak`, `mechanisme`, `jaar`, `beta`, `status` (berekend/aanname/ontbreekt), `bron` |
| Scenarios / ScenarioMechanismen / Acties | jaren, ontwerpjaar, N, budget, R, `target_beta`, actie per vak, `R_override` |

Invoer is **alleen β** (geen veiligheidsfactoren). Zichtjaren zijn vrije getallen (2035/2085 of 35/85); alleen 1 jaar kan ook.

## Consistentiecheck (`validate`)

Meldt (met voorstel): dubbele/lege vaknamen, onbekend normtraject/mechanisme/vak, ongeldige lengte of geometrie, **gaten en
overlap** tussen vakken, lengte ≠ eind−start, **meerdere β's in één vak** (zwakste geldt; `fix_duplicate_betas`), ontbrekende β,
ontbrekende jaren (`fill_missing_years` maakt er een expliciete aanname van), ontbrekende oriëntatie, β buiten bereik, aannames,
en fouten in scenario's. De tool wijzigt de vakindeling nooit zelf.

## Validatie

| Test | Resultaat |
|---|---|
| **POC dummy** (alle 3 mechanismen, 53 vakken, 6 scenario's) | 7 vaste fictieve referentiepunten (rel. 1e-9), mechanismesplitsing, min. R per N, top-5 en scenario-volgorde |
| **ZWO dummy**, GEKB | MAX van fictieve doorsnedekansen voor beide zichtjaren |
| **ZWO dummy**, STBI | SOM van de zwakste fictieve β per vak, zonder en met volledige lengte-opschaling |
| **ZWO dummy**, STPH | onafhankelijke SOM-controle voor en na versterken; gelijke β-verschuiving voor beide zichtjaren |
| **ZWO dummy**, validatie | dubbele β-rijen, aannames en ontbrekende jaren blijven aanwezig en worden gemeld |

## Originele data en dummydata

* [examples/original/](examples/original/) bevat de oorspronkelijke POC- en ZWO-werkmappen,
  de originele POC-CSV en onder `reference/` de oorspronkelijke referentietests, documentatie
  en de bouwscripts met bronwaarden en oorspronkelijke aannames. Deze
  **lokale, vertrouwelijke dataset wordt door Git genegeerd**.
  De oorspronkelijke bestanden zijn ongewijzigd bewaard. Gebruik voor echte analyses bijvoorbeeld
  `vrlite/examples/original/zwo/zwo_project.xlsx`. Houd nieuwe bronbestanden en echte resultaten
  ook in deze map, nooit in de dummydata.
* [examples/dummy/](examples/dummy/) bevat deelbare werkmappen met onafhankelijk gekozen,
  fictieve β's (ook de expliciete streef-β's zijn fictief). Geen verschuiving of schaalfactor
  op originele β's: de oorspronkelijke waarden zijn er niet uit terug te rekenen.
  Vakindeling, mechanismen en de structuur van inconsistenties blijven behouden.
* `load_poc()` gebruikt de deelbare CSV in
  [src/vrlite/examples/data/poc_vakken.csv](src/vrlite/examples/data/poc_vakken.csv).
  Alle kansen in deze CSV corresponderen met fictieve β's; ook HHR/HDSR bevat nu
  een expliciete doorsnedekans, geen verborgen originele vakkans uit Python-code.
* De tests gebruiken uitsluitend deze dummy-CSV en de werkmappen in `examples/dummy/`.
  Ze werken ook zonder `examples/original/`; gelijkheid aan originele Excel-/memoresultaten
  wordt niet meer door de openbare tests geclaimd.

De dummydata opnieuw maken (vereist alleen lokaal de originele structuur):

```bash
pixi run -e test python vrlite/scripts/build_dummy_data.py
```

Het script schrijft nieuwe werkmappen, zonder verborgen tabbladen, originele bronnotities
of gecachte originele resultaten. Git negeert lokale data, maar maakt **geen back-up**:
bewaar de originele map daarnaast op een goedgekeurde, niet-openbare back-uplocatie.

## Bekende afwijkingen en aannames

* **POC-reproductie vraagt `allow_weakening=True`.** De POC zet een te versterken vak altijd *op* de streefwaarde, ook als het al
  beter is. Dit gedrag wordt met het fictieve vak 37 getest. Standaard blijft de beoordeelde waarde behouden.
* **ZWO-lengtes** zijn afgeleid uit ND-posities (7500 m i.p.v. 7682 m Pecto voor 41-1): kleine afwijking bij opschaling.
* **ZWO-GEKB 41-2** komt anders uit dan het memo, omdat het maatgevende profiel (ND144) buiten de aangeleverde vakindeling ligt
  (14 profielen buiten de vakken, niet toegewezen).
* **ZWO-oriëntatie** voor GEKB is niet aangeleverd: alle vakken zitten in één groep (`alle`) → MAX over alle profielen.
* GEKB-vakken met een oriëntatie die ontbreekt in de POC (32 vakken met zeer kleine kans) tellen niet mee, zoals in de POC.
* De status `aanname` is in de ZWO-dummydata behouden; de bijbehorende β's zijn fictief.

## Structuur

```
src/vrlite/   reliability · assembly · model · calc · sensitivity · validate · io_excel · cli · examples/
tests/        rekenkern, POC-acceptatie, ZWO-acceptatie, validatie, Excel-I/O, gevoeligheid
examples/     dummy/ (deelbaar) · original/ (vertrouwelijk, Git-genegeerd)
scripts/      build_dummy_data.py (fictieve beta's → deelbare invoerwerkmappen)
docs/         ontwerp.md (datamodel, aansluiting VRTOOL, vervolg: UI, voorstelmotor, kaart, uittredepunten)
```
