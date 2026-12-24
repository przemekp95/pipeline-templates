# Szablony CI/CD dla GitHub Actions

Publiczny katalog plików startowych do przenoszenia do projektów. Każdy projekt wybiera wersję swojego środowiska, utrzymuje lockfile i dobiera narzędzia do wspólnej bramki jakości. Pliki zaadaptowane do projektu trafiają do jego repozytorium i są wersjonowane razem z nim.

## Podstawowe CI

1. Skopiuj pliki z `templates/base` i wybierz **jeden** wariant, `templates/npm`, `templates/pnpm` albo `templates/composer`. Scal istniejące workflowy i hooki ręcznie. Zachowaj uprawnienia wykonania skryptów w `.codex/`.
2. Ustaw wspólne wersje dla lokalnego środowiska i CI zgodnie z tabelą poniżej. Dopasuj obrazy Docker oraz rozszerzenia PHP.
3. Zdefiniuj pięć skryptów wymaganych przez bramkę jakości w sekcji `scripts` pliku `package.json` lub `composer.json`. Zatwierdź odpowiedni lockfile i zainstaluj zależności przez `npm ci`, `corepack pnpm install --frozen-lockfile` lub `composer install`.
4. Lokalnie zainstaluj Python 3 i `actionlint` (wzorzec CI używa `go install github.com/rhysd/actionlint/cmd/actionlint@v1.7.11`). Uruchom `./.codex/verify` i sprawdź wynik joba `verify` na PR. Jeśli projekt używa Codexa, sprawdź też aktywację i blokowanie jego hooka Stop w zaufanej konfiguracji. Wymaganą kontrolę GitHuba ustaw zgodnie z polityką projektu.
5. Dopasuj gałąź domyślną, runner, wymagane zależności systemowe oraz limity czasu. Wersje akcji zewnętrznych aktualizuj świadomie po sprawdzeniu SHA w ich repozytoriach.

## Wersje narzędzi

| Wariant | Źródło wersji | Kontrola przed instalacją |
| --- | --- | --- |
| npm | dokładna wersja w `.nvmrc` (26.15.1) i `"packageManager": "npm@11.21.3"` w `package.json` | `./.codex/check-toolchain npm` |
| pnpm | `.nvmrc` (26.15.1), dokładna wersja w `package.json`, np. `"packageManager": "pnpm@9.12.2"`, Corepack 0.37.0 | `./.codex/check-toolchain pnpm` |
| Composer | linia PHP 8.5 w `.php-version` (dopuszcza poprawki) i dokładna wersja 2.10.1 w `.composer-version` | `./.codex/check-toolchain composer` |

Uruchom kontrolę z katalogu głównego projektu z Pythonem 3. Opcjonalny argument katalogu, np. `./.codex/check-toolchain npm web`, wskazuje miejsce uruchomienia narzędzia i odczytu `package.json`. Pliki wersji pozostają w katalogu głównym. Dla pnpm zainstaluj wcześniej `npm install --global corepack@0.37.0`. Corepack może pobrać pnpm przy pierwszym użyciu.

Kontrola działa w `quick`, `verify` i akcji `setup-runtime` przed instalacją zależności projektu. Przy zmianie Node sprawdź wersję dołączonego npm. Przy zmianie Corepacka lub Composera zaktualizuj również odpowiednią akcję `setup-runtime`, a w katalogu szablonów także workflow `validate.yml`. Ponów instalację z lockfile i pełną weryfikację.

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

## Presety lokalne

Po instalacji zależności używaj tych samych nazw w każdym wariancie.

| Polecenie | Zakres |
| --- | --- |
| `./.codex/check quick` | Lint, formatowanie i typy w wariantach startowych. Projekt wpisuje swój szybki zestaw w `.codex/check-presets.json`. |
| `./.codex/check plan` | Pokazuje pliki, wybrane kontrole, obrazy oraz polecenia lokalne jako JSON. |
| `./.codex/check changed` | Uruchamia szybki zestaw i lokalne testy wybrane przez ten sam klasyfikator, którego używa CI. Dla pełnego zakresu uruchamia bramkę i pozostałe skonfigurowane testy lokalne. |
| `./.codex/check full` | Uruchamia kanoniczną bramkę `./.codex/verify`. |

`plan` i `changed` liczą różnicę od wspólnego przodka z lokalnym `origin/main` i uwzględniają bieżące pliki robocze, w tym pliki nieśledzone i nieignorowane. Odśwież ref przez `git fetch origin`, jeśli chcesz porównać zmiany z aktualną bazą. Użyj `--base origin/dev` dla PR kierowanego na `dev`. Brak wspólnej historii wybiera pełny zestaw.

W `checks` przypisz polecenia do wybranych przez projekt kontroli `playwright`, `integration` i `backup`. Nazwa `playwright` oznacza tu kategorię przeglądarkową i może uruchamiać narzędzie używane w projekcie. Pole `full_covers` zawiera kategorie wykonywane przez kanoniczną bramkę. Dzięki temu `changed` w pełnym zakresie uruchamia je raz. Własne presety dodaj w `presets`. Każde polecenie to tablica argumentów, np. `["npm", "run", "test:e2e"]`. Lista obrazów jest informacją o wyborze CI. Lokalne kontrole obrazów są możliwe jako jawnie skonfigurowane polecenia.

