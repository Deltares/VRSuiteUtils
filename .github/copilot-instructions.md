# Instructies voor GitHub Copilot (VRSuiteUtils)

## Repository
* `preprocessing/`: stappen en workflows om VRTOOL-invoer en de SQLite-database op te bouwen.
* `postprocessing/`: notebooks en hulpfuncties (`common_functions/`) voor analyse van resultaten.
* `vrlite/`: zelfstandig subpakket (VRTOOL-Lite) met eigen `pyproject.toml`; zie `.github/instructions/vrlite.instructions.md`.

## Omgeving en tests
* Omgeving via pixi (`pyproject.toml` in de root), alleen `win-64`, Python 3.12–3.13.
* Tests: `pixi run -e test pytest vrlite/tests` voor vrlite. Voor preprocessing gericht een testbestand of map onder `tests/` draaien; de volledige suite is traag en gebruikt grote testdata.
* Opmaak: black en isort (profiel black, regellengte 88).
* Publieke functies die door notebooks in `postprocessing/` of workflows in `preprocessing/workflows/` worden gebruikt, gelden als API: bij hernoemen of verplaatsen alle aanroepers bijwerken.

## Issues en pull requests
* Issues in het Engels, volgens de templates in `.github/ISSUE_TEMPLATE/` (bug, feature, documentation, task). Body in de opmaak van GitHub issue forms: `### <veldlabel>` per veld, `_No response_` voor lege optionele velden.
* Component kiezen uit: Core, Preprocessor, Dashboard, Documentation, Unclear. Voor vrlite-werk: begin de titel met `vrlite:` en kies het best passende component (bij twijfel Unclear).
* Nieuwe issues komen op projectbord `Deltares/105`.
* Pull requests volgen `.github/pull_request_template.md`.
