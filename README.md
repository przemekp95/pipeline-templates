# Szablony CI/CD dla GitHub Actions

Prywatny katalog plików startowych do przenoszenia do projektów. Każdy projekt wybiera swoją wersję Node, utrzymuje lockfile i dobiera narzędzia do wspólnej bramki jakości. Pliki zaadaptowane do projektu trafiają do jego repozytorium i są wersjonowane razem z nim.

## Podstawowe CI

1. W przeznaczonej do pracy gałęzi dodaj pliki z `templates/base` i wybierz **jeden** wariant, `templates/npm` albo `templates/pnpm`. Scal istniejące workflowy i hooki ręcznie. Zachowaj uprawnienie wykonania `.codex/verify`.
2. Ustaw w `.nvmrc` wspólny runtime lokalny i CI. Przykład używa Node 26 LTS. Jeśli utrzymujesz obrazy Docker, dopasuj do tej samej wersji głównej ich etapy budowania i uruchamiania. W wariancie pnpm zadeklaruj dokładną wersję w polu `packageManager` i zainstaluj lokalnie Corepack zgodny z Node. Przykład używa `npm install --global corepack@0.37.0`.
3. Zdefiniuj w `package.json` pięć skryptów wymaganych przez bramkę jakości. Zatwierdź `package-lock.json` dla npm albo `pnpm-lock.yaml` dla pnpm.
4. Uruchom `.codex/verify` po instalacji zależności i sprawdź wynik joba `verify` na PR. Jeśli projekt używa Codexa, sprawdź też aktywację i blokowanie jego hooka Stop w zaufanej konfiguracji. Wymaganą kontrolę GitHuba ustaw zgodnie z polityką danego projektu.
5. Dopasuj gałąź domyślną, runner, wymagane zależności systemowe oraz limity czasu. Wersje akcji zewnętrznych aktualizuj świadomie po sprawdzeniu SHA w ich repozytoriach.

## Wspólna bramka jakości

Szablony npm i pnpm uruchamiają przez `./.codex/verify` ten sam zestaw kontroli. Każdy projekt przypisuje właściwe dla siebie narzędzia do nazw skryptów.

| Kontrola | Skrypt lub wejście |
| --- | --- |
| Struktura ADR | Pliki Markdown w `docs/adr/`. Obowiązują zasady z `docs/adr/README.md`. |
| Lint kodu | `lint`, np. ESLint albo Biome. |
| Formatowanie | `format:check`, np. Prettier, Biome albo wbudowana kontrola frameworka. |
| Sprawdzenie typów | `typecheck`, np. `tsc --noEmit` albo kontrola typów frameworka. |
| Testy | `test`, np. Vitest, Jest lub `node --test`. |
| Build | `build`, np. komenda budowania aplikacji we właściwym frameworku. |

Brak wymaganego skryptu lub wynik inny niż zero przerywa weryfikację. Istniejące projekty mogą podpiąć dotychczasowe polecenia pod wymagane nazwy i przenieść swój indeks ADR do `docs/adr/`. Bramka sprawdza strukturę ADR. Potrzebę sporządzenia i jakość decyzji ocenia się w review.

## Dodatki

| Katalog | Kiedy wybrać | Co dopasować |
| --- | --- | --- |
| `templates/playwright` | Przeglądarkowe E2E jako reusable workflow. | Dodaj Playwright jako zależność głównego pakietu i skonfiguruj Chromium, raport HTML oraz start aplikacji w `playwright.config.*`. Przy kilku wywołaniach podaj odrębne `artifact-suffix` i, jeśli potrzeba, różne `project`. Opcjonalny skrypt `.ci/playwright-cleanup` musi być wykonywalny. |
| `templates/pages` | Publikacja statycznej strony z przetestowanego artefaktu. | Ustaw GitHub Actions jako źródło Pages i skonfiguruj środowisko `github-pages`. Skrypt `build` ma utworzyć `dist/` i zweryfikować gotowe wyjście, np. uruchamiając na nim smoke test. Dostosuj ścieżkę i gałąź dla innego układu. |
| `templates/container` | Ręczne publikowanie obrazów z gałęzi domyślnej do GHCR. | Dodaj `Dockerfile` i `.dockerignore` oraz sprawdź uprawnienia pakietu. Artifact `image-ref` podaje pełne `image@sha256:…` dla osobnego wdrożenia. Workflow uruchamia weryfikację przed publikacją obrazu. |

Pipeline wdrożenia projektu powinien pobrać dokładny digest, sprawdzić gotowość uruchomionej wersji i stosować zasady danego środowiska. Wzorce odzwierciedlają wspólną bramkę z `wizytowka`, Pages z `italy`, publikację obrazów po digescie z `casnnext` oraz reuse E2E z części IT PP Solutions.

## Kopia a współdzielenie

Dla własnego projektu skopiuj wybrane pliki. Aktualizacja katalogu szablonów wymaga wtedy PR w projekcie. Reusable workflow Playwright jest gotowy do lokalnego wywołania w obrębie projektu. Po pojawieniu się kilku konsumentów ze wspólnym kontraktem można opublikować wersjonowany wspólny workflow. Prywatne akcje i workflowy GitHuba mogą być udostępniane innym prywatnym repozytoriom tego właściciela po zmianie ustawień dostępu. [Dokumentacja GitHuba](https://docs.github.com/en/actions/how-tos/reuse-automations/share-across-private-repositories)

## Weryfikacja katalogu

Wymaga Node 26, Corepacka, Git, Python 3 i `actionlint`. Polecenie `./.codex/verify` sprawdza workflow katalogu, testuje hook Stop i składa oba warianty wraz z dodatkami w tymczasowych repozytoriach. Warianty przechodzą rzeczywistą instalację z lockfile i wspólną bramkę oraz testy odrzucania błędnej konfiguracji. Opcjonalne workflowy są sprawdzane statycznie. Publikacja Pages i obrazów wymaga osobnego testu w repozytorium konsumenta.