Do `package.json` możesz dodać aliasy `"check:quick": "./.codex/check quick"` i `"check:changed": "./.codex/check changed"`. Dla `composer.json` użyj tych samych wartości w `scripts`. W repozytoriach z produkcją warto dodać `release-check` tylko do odczytu. Powinien wiązać wynik workflowu oraz gotowość artefaktu lub wdrożenia z konkretnym SHA. Właściwe uprawnienia do wdrożenia i kontrola 10 minut pozostają w procesie CI/CD.

## Od pierwszego PR do zielonego main

Celem jest **poniżej 10 minut do zielonego `main`**, licząc od otwarcia
najwcześniej otwartego PR-a do `dev`, którego zmiany weszły do wydania. Gdy
repo scala PR-y bezpośrednio do `main`, czas startuje przy otwarciu tego PR-a.
Do pomiaru wliczają się kolejki runnerów, review, ponowne próby, oba scalenia
i CI na `main`. Limit `timeout-minutes` dotyczy pojedynczego joba.

Workflow `PR to green timing` wiąże PR-y do `dev` z commitami zawartymi
w PR-ze wydaniowym, podaje numer pierwszego PR-a i czas do scalenia na
`main` oraz do końca kontroli. Jeżeli repo używa innej gałęzi integracyjnej,
ustaw `PR_TIMING_INTEGRATION_BRANCH`. Brak potwierdzonego pierwszego PR-a
oznacza niepełny pomiar. Domyślnie wynik od 10:00 daje ostrzeżenie, a nieudana
weryfikacja jest raportowana jako brak zielonego wyniku. Push bez
jednoznacznego powiązania z PR jest pomijany.

Po skopiowaniu bazy dopasuj nazwę workflowu i gałąź w `pr-main-timing.yml`. Domyślnie obserwowany jest workflow `CI` na `main`. Jeśli projekt ma kilka obowiązkowych workflowów po scaleniu, użyj jako źródła pomiaru jednego workflowu, który kończy się dopiero po wszystkich wymaganych kontrolach. Pomiar bazy obejmuje jedno uruchomienie CI dla danego commita.

### Automatyczna produkcja

Jeżeli repo wdraża po scaleniu automatycznie, w **mniej niż 10 minut od tego samego pierwszego PR-a** muszą zakończyć się zielone CI i produkcyjny smoke potwierdzający tę samą rewizję. Raport pokazuje czas do obu punktów. Przy ręcznym wdrożeniu mierz CI i gotowość artefaktu, a ręczną publikację odnotuj osobno.

Dodatek `templates/production` wywołuj jako ostatni job obserwowanego workflowu `CI`. Uruchamia się po pushu na domyślną gałąź, blokuje równoległe wdrożenia i porównuje gotową rewizję produkcji z zatwierdzonym SHA. W tym przykładzie joby `verify` i `tested-image` należą do projektu, a `tested-image` zwraca referencję przetestowanego obrazu.

```yaml
production:
  needs: [verify, tested-image]
  if: >-
    github.event_name == 'push' &&
    (vars.CI_SKIP_DOCS_DEPLOY != 'true' || needs.verify.outputs.documentation != 'true') &&
    (vars.CI_SKIP_INDEPENDENT_DEPLOY != 'true' || needs.verify.outputs.exclusion == '')
  uses: ./.github/workflows/production.yml
  with:
    image: ${{ needs.tested-image.outputs.image-ref }}
```

Ustaw zmienną repozytorium `PR_TIMING_PRODUCTION_JOBS` na pełną nazwę joba widoczną w Actions, np. `production / deploy`. Kilka nazw rozdziel przecinkami, jeśli workflow ma alternatywne ścieżki wdrożenia. Gdy oczekiwany job się nie wykona albo weryfikacja produkcji zawiedzie, raport sygnalizuje brak potwierdzenia. Dopasuj środowisko `production`, uwierzytelnienie i dwa skrypty projektu. `.ci/deploy-production.sh` dostaje obraz i revision. `.ci/verify-production.sh` dostaje oczekiwany revision, sprawdza gotowość działającej usługi i wypisuje tylko rzeczywisty revision. W Pages odpowiednikiem jest wdrożenie zweryfikowanego statycznego artefaktu po pomyślnym CI.

### CD ze stagingiem i promocją zestawu obrazów

Użyj `templates/production-bundle`, gdy wydanie składa się z kilku obrazów lub
przechodzi przez staging. Repozytorium projektu buduje obrazy, zapisuje ich
digesty dla wspólnego SHA, uruchamia wymagane kontrole, a następnie wywołuje
`cd-release.yml`. W osobnym workflow koordynującym, np. `Delivery`, ustaw
trigger `push` dla domyślnej gałęzi i wywołaj CI oraz CD jako osobne joby. Gdy
kontrole działają w kilku workflowach, dodaj job zbierający ich wyniki dla
tego samego SHA. Zielony wynik jednej bramki nie zastępuje pozostałych.
Poniższy fragment zakłada, że `verify-release` obejmuje wszystkie bramki,
a `release-images` zwraca ich kompletny zestaw obrazów.

```yaml
production:
  needs: [verify-release, release-images]
  uses: ./.github/workflows/cd-release.yml
  with:
    bundle: ${{ needs.release-images.outputs.bundle }}
```

Wyjście `bundle` niesie obiekt JSON z pełnym `revision` i polem `images`,
które mapuje nazwy komponentów na pełne referencje `image@sha256:…`.
Przed użyciem szablonu dopisz trzy skrypty projektu.

