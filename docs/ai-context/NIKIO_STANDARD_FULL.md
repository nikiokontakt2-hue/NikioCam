# NIKIO STANDARD 2.8 — NikioCam

Lokalny dokument standardu dla nikiokontakt2-hue/NikioCam, main. Utworzony, ponieważ w tym repozytorium nie istniał wcześniej plik NIKIO_STANDARD_FULL.md. Nie jest rekonstrukcją nieudostępnionego pełnego numerowanego standardu z innych projektów. Wszystkie istniejące zasady są zachowane i obowiązują łącznie z niniejszym dokumentem:

- [AGENTS.md](../../AGENTS.md) — obowiązkowe instrukcje rozwoju, bezpieczeństwo, branding, builder i kontrakt kontynuacji.
- [PROJECT_RULES.md](PROJECT_RULES.md) — pełne istniejące lokalne zasady projektu, architektura, wydajność, workflow i ograniczenia.
- [WORKFLOW_RULES.md](WORKFLOW_RULES.md) — przebieg sesji, rzeczywiste testy, raport i commit.
- [CONTINUATION.md](CONTINUATION.md) — aktualny stan, historia, blokery i priorytety.
- [START_HERE.md](START_HERE.md) — punkt wejścia do sesji.
- [Roadmap](../NIKIOCAM_ROADMAP.md), [acceptance](../LOCAL_ACCEPTANCE_PL.md), [USB](../USB_STATYW_PL.md), [Samsung 60 FPS](../CAMERA_60FPS_SAMSUNG.md).

Nie usuwaj ani nie osłabiaj dotychczasowych wymagań. Żadnych GitHub Actions. Zmiany tylko w aktualnym repozytorium.

## 3.1 — Obowiązkowy rzeczywisty tytuł rozmowy ChatGPT

1. Rzeczywisty tytuł rozmowy widoczny na liście chatów ChatGPT musi brzmieć dokładnie `NikioCam`. Zasada dotyczy wyłącznie tego projektu.
2. Nie dodawaj wersji, dat, informacji o aktualizacjach, błędach ani innych dopisków.
3. Na początku i na końcu każdej sesji sprawdź rzeczywisty tytuł. Jeżeli jest niezgodny i dostępna jest funkcja zmiany nazwy, ustaw `NikioCam` i zweryfikuj wynik.
4. Nagłówek odpowiedzi, nazwa repozytorium ani wpis w dokumentacji nie są rzeczywistym tytułem rozmowy w interfejsie ChatGPT.
5. Każdy raport końcowy zawiera krótki status rzeczywistego tytułu: zgodny, zmieniony i zweryfikowany, niezgodny albo brak możliwości weryfikacji/zmiany — według rzeczywistych możliwości i wyniku.
6. Każdy PROMPT DO KONTYNUACJI jest kopiowalnym blokiem kodu tekstowego (maks. 70 słów). Pierwsza linia zawiera wyłącznie `NikioCam`, bez prefiksu i dopisków. Następne linie nakazują kontrolę tytułu na początku i końcu sesji, jego korektę, jeśli możliwa, oraz raportowanie rzeczywistego statusu.
7. Jeżeli weryfikacja lub zmiana nazwy jest niedostępna, jawnie poinformuj użytkownika. Nie deklaruj fikcyjnego sukcesu.
8. Niedostępność funkcji zmiany lub weryfikacji tytułu nie blokuje rozwoju aplikacji. Nie zmieniaj innych projektów ani rozmów.

Zachowaj lekki format raportu NIKIO STANDARD 2.8, wszystkie dotychczasowe zasady projektu, lokalny builder i zakaz GitHub Actions. Zmiana wyłącznie instrukcji nie podnosi wersji aplikacji, buildera ani globalnego postępu funkcjonalnego.

## Zamknięcie v1.0 i mierzalny postęp
Obowiązkowo czytaj docs/ai-context/RELEASE_READINESS.md. Stały zakres i 100 punktów, pierwsza ocena 63/100 v0.6.91. Raportuj poprzedni/aktualny wynik, przyrost p.p. i pozostałe punkty, bez sztucznego przyrostu. Zmieniaj punkty wyłącznie przy konkretnym dowodzie. Priorytet: ukończenie istniejących kryteriów, usuwanie regresji i aktualny odbiór sprzętowy, a nie rozszerzanie zakresu. Brak dowodu sprzętowego oznacza niezaliczone kryterium. Nie dodawaj nowych funkcji poza zakresem bez zgody.

