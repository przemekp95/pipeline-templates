# Szablony CI/CD dla GitHub Actions

Prywatny katalog plików startowych do przenoszenia do projektów. Każdy projekt wybiera wersję swojego środowiska, utrzymuje lockfile i dobiera narzędzia do wspólnej bramki jakości. Pliki zaadaptowane do projektu trafiają do jego repozytorium i są wersjonowane razem z nim.

## Podstawowe CI

1. Skopiuj pliki z `templates/base` i wybierz **jeden** wariant, `templates/npm`, `templates/pnpm` albo `templates/composer`. Scal istniejące workflowy i hooki ręcznie. Zachowaj uprawnienia wykonania skryptów w `.codex/`.
2. Ustaw wspólną wersję dla developmentu i CI w `.nvmrc` albo `.php-version`. Warianty Node zaczynają od Node 26, a Composer od PHP 8.5. Dopasuj ewentualne obrazy Docker oraz rozszerzenia PHP. Dla pnpm zadeklaruj dokładną wersję w polu `packageManager` i zainstaluj lokalnie Corepack zgodny z Node. Przykład używa `npm install --global corepack@0.37.0`.
3. Zdefiniuj pięć skryptów wymaganych przez bramkę jakości w sekcji `scripts` pliku `package.json` lub `composer.json`. Zatwierdź odpowiedni lockfile i zainstaluj zależności przez `npm ci`, `corepack pnpm install --frozen-lockfile` lub `composer install`.
4. Lokalnie zainstaluj Python 3 i `actionlint` (wzorzec CI używa `go install github.com/rhysd/actionlint/cmd/actionlint@v1.7.11`). Uruchom `./.codex/verify` i sprawdź wynik joba `verify` na PR. Jeśli projekt używa Codexa, sprawdź też aktywację i blokowanie jego hooka Stop w zaufanej konfiguracji. Wymaganą kontrolę GitHuba ustaw zgodnie z polityką projektu.
5. Dopasuj gałąź domyślną, runner, wymagane zależności systemowe oraz limity czasu. Wersje akcji zewnętrznych aktualizuj świadomie po sprawdzeniu SHA w ich repozytoriach.

## Wspólna bramka jakości

Warianty npm, pnpm i Composer uruchamiają przez `./.codex/verify` ten sam zestaw kontroli. Każdy projekt przypisuje właściwe narzędzia do nazw skryptów.

| Kontrola | Skrypt lub wejście |
| --- | --- |
| Składnia i semantyka workflowów GitHub Actions | `actionlint` sprawdza pliki w `.github/workflows/`. |
| Audyt zależności | `npm audit`, `pnpm audit` albo `composer audit --locked`. Kontrola obejmuje też zależności deweloperskie i kończy bramkę przy niezerowym wyniku audytu. |
| Struktura ADR | Pliki Markdown w `docs/adr/`. Obowiązują zasady z `docs/adr/README.md`. |
| Lint kodu | `lint`, np. ESLint, Biome albo lint składni PHP. |
| Formatowanie | `format:check`, np. Prettier, Biome albo Pint w trybie kontroli. |
| Sprawdzenie typów | `typecheck`, np. `tsc --noEmit` albo PHPStan. |
| Testy | `test`, np. Vitest, `node --test` albo PHPUnit. |
| Build | `build`, np. komenda budowania aplikacji, pakowania biblioteki lub sprawdzenia jej publicznego autoloadingu. |

Brak wymaganego skryptu lub wynik inny niż zero przerywa weryfikację. Istniejące projekty mogą podpiąć dotychczasowe polecenia pod wymagane nazwy i przenieść swój indeks ADR do `docs/adr/`. Audyt korzysta ze skonfigurowanego rejestru pakietów lub źródła komunikatów bezpieczeństwa. Projekty hybrydowe, np. Laravel z osobnym lockfile’em Node, mogą dołączyć drugi audyt w `.codex/audit-dependencies`. Bramka sprawdza strukturę ADR. Potrzebę sporządzenia i jakość decyzji ocenia się w review.

## Od otwarcia PR do zielonego main

Celem jest **najwyżej 10 minut od otwarcia PR do zakończenia wymaganych kontroli dla commita po scaleniu na `main`**. Do czasu wlicza się oczekiwanie na runnera, review, scalenie, CI na `main` i ponowne próby. Limit `timeout-minutes` dotyczy pojedynczego joba.

Workflow `PR to green timing` dodaje do GitHub Actions podsumowanie z czasem od otwarcia PR do scalenia oraz od scalenia do końca ostatniego uruchomionego joba. Przekroczenie celu daje adnotację ostrzegawczą. Nieudana weryfikacja jest raportowana jako brak zielonego wyniku. Push bez jednoznacznego powiązania z PR jest pomijany.

Po skopiowaniu bazy dopasuj nazwę workflowu i gałąź w `pr-main-timing.yml`. Domyślnie obserwowany jest workflow `CI` na `main`. Jeśli projekt ma kilka obowiązkowych workflowów po scaleniu, użyj jako źródła pomiaru jednego workflowu, który kończy się dopiero po wszystkich wymaganych kontrolach. Pomiar bazy obejmuje jedno uruchomienie CI dla danego commita.

### Dobór kontroli do zmiany

Wspólna bramka jakości działa dla każdego PR. Dodatkowe kontrole dobieraj na podstawie zmienionych ścieżek, zależności między komponentami i tego, co trafi do artefaktu.