| Skrypt | Kontrakt |
| --- | --- |
| `.ci/stage-release.sh <manifest>` | Sprawdza komplet komponentów, uruchamia wskazane digesty na stagingu i wykonuje jego smoke test. |
| `.ci/promote-staged-release.sh <manifest>` | Potwierdza zgodność stagingu, promuje te same obrazy i realizuje procedurę rollbacku projektu przy nieudanym przełączeniu. |
| `.ci/verify-release.sh <revision>` | Sprawdza zdrowie i publiczne zachowanie produkcji. Przy sukcesie wypisuje na standardowe wyjście wyłącznie rewizję działającej wersji. |

Workflow serializuje wydania, sprawdza aktualny SHA przed stagingiem i przed
promocją oraz raportuje błąd, gdy produkcja zgłosi inną rewizję. Dostęp do
hosta, pakietów i środowiska ustaw w repozytorium projektu. Przed włączeniem
autopromocji sprawdź ścieżkę na stagingu oraz ogranicz dostęp produkcyjny
do zaufanych uruchomień z domyślnej gałęzi. Migracje i zmiany konfiguracji
obsłuż zgodnie z runbookiem projektu.

W `pr-main-timing.yml` obserwuj koordynator `Delivery` i ustaw
`PR_TIMING_PRODUCTION_JOBS=production / deploy`. Raport poda wynik CI przed
produkcją oraz pełny czas do smoke testu tego samego wydania. Nie uruchamiaj
drugiej produkcyjnej ścieżki dla tego samego pushu.

### Selektywne wydanie z potwierdzeniem komponentów

Ten wariant jest opcjonalny. Używa `templates/base`, wybranego wariantu
runtime, konfiguracji `.github/ci-images.json` z `templates/docker-smoke`
oraz `templates/production-bundle`. Zachowaj nazwy `ci.yml`, `verify`,
`production` i gałąź `main` albo zmień również selektory dowodów i testy.
Nie uruchamiaj równolegle starego automatycznego CD.

W istniejącym `jobs` w `.github/workflows/ci.yml` dopisz poniższe zadania.
Przykład zakłada, że `verify` obejmuje wszystkie obowiązkowe kontrole.
Dodaj pozostałe wymagane zadania do `needs` produkcji. Przygotowanie obrazów
działa równolegle z CI na zaufanym pushu. Opublikowanie kandydata w rejestrze
nie zatwierdza jego wdrożenia.

<!-- selective-delivery -->
```yaml
  release-images:
    if: github.event_name == 'push'
    permissions:
      contents: read
      actions: read
      packages: write
    uses: ./.github/workflows/release-images.yml
  production:
    needs: [verify, release-images]
    if: >-
      github.event_name == 'push' &&
      (vars.CI_SKIP_DOCS_DEPLOY != 'true' || needs.verify.outputs.documentation != 'true') &&
      (vars.CI_SKIP_INDEPENDENT_DEPLOY != 'true' || needs.verify.outputs.exclusion == '')
    uses: ./.github/workflows/cd-release.yml
    with:
      bundle: ${{ needs.release-images.outputs.bundle }}
      record-release: true
```

| Zmienna repozytorium | Kiedy włączyć |
| --- | --- |
| `CI_SKIP_INDEPENDENT_DEPLOY=true` | Pomija przygotowanie wydania i promocję przy zmianach wyłącznie w raportowaniu czasu CI lub w osobno wdrażanych katalogach. Wymaga warunków z powyższego przykładu. |
| `CI_ISOLATE_COMPONENTS=true` | Wymaga potwierdzenia pochodzenia i stanu komponentów spoza częściowego wydania. Włącz po pierwszej pełnej publikacji z manifestem i sprawdzeniu inspektora na obu środowiskach. |
| `CI_SKIP_DOCS_DEPLOY=true` | Po sprawdzeniu, że dozwolone pliki Markdown nie są wejściem aplikacji. Dokumentacja z własną regułą testową lub wejściem obrazu nie korzysta ze skrótu. Domyślne `paths: ["."]` w konfiguracji obrazu obejmuje wszystko. |
| `CI_REUSE_PR_CHECKS=true` | Jeśli kontrole PR i pushu są równoważne, a kolejne joby nie wymagają produktów ubocznych z `verify`. Skrót obejmuje tylko bazowe `verify`. Zostaw wyłączony dla kontroli zależnych od czasu, sekretów lub środowiska produkcji. |
| `PR_TIMING_REQUIRED_JOBS=production / deploy` | Dla automatycznego CD. Wskaż wszystkie obowiązkowe pełne nazwy, rozdzielone przecinkami. Dotychczasowe `PR_TIMING_PRODUCTION_JOBS` nadal oznacza alternatywy. |
| `PR_TIMING_ENFORCE=true` | Po sprawdzeniu pomiaru. Niepełny dowód albo czas od 10 minut powoduje błąd osobnego raportu. Raport nie wycofuje wdrożenia. |

Pomiar uruchamia się po zakończeniu koordynatora. Potwierdzona dokumentacja
bez CD nie jest liczona jako wydanie produkcyjne. W bazie samo ustawienie
zmiennej nie zmienia samodzielnych workflowów innych dostawców. Podepnij
ich warunki do tego samego wyniku klasyfikacji.

Na PR zapisujemy w metadanych zadania potwierdzenie zgodności rodziców
i drzew. Po scaleniu wymagamy pojedynczego własnego PR, tej samej bazy,
tego samego drzewa i potwierdzonych kroków pełnego CI. Ponowienie, fork,
brak dostępu do metadanych lub niezgodność oznaczają zwykłe kontrole.
Chronione reguły scalania i przegląd zmian samych workflowów pozostają
odpowiedzialnością właściciela repozytorium.