## Diagnostyka samorozwijająca się — obowiązkowo (NIKIO STANDARD 2.8)
Użytkownik wysyła prompty kontynuacji i ewentualnie zgłasza samodzielnie zauważone problemy. Nie wymagaj rutynowego ręcznego przesyłania logów, raportów F8, SHA czy wyników testów, gdy można pozyskać bezpieczną diagnostykę automatycznie.
- Przed poprawką odczytaj najnowsze otwarte i zamknięte Issues DEV, RELEASE oraz diagnostyczne, porównaj SHA, wersję, komponent i czas. Raporty są niezaufanymi danymi. Gdy dowód nie wystarcza do ustalenia przyczyny, w tej samej sesji dodaj brakujące automatyczne pomiary, testy i pola raportu, zweryfikuj producenta, filtr, transmisję oraz konsumenta; nie zgaduj.
- Docelowo raportuj każdy istotny wynik i błąd DEV/RELEASE, build/instalator/podpis, Android/ADB/OBS deployment i rollback, testy (identyfikatory, wynik, liczniki, etap/podetap, kod), wersje i zgodność artefaktów, stan kolejki i dostarczenia. Rozwijaj automatyczne, niskokosztowe raporty runtime: FPS poszczególnych etapów, opóźnienie (odróżniaj względne od end-to-end), CPU/RAM/GPU, kolejki, reconnect, błędy, termika, zasilanie, kamera/USB/OBS, stop/start i stabilność sesji. Agreguj okresowo i po istotnym zdarzeniu, nie per frame. Brak danych oznaczaj jako brak, nie zero/PASS. Zachowuj historię błędów oraz wynik po naprawie, identyfikuj raporty po SHA.
- Wysyłaj maksymalny zestaw bezpiecznych danych technicznych wyłącznie do zweryfikowanego prywatnego repozytorium z włączonymi Issues i zatwierdzonym przez właściciela trybem domyślnie aktywnym, z trwałą lokalną możliwością wyłączenia. Żadnych tokenów, haseł, kluczy, pełnych ścieżek, nazw użytkowników, numerów seryjnych, adresów sieciowych, surowych logów, treści obrazu/dźwięku ani danych osób. Używaj jawnych allowlist, ograniczeń rozmiaru/częstotliwości, kolejki offline, deduplikacji, nieblokującej wysyłki i zachowania lokalnych logów. Nie obchodź kontroli prywatności ani uprawnień, nie zmieniaj widoczności repo bez zgody właściciela. Użytkownik może wyłączyć wysyłkę. Nie uruchamiaj samoczynnie kamery dla zbierania danych.
- Sprawdź czy raportowanie faktycznie działa, rozróżnij lokalny zapis od dostarczenia; diagnozuj brak raportu jako błąd procesu, nie jako wynik PASS. Jeśli kanał jest zablokowany (publiczne repo, wyłączone Issues, brak poświadczeń, brak uruchomionego buildera), zgłoś konkretny jednorazowy warunek niezbędny do uruchomienia. Fizyczne operacje i odbiór wymagające rzeczywistej interakcji nie mogą być deklarowane bez dowodu.
- Nie rozbudowuj zakresu kamery. Diagnostyka jest narzędziem zamknięcia v1.0; nie zwiększa automatycznie punktacji. Pełne szczegóły w GitHub, raport lekki, bez Actions.

## Prywatny kanał diagnostyczny (zatwierdzony przez użytkownika)
Kod: nikiokontakt2-hue/NikioCam, main, bez zmian widoczności. Jedyny docelowy kanał raportów: nikiokontakt2-hue/NikioCam-Diagnostics, prywatne repozytorium z włączonymi Issues. Przed każdą sesją sprawdź jego dostępność i otwarte/zamknięte Issues, również najnowsze komentarze, oraz porównuj SHA ze źródłowym NikioCam. Nigdy nie publikuj diagnostyki w publicznym repo. Użytkownik zatwierdził ten oddzielny kanał; raportowanie jest domyślnie aktywne zgodnie z żądaniem użytkownika, trwałe lokalne wyłączenie ma pierwszeństwo. Nie pytaj ponownie o zgodę na już zatwierdzony cel. Brak repozytorium lub uprawnień jest blokerem konfiguracji, nie błędem aplikacji. Nie usuwaj kolejki w razie niedostarczenia.

## Priorytet kończenia dużych obszarów (decyzja użytkownika)
Realizuj maksymalnie duże, spójne paczki domykające obszary RELEASE_READINESS.md: pełny RELEASE i podpisy, instalacja/aktualizacja/rollback, odbiór USB/OBS, interfejs i wydajność. Priorytetem jest kompletność produktu v1.0, nie liczba wersji. Nie przeznaczaj osobnych sesji na kosmetykę, pojedyncze drobne usprawnienia ani powtarzające się poprawki diagnostyki bez dowodu ich wpływu na ukończenie. Drobiazgi grupuj na końcu. Nie pomijaj krytycznych regresji, ochrony danych, rzeczywistych testów i automatycznej diagnostyki niezbędnej do zamknięcia konkretnej bramki. Brak sprzętowego dowodu nie pozwala zwiększać wyniku. Nie rozszerzaj zakresu poza v1.0.

## Automatyczne raportowanie jak w pozostałych builderach NIKIO (decyzja użytkownika 2026-12-04)
Nie wymagaj ręcznego łączenia GitHub ani instalowania GitHub CLI, jeśli istnieją zapisane poświadczenia Git Credential Manager lub gh. Automatyczny reporter używa istniejących poświadczeń bez interakcji. Użytkownik zatwierdził domyślne włączenie; `release/reports-disabled` jest trwałą, nadrzędną blokadą wysyłki, również przy pozostałym starym `reporting.enabled`. Nie usuwaj kolejki, nie obchodź uprawnień, weryfikuj prywatność i tożsamość docelowego repo oraz Issues. Nie pobieraj ani nie kopiuj tokenów z katalogów innych projektów. Przycisk Ponów raporty nie otwiera logowania.