| Zmiana | Dodatkowe kontrole na PR | Artefakt lub kontrola po scaleniu |
| --- | --- | --- |
| Dokumentacja i ADR poza ścieżką budowania | Wystarcza wspólna bramka. | Bez obrazu wynikającego wyłącznie z tej zmiany. |
| Frontend, routing lub wspólna biblioteka UI | Testy dotkniętych komponentów i scenariusze Playwright na zbudowanej aplikacji. | Build strony lub obrazu, który ją dostarcza. |
| API, uprawnienia, płatności, zadania lub webhooki | Testy integracyjne dotkniętych usług i kontraktów. | Obrazy usług i workerów korzystających ze zmienionego kodu. |
| Dockerfile, Compose, pliki lock lub zależności współdzielone | Build i smoke test wszystkich obrazów korzystających z tych plików. | Publikacja po digescie zgodnie z polityką projektu. |
| Schemat bazy, migracje, skrypty backupu | Migracja na testowej bazie i odtworzenie syntetycznej kopii z asercjami. | Kontrola gotowości wersji i zgodności migracji. |
| Workflowy, konfiguracja wspólna lub niepełny diff | Pełny zestaw kontroli istotnych dla projektu. | Wszystkie obrazy objęte zmianą. Przy nieznanym zakresie sprawdź wszystkie. |

Nocne i harmonogramowe kontrole mogą uzupełniać ścieżkę PR. Gdy konkretny test jest wymagany do uznania `main` za zielony, jego czas wchodzi do celu 10 minut.

## Dodatki

| Katalog | Kiedy wybrać | Co dopasować |
| --- | --- | --- |
| `templates/playwright` | Przeglądarkowe E2E jako reusable workflow dla wariantów Node. | Dodaj Playwright jako zależność głównego pakietu i skonfiguruj Chromium, raport HTML oraz start aplikacji w `playwright.config.*`. Przy kilku wywołaniach podaj odrębne `artifact-suffix` i, jeśli potrzeba, różne `project`. Opcjonalny skrypt `.ci/playwright-cleanup` musi być wykonywalny. |
| `templates/pages` | Publikacja statycznej strony z przetestowanego artefaktu dla wariantów Node. | Ustaw GitHub Actions jako źródło Pages i skonfiguruj środowisko `github-pages`. Skrypt `build` ma utworzyć `dist/` i zweryfikować gotowe wyjście, np. uruchamiając na nim smoke test. Dostosuj ścieżkę i gałąź dla innego układu. |
| `templates/container` | Ręczne publikowanie obrazów z gałęzi domyślnej do GHCR. | Dodaj `Dockerfile` i `.dockerignore` oraz sprawdź uprawnienia pakietu. Artifact `image-ref` podaje pełne `image@sha256:…` dla osobnego wdrożenia. Workflow uruchamia weryfikację przed publikacją obrazu. |
| `templates/docker-smoke` | Zbudowanie obrazu i sprawdzenie gotowości na PR, po zmianie `main` i ręcznie. | Ustaw `SMOKE_PORT` i `SMOKE_PATH` w workflow. Aplikacja ma wystartować z testową konfiguracją i zwrócić HTTP 2xx. Skrypt wystawia port tylko na loopback i sprząta testowy kontener. Lokalnie uruchom `SMOKE_PORT=8080 SMOKE_PATH=/health bash .ci/docker-smoke.sh`. |
| `templates/backup-restore` | Próbne odtworzenie kopii PostgreSQL na PR, ręcznie i we wtorki o 03:29 UTC. | Dopasuj `POSTGRES_IMAGE` do wersji projektu oraz rozszerz `.ci/backup-seed.sql` i `.ci/backup-verify.sql` o syntetyczne dane i asercje projektu. Domyślnie workflow uruchamia `pg_dump` i `pg_restore` w dwóch świeżych kontenerach bez sieci. Lokalnie uruchom `bash .ci/backup-restore.sh`. |

Próba odtworzenia potwierdza odczyt danych z testowej kopii. Harmonogram, retencja, dostęp do magazynu i odtworzenie rzeczywistej kopii należą do procedury operacyjnej projektu.

Pipeline wdrożenia projektu powinien pobrać dokładny digest, sprawdzić gotowość uruchomionej wersji i stosować zasady danego środowiska. Wzorce odzwierciedlają wspólną bramkę z `wizytowka`, Pages z `italy`, publikację obrazów po digescie z `casnnext` oraz reuse E2E z części IT PP Solutions.

## Kopia a współdzielenie

Dla własnego projektu skopiuj wybrane pliki. Aktualizacja katalogu szablonów wymaga wtedy PR w projekcie. Reusable workflow Playwright jest gotowy do lokalnego wywołania w obrębie projektu. Po pojawieniu się kilku konsumentów ze wspólnym kontraktem można opublikować wersjonowany wspólny workflow. Prywatne akcje i workflowy GitHuba mogą być udostępniane innym prywatnym repozytoriom tego właściciela po zmianie ustawień dostępu. [Dokumentacja GitHuba](https://docs.github.com/en/actions/how-tos/reuse-automations/share-across-private-repositories)

## Weryfikacja katalogu

Wymaga Node 26, Corepacka, PHP 8.5, Composer 2, Git, Python 3, `actionlint`, Dockera i `curl`. Polecenie `./.codex/verify` sprawdza workflow katalogu, testuje hook Stop i składa trzy warianty wraz z pasującymi dodatkami w tymczasowych repozytoriach. Warianty przechodzą instalację z lockfile’a oraz sprawdzenia poprawnej i błędnej konfiguracji. Testy dodatków uruchamiają obraz HTTP i odtwarzają dane w dwóch kontenerach PostgreSQL. Publikacja Pages i obrazów wymaga osobnego testu w repozytorium konsumenta.