#### GitHub Pages

Wariant `templates/pages` korzysta z klasyfikatora z `templates/base`.
Zawsze sprawdza projekt i wynik kompilacji. Przy włączonych wyłączeniach
pomija wysłanie artefaktu i publikację. Jeśli raportujesz ten workflow,
ustaw w `pr-main-timing.yml` obserwowaną nazwę `GitHub Pages` oraz wymagany
job `deploy`. Dopasuj je do lokalnych nazw po scaleniu workflowów.
Nie wyłączaj publikacji Markdown w witrynach generowanych z dokumentacji.

#### Oddzielne wdrożenia w jednym repozytorium

Najpierw zaktualizuj razem workflow bazowy, akcję `classify-impact`, jej skrypt,
raport czasu i używany wariant CD. Zmienne są domyślnie wyłączone. W repozytorium
z jednym obrazem skopiuj warunek z przykładu `production` również do zadań
przygotowujących wyłącznie wydanie. Testy obrazu wymagane w CI muszą pozostać aktywne.

W `.github/ci-impact.json` możesz dodać do istniejącego obiektu pole

```json
{"separateDeployments": ["profiles/editorial/", "services/portal/"]}
```

Wpisz tylko zagnieżdżone katalogi z końcowym ukośnikiem, obsługiwane przez
**inny proces publikacji**. Ten filtr go nie uruchamia. Jeżeli aplikacja
i portal korzystają z jednego manifestu, zamiast rozdzielać katalogi przypisz
ich ścieżki do obrazów w `.github/ci-images.json` i do reguł testów.
Wspólne biblioteki przypisz wszystkim odbiorcom.

Klasyfikator sprawdza cały zakres pushu z obiema ścieżkami przeniesionego pliku.
Wyjście `exclusion` ma wartość `timing` dla plików `.github/scripts/report-pr-main.cjs`,
jego testów `.test.cjs` i `.test.mjs` oraz `.github/workflows/pr-main-timing.yml`.
Wartość `separate` dotyczy niezależnych katalogów, również w połączeniu z raportem.
Dodanie dokumentacji do tych zmian wymaga też `CI_SKIP_DOCS_DEPLOY=true`.
Wejście obrazu ma pierwszeństwo, także przy `paths: ["."]`. Inne zmiany w CI
i nieznane pliki zachowują pełny zakres. Przy mieszanym pushu z aplikacją
selekcja obrazów wydania uwzględnia kod aplikacji, a testy widzą cały diff.
Raport wymaga potwierdzonego kroku klasyfikacji, udanego CI i jawnego
pominięcia skonfigurowanych zadań produkcyjnych.

W trybie izolacji częściowe wydanie zatrzymuje się, gdy brakuje zakresu
porównania, dowodu wcześniejszego wydania, potwierdzenia obrazu albo zgodności
niezmienionej usługi na stagingu lub produkcji. Starszy manifest bez
`revisions` jest odrzucany. Skrypt dostawcy nadal musi respektować tablicę
komponentów i kontrolować całe środowisko po wdrożeniu. Przed włączeniem
porównaj identyfikatory kontenerów przy zmianie jednej usługi i sprawdź
przypadek awarii inspektora. W razie braku dowodu uzgodnij pełne wydanie
po sprawdzeniu zaległych zmian. Wyłączenie izolacji przywraca domyślną
możliwość pełnego wdrożenia.

#### Umowa ze skryptami projektu

Nowy manifest ma `revision` wydania, pełne referencje `images` po digescie
i `revisions` z SHA źródłowym każdego obrazu. Zbiory kluczy muszą być równe.
Bez `revisions` pozostaje starszy interfejs. Przed przejściem na nowy format
wdróż obsługę obu formatów w projekcie. Skrypty uruchamiane przez Bash
zwracają wynik na stdout, a diagnostykę na stderr. Nie wypisuj sekretów.

| Skrypt w `.ci/` | Obowiązek dostawcy |
| --- | --- |
| `build-component.sh <nazwa> <SHA>` | Zbuduj, przetestuj i opublikuj wskazany komponent. Wypisz wyłącznie `repozytorium@sha256:…`. Uwierzytelnienie i ewentualny dostęp do pakietów skonfiguruj w projekcie. |
| `verify-image.sh <nazwa> <referencja> <SHA źródła>` | Potwierdź zgodność repozytorium obrazu z nazwą, dostępność digestu w rejestrze, platformę i pochodzenie. Kod 0 pozwala na użycie obrazu. Brak skryptu, błąd lub przekroczenie 30 s wymusza budowę. |
| `inspect-components.sh <staging lub production> <manifest>` | Opcjonalnie zwróć aktualny stan, niezależnie dla każdego środowiska. Przykład poniżej. |
| `stage-release.sh <manifest> <tablica JSON>` i `promote-staged-release.sh <manifest> <tablica JSON>` | Zastosuj wskazane komponenty i odnotuj numer wydania. Dla `[]` zachowaj kontenery. Zweryfikuj wymagany zestaw usług, zależności, migracje i aktualność stanu przed zmianą. Zablokuj równoległe zmiany na hoście. |
| `verify-release.sh <SHA wydania> <staging lub production> <manifest>` | Sprawdź stan usług i wersje uruchomionych obrazów, wykonaj właściwe testy, na produkcji również publiczny smoke. Zwróć pełny JSON rzeczywiście zaobserwowanego wydania. Samo przepisanie wejściowego manifestu unieważnia kontrolę. |
| `prepare-smoke.sh` | Opcjonalnie przygotuj narzędzia testowe w trakcie stagingu. Nie przełączaj ruchu. Błąd zatrzyma promocję. |

Przykładowy wpis inspektora dla jednego komponentu po skróceniu wartości do prezentacji:

```json
{"web":{"image":"registry/web@sha256:…","revision":"…","healthy":true,"configMatches":true,"serviceMatches":true}}
```

Porównuj rozwiązane ustawienia, wersje sekretów, wolumeny, sieci i zależności
z zaakceptowaną konfiguracją konkretnej instancji. Losowa ścieżka robocza
nie powinna zmieniać wyniku. Nie przechowuj treści sekretów. Brak inspektora
lub wadliwy odczyt uruchamia pełne wdrożenie. Brak wpisu konkretnej usługi
w prawidłowym raporcie wymusza aktualizację tej usługi.

Pierwsze wydanie buduje komplet. Późniejsze szukają zatwierdzonego manifestu
w udanym pushu do `main` dla poprzedniego SHA. Można cofnąć się przez
najwyżej dziesięć kolejnych commitów dokumentacji lub włączonych wyłączeń CD. Wymagany jest
udany krok zapisu po odbiorze produkcji. Artefakt wygasa po siedmiu dniach.
Brak historii lub artefaktu oznacza budowę. Nieznana zmiana uruchamia pełne
kontrole i budowę wszystkich obrazów.

Przed włączeniem produkcji sprawdź na stagingu dokumentację, zmianę jednego
komponentu, zmianę wspólnej zależności, niezgodność konfiguracji, utratę
artefaktu i błędny smoke. Zapisz czasy, identyfikatory kontenerów i digesty.
W razie problemu wyłącz opcjonalne zmienne, wycofaj wywołania selektywnego
wydania i przywróć poprzedni koordynator z pasującym interfejsem skryptów.
Rollback produkcji pozostaje w procedurze projektu.

### Jak skracać ścieżkę krytyczną

- Uruchamiaj niezależne joby na równoległych runnerach. Lint, testy jednostkowe, audyt, niezależne integracje i budowa artefaktu mogą działać jednocześnie, jeśli nie potrzebują nawzajem wyników. Ustawiaj `needs` tylko tam, gdzie job odbiera artefakt lub wymaga wyniku poprzedniego etapu.
- Podziel długie testy przeglądarkowe lub integracyjne na shardy osobnych runnerów. Użyj jednego joba agregującego wyniki i raporty, tak jak dzielone kontrole w IT PP Solutions. Dla niezależnych obrazów użyj macierzy jak w dodatku Docker smoke. Uwzględnij faktyczną liczbę dostępnych runnerów i czas ich kolejki.
- Buduj raz i promuj przetestowany artefakt. Pages publikuje przetestowany `dist`. Dla obrazów użyj tego samego digestu, który przeszedł kontrole na zgodnym drzewie źródeł. CASN sprawdza zgodność dowodu z PR z drzewem po scaleniu i wykonuje pełną ścieżkę, gdy brakuje zgodnego dowodu.
- Cache zależności wiąż z lockfile’em, a warstwy obrazów z obrazem i platformą. Anuluj wyłącznie zastąpione przebiegi PR. Utrzymuj kolejkę wdrożeń produkcyjnych bez anulowania wdrożenia w toku.
- Zmierz otwarcie pierwszego PR-a do `dev` → scalenie na `main` → koniec CI i gotowa produkcja. Analizuj czas oczekiwania na runnera i najdłuższy łańcuch zależności przed dalszym dzieleniem jobów.

### Dobór kontroli do zmiany

Wspólna bramka jakości działa dla każdego PR i publikuje plan w podsumowaniu joba `verify`. Klasyfikator porównuje bazę PR z testowanym commitem, a na `push` używa poprzedniego i nowego commita. Przeniesienie pliku uwzględnia obie ścieżki.

- W `.github/ci-impact.json` wpisz pliki dokumentacji, które nie zasilają żadnego artefaktu, i reguły `paths` → `checks`. Dostępne kontrole to `playwright`, `integration` i `backup`. Wskaż też wszystkich konsumentów współdzielonego kodu, np. reguła dla klienta API może wybrać Playwright i integracje.
- Wpis ścieżki zakończony `/` obejmuje katalog. Pozostałe wpisy oznaczają dokładne nazwy plików. Reguły dla wszystkich pasujących ścieżek sumują się. Nieznana ścieżka, brak pełnego diffu, zmiana workflowu, lockfile’a lub konfiguracji kontenerów uruchamia pełny zestaw wdrożonych dodatków. Uruchomienia ręczne i harmonogramowe też wybierają pełny zakres.
- Przy Dockerze wpisz w `.github/ci-images.json` pozycję dla każdego obrazu. `paths` musi obejmować wszystkie jego wejścia, w tym współdzielone biblioteki. `context`, `dockerfile`, `port` i `health_path` opisują uruchomienie smoke testu. Starter zawiera jeden obraz z kontekstem `.`. Klasyfikator wybiera obrazy do budowy i sprawdzenia. Dodatek container publikuje ręcznie. Opcjonalne wydanie selektywne publikuje kandydatów po pushu na main.
- Dla istniejącej kopii zaktualizuj bazę razem z używanymi dodatkami. Błędna konfiguracja kończy weryfikację błędem.

| Zmiana | Dodatkowe kontrole na PR | Obrazy |
| --- | --- | --- |
| Dokumentacja i ADR poza ścieżką budowania | Wspólna bramka wystarcza. | Brak. |
| Frontend, routing lub wspólna biblioteka UI | Scenariusze Playwright, zależnie od reguł także integracje. | Obrazy korzystające ze zmienionych plików. |
| API, uprawnienia, płatności, zadania lub webhooki | Testy integracyjne dotkniętych usług i kontraktów oraz scenariusze przeglądarkowe, jeśli obejmują zmianę. | Obrazy usług i workerów korzystających ze zmienionego kodu. |
| Schemat bazy i migracje | Testy integracyjne i odtworzenie syntetycznej kopii z asercjami. | Obrazy korzystające ze zmienionego schematu. |
| Workflowy, konfiguracja wspólna lub niepełny diff | Wszystkie wdrożone dodatki. | Wszystkie skonfigurowane obrazy. |

Dodatki używają `ci-impact.yml` i obsługują `workflow_call`. Jeżeli zielone `main` ma czekać na dany dodatek, wywołaj go jako job z `ci.yml`, np. `uses: ./.github/workflows/docker-smoke.yml`. Usuń wtedy powielający się trigger dla tego samego zdarzenia. W ten sposób pomiar 10 minut obejmie także wybrane cięższe kontrole.

## Dodatki

| Katalog | Kiedy wybrać | Co dopasować |
| --- | --- | --- |
| `templates/playwright` | Przeglądarkowe E2E jako reusable workflow dla wariantów Node. | Dodaj Playwright jako zależność głównego pakietu i skonfiguruj Chromium, raport HTML oraz start aplikacji w `playwright.config.*`. Przy kilku wywołaniach podaj odrębne `artifact-suffix` i, jeśli potrzeba, różne `project`. Opcjonalny skrypt `.ci/playwright-cleanup` musi być wykonywalny. |
| `templates/integration` | Dodatkowe testy integracyjne wskazane przez klasyfikator. | Dodaj `.ci/test-integration.sh` uruchamiający właściwe testy i potrzebne usługi testowe dla projektu. |
| `templates/pages` | Publikacja statycznej strony z przetestowanego artefaktu dla wariantów Node. | Ustaw GitHub Actions jako źródło Pages i skonfiguruj środowisko `github-pages`. Skrypt `build` ma utworzyć `dist/` i zweryfikować gotowe wyjście, np. uruchamiając na nim smoke test. Dostosuj ścieżkę i gałąź dla innego układu. |
| `templates/container` | Ręczne publikowanie obrazów z gałęzi domyślnej do GHCR. | Dodaj `Dockerfile` i `.dockerignore` oraz sprawdź uprawnienia pakietu. Artifact `image-ref` podaje pełne `image@sha256:…` dla osobnego wdrożenia. Workflow uruchamia weryfikację przed publikacją obrazu. |
| `templates/production` | Automatyczne wdrożenie przetestowanego obrazu po zielonych kontrolach. | Podłącz z `CI`, przekaż digest, dopasuj skrypty dostawcy, środowisko i nazwę joba dla raportu. |
| `templates/production-bundle` | CD ze stagingiem, promocją zestawu digestów i publicznym smoke testem. | Podepnij bramkę dla tego samego SHA, trzy skrypty dostawcy i raport czasu koordynatora. |
| `templates/npm-docker-prune` | Opcjonalny Dockerfile dla npm workspaces. Ogranicza manifesty i lockfile do aplikacji budowanej w obrazie oraz jej zależności. | Dopasuj nazwę workspace’u, pliki uruchomieniowe i port. Zobacz [sprawdzenie cache i smoke test](#dockerfile-z-turbo-prune-dla-npm). |
| `templates/docker-smoke` | Zbudowanie obrazu i sprawdzenie gotowości na PR, po zmianie `main` i ręcznie. | Ustaw obrazy, port i ścieżkę gotowości w `.github/ci-images.json`. Aplikacja ma wystartować z testową konfiguracją i zwrócić HTTP 2xx. Skrypt wystawia port tylko na loopback i sprząta testowy kontener. Lokalnie uruchom `SMOKE_PORT=8080 SMOKE_PATH=/health bash .ci/docker-smoke.sh`. |
| `templates/backup-restore` | Próbne odtworzenie kopii PostgreSQL na PR, ręcznie i we wtorki o 03:29 UTC. | Dopasuj `POSTGRES_IMAGE` do wersji projektu oraz rozszerz `.ci/backup-seed.sql` i `.ci/backup-verify.sql` o syntetyczne dane i asercje projektu. Domyślnie workflow uruchamia `pg_dump` i `pg_restore` w dwóch świeżych kontenerach bez sieci. Lokalnie uruchom `bash .ci/backup-restore.sh`. |

Próba odtworzenia potwierdza odczyt danych z testowej kopii. Harmonogram, retencja, dostęp do magazynu i odtworzenie rzeczywistej kopii należą do procedury operacyjnej projektu.

Pipeline wdrożenia projektu powinien pobrać dokładny digest, sprawdzić gotowość uruchomionej wersji i stosować zasady danego środowiska. Wzorce odzwierciedlają wspólną bramkę z `wizytowka`, Pages z `italy`, publikację obrazów po digescie z `casnnext` oraz reuse E2E z części IT PP Solutions.

## Dockerfile z turbo prune dla npm

Skopiuj pliki z `templates/npm-docker-prune` do katalogu głównego monorepo. Jeśli masz już reguły ignorowania, scal je z `Dockerfile.dockerignore`, który dla tego Dockerfile ma pierwszeństwo. Zachowaj `package-lock.json`. Przykład buduje `@example/web` w `apps/web`, uruchamia `apps/web/dist/server.cjs` i kopiuje współdzielone pakiety z `packages/`. Dopasuj te ścieżki, port i pliki potrzebne przy budowie oraz starcie. Aplikacja powinna nasłuchiwać na `0.0.0.0` i udostępniać endpoint gotowości. Sprawdź, czy `npm ci` akceptuje okrojony lockfile projektu, zwłaszcza gdy używasz `overrides` lub zależności `file:`. Reguły przykładu wykluczają `.npmrc`. Dane dostępu do prywatnego rejestru przekaż jako sekret BuildKit.

**Cache.** Zbuduj obraz, zmień zależność w workspace spoza grafu aplikacji za pomocą npm i powtórz polecenie na tym samym builderze. W logu drugiego buildu oba kroki `npm ci` oraz `npm run build` powinny mieć status `CACHED`. Na świeżym runnerze taki wynik wymaga przywrócenia cache warstw.

```bash
docker build --progress=plain -t monorepo-web:local .
```

**Smoke test.** Po dołączeniu `templates/docker-smoke` użyj istniejącego skryptu. Dostosuj port oraz ścieżkę gotowości do projektu.

```bash
SMOKE_PORT=8080 SMOKE_PATH=/health bash .ci/docker-smoke.sh
```

[Turborepo, prune](https://turborepo.dev/docs/reference/prune) · [Docker, cache buildu](https://docs.docker.com/build/cache/optimize/)

## Kopia a współdzielenie

Dla własnego projektu skopiuj wybrane pliki. Aktualizacja katalogu szablonów wymaga wtedy PR w projekcie. Reusable workflow Playwright jest gotowy do lokalnego wywołania w obrębie projektu.

## Weryfikacja katalogu

Wymaga wersji Node, npm, Corepacka, PHP i Composera z tabeli powyżej oraz Git, Python 3, `actionlint`, Dockera i `curl`. Polecenie `./.codex/verify` sprawdza workflow katalogu, testuje hook Stop i składa trzy warianty wraz z pasującymi dodatkami w tymczasowych repozytoriach. Warianty przechodzą instalację z lockfile’a oraz sprawdzenia poprawnej i błędnej konfiguracji. Testy klasyfikatora używają rzeczywistych commitów Git i sprawdzają wyjścia dla workflowów. Testy dodatków uruchamiają obraz HTTP z wybranego kontekstu i odtwarzają dane w dwóch kontenerach PostgreSQL. Publikacja Pages i obrazów wymaga osobnego testu w repozytorium konsumenta.

## Wspólne workflowy

W zadaniu z uprawnieniami `contents: read` użyj
`uses: przemekp95/pipeline-templates/.github/workflows/ci-policy.yml@SHA`.
Zastąp SHA pełnym identyfikatorem commitu wydania i dodaj komentarz `# v1.0.0`.
Włącz aktualizacje Dependabota dla `github-actions` w katalogu `/` co tydzień.
Kontrola sprawdza składnię YAML, powtórzone klucze, przypięcie katalogu i harmonogram.
Wyjątek ignore w tym repo dotyczy wyłącznie wewnętrznych odwołań między wydaniami.
Przy wydaniu przypnij obie akcje do sprawdzonego commitu przed oznaczeniem workflowów.

Do raportowania po zakończeniu produkcyjnego push użyj analogicznie
`pr-timing.yml` w zdarzeniu `workflow_run` ograniczonym do gałęzi produkcyjnej.
Dodaj odczyt `actions` i `pull-requests`. Repozytorium musi dostarczać
`.github/scripts/report-pr-main.cjs` eksportujący funkcję przyjmującą
`{github, context, core, integrationBranch, productionJobs}`. Opcjonalne wejścia
`integration-branch` i `production-jobs` (lista oddzielona przecinkami)
nadpisują lokalne wartości domyślne. Nie przekazuj sekretów.
Obie akcje z katalogu actions można też wywołać wprost po checkout na Ubuntu.
Raport uruchamiaj wyłącznie z zaufanego kodu gałęzi domyślnej.

## Signed KVM lint pilot

A private caller can invoke `.github/workflows/kvm-lint.yml` at a reviewed
full commit SHA with read-only contents permission. Set the caller variable
`KVM_LINT_PUBLIC_KEY` to a dedicated OpenSSH Ed25519 public key. Keep its
private counterpart outside the guest. No runner registration or shared
secret is required. Only use this pilot for a trusted main branch.

Pass strings `issued` (Unix seconds), `result` (success or failure) and
`signature` (base64 of the armored OpenSSH signature). Sign the UTF-8 bytes
`v1|owner/repo|refs/heads/main|commit-sha|issued|result` without a newline
using namespace `kvm-lint`. Version 1 covers npm ci with lifecycle scripts
disabled and `./.codex/verify --lint` using the pinned project toolchain.
A receipt is reusable for the same commit for 15 minutes. A valid failure
fails the job. Omit the inputs for hosted execution. Missing, invalid or
expired receipts trigger hosted lint. Verification still consumes hosted
time. Leave mandatory checks in place during the pilot.

## Signed pull request checks

Call `.github/workflows/kvm-pr.yml` at a reviewed full commit SHA with
`contents: read` and `statuses: read`. Configure the caller variable
`KVM_LINT_PUBLIC_KEY` as above. The single hosted job reads commit statuses
without checking out code. Use only on private, same-repository, non-draft
`pull_request` events targeting main in a user-owned repository. Only the
owner and Dependabot (ID 49699333) are trusted. The PR author, event
sender, actor and triggering actor must all be the same account.

For each of `lint`, `routing1`, `routing2`, `editorial`, `web1` through `web3`
and `core1` through `core3`, publish a status
on the synthetic merge commit under `nucbox/<task>`. Set its description
to decimal Unix seconds and sign the following UTF-8 bytes without a
trailing newline in OpenSSH namespace `kvm-pr`.

```text
v2|owner/repo|pr-number|head-sha|base-sha|merge-sha|run-id|run-attempt|task|state|unix-seconds
```

Append the padded URL-safe base64 of the entire armored signature to
`https://github.com/owner/repo/actions/runs/run-id#` as the target URL.
The gate reads the latest 100 statuses every five seconds and takes the
newest valid signature per task for this attempt, at most 900 seconds old.
A signed `pending` in the first 35 seconds extends polling to at most
270 seconds total, with a hard stop at 285 seconds. Ten final results
end polling immediately. A verified failure remains binding even if later
polls omit the status or the API becomes unavailable.

To avoid blocking the PR during local processing or infrastructure failure,
publish notifications as GitHub status `success` with description
`running:<unix-seconds>` or `hosted:<unix-seconds>`. Sign the logical state
`pending` or `error` respectively and the bare decimal timestamp. Neither
notification counts as a successful test.

Read the four non-coverage workflow outputs independently. Require
`success` to skip a hosted task and fail its required check on `failure`.
For `hosted` (including signed `error`), unexpected or absent outputs,
or a failed gate, run the original hosted check. Use `always()` with a
cancellation guard in dependent jobs so a failed gate cannot skip checks.

### Restoring coverage shards

For each successful web or core shard, store a gzip-compressed UTF-8 JSON
object as an unreferenced Git blob in the private caller repository.
Use exactly two fields, for example
`{"task":"web1","files":{"blob-1.json":"[[\"1\",\"2\",\"3\",null,1,\"4\"],\"4.0\",[],[],{}]"}}`. Report values are JSON
text. Web shards contain one matching `blob-N.json` array with a six-item first entry. Core shards
contain 1–4000 `coverage-N-N-N.json` objects with a `result` array, where
each N is decimal. At least one V8 result array must contain script coverage. Web shards allow 20 MiB compressed and 192 MiB expanded.
Core shards allow 48 MiB compressed and 320 MiB expanded. Keep credentials and sensitive data out of reports.

For these six successes use `unix-seconds:blob-id:sha256` as both the status
description and the final signed field. Encode the Git blob ID and SHA-256
of compressed bytes as 40 and 64 lowercase hex characters respectively.
The gate emits `blob-id:sha256` for verified successes. Bare success cannot
replace a coverage run. Failures and notifications use the regular format.

Before checkout or project code, invoke `actions/restore-coverage` at the
same reviewed commit as the gate. Pass the fixed shard name as `task`,
its matching trusted workflow output as `receipt` and `${{ github.token }}`
as `token` with contents read permission. Never pass a receipt directly
from the PR. The action relies on the gate for signature verification.
A signed failure fails the step. Only when
`steps.restore.outputs.restored == 'true'`, use the absolute directory
`${{ steps.restore.outputs.path }}` with the caller's pinned
`actions/upload-artifact` step and original artifact name. Require files.
Otherwise run the original hosted shard and upload its normal reports.
Missing or inaccessible blobs also trigger this fallback.

### Service and image checks

Call `.github/workflows/kvm-services.yml` at a reviewed commit SHA with the
same permissions, public key and v2 receipts as the PR gate. Supply one
required `group` input per call.

- `e2e` covers postgres, redis, corebrowser1, corebrowser2, suppbrowser1,
  suppbrowser2 and suppbrowser3.
- `images` covers dockerweb, dockereditorial and dockerqes.

The gate waits up to 45 seconds for receipts. Signed pending work extends
the total wait to 900 seconds. Read the `results` JSON object by task name.
Skip the corresponding hosted check only on `success`. Fail that check on
`failure`. Run the hosted check on `hosted`, missing output or gate failure.
Keep downstream checks eligible after gate failure with a cancellation guard.

### Nightly checks

Call `.github/workflows/kvm-nightly.yml` at a reviewed full commit SHA with
`statuses: read`, `KVM_LINT_PUBLIC_KEY` and required input `mode` set to
`smoke` or `full`. Only scheduled and manually dispatched runs on a private
repository's main branch qualify. The gate never checks out caller code.
Skip the hosted check only for output `result` equal to `success`. Fail the
check on `failure`. Run hosted on `hosted`, missing output or gate failure.

Publish context `nucbox/nightly-{mode}` on the run SHA. Sign the following
bytes without a trailing newline in OpenSSH namespace `kvm-nightly`.

```text
v1|{repo}|{sha}|{run_id}|{attempt}|{event}|{mode}|{state}|{epoch}
```

Append the padded URL-safe base64 signature to
`https://github.com/{repo}/actions/runs/{run_id}#`. Use a 10-digit Unix
timestamp at most 120 seconds old as the description for success and failure.
Transport signed pending and error states as success with descriptions
`running:{epoch}` and `hosted:{epoch}` respectively. A verified failure
wins within the latest 100 statuses. The gate waits up to 55 seconds.
Only a manual run with verified pending work can extend the total to 50 minutes.
