# NikioCam — zamknięty zakres v1.0 i globalny postęp

Pierwszy audyt v0.6.91: **63/100 = 63%**, pozostało **37%**. Poprzedni pomiar: brak, nie wyliczać przyrostu historycznego. To jawna ważona ocena gotowości na podstawie aktualnego kodu, historii checkpointów i udokumentowanych starszych prób; nie procent przechodzących testów ani prognoza czasu. Punkty przyznane za istniejącą implementację nie oznaczają fizycznego PASS. Nie ma aktualnego potwierdzenia pełnego DEV/RELEASE na Windows i S22 Ultra.

| ID | Obszar | Waga | Zdobyte | Dowód / zakres istniejący | Pozostałe kryteria odbioru |
|---|---|---:|---:|---|---|
| 01 | Kamera, jakość i tryby | 12 | 9 | 9: istniejący pipeline, profile 30/60, udokumentowany starszy pomiar 59,7 FPS i konfiguracja Samsung. | 3: na aktualnym wydaniu S22 Ultra przednia/tylna 1080p60 w świetle, 30 w ciemności, ostrość i orientacja. |
| 02 | USB i sterowanie z PC | 10 | 7 | 7: ADB, przypięcie sesji, START/STOP, kolejka i reconnect w kodzie. | 3: sprzętowy test zgód, blokady, wypięcia kabla, restartu PC i braku niejawnego START. |
| 03 | Ustawienia i konfiguracja | 8 | 6 | 6: trwałe ustawienia, odczyt/zmiany, konflikty i cofanie. | 2: test fizyczny zachowania ustawień po zmianie wersji, STOP, reconnect i rotacji. |
| 04 | Tryb statywu i AMOLED | 7 | 5 | 5: podgląd odłączany, jawne sterowanie ekranem i trybem tła. | 2: odbiór pracy bez dotykania telefonu po konfiguracji i STOP przy czarnym ekranie. |
| 05 | Wydajność, energia, termika | 10 | 5 | 5: polityki, telemetryka, ograniczanie kolejek, wcześniejszy test odróżniał ciemność i 60 FPS. | 5: porównanie aktualnego CPU/RAM/GPU, opóźnienie end-to-end, stabilność baterii i temperatury, bez pogorszenia. |
| 06 | OBS i audio/wideo | 10 | 7 | 7: natywny bridge I420/PCM, synchronizacja, źródło OBS, izolowane testy własności. | 3: Windows OBS obraz i dźwięk, orientacja, STOP bez starej klatki, restart i 60 FPS. |
| 07 | Interfejs i języki | 8 | 5 | 5: interfejs odbiornika, 13 języków Windows, wybór i pamięć preferencji. | 3: Android PL/EN minimum, test czytelności, kreator uruchomienia i weryfikacja UI. |
| 08 | Builder DEV | 10 | 7 | 7: lokalny GUI, blokady, automatyczny build, logi, statusy i manifest. | 3: rzeczywisty pełny DEV na Windows, restart workera, ponowienie po błędzie, zachowanie ostatniej instalacji. |
| 09 | Aktualizacje i rollback | 8 | 5 | 5: podpis/pinning Android, rezerwacja, OBS backup i dziennik rollbacku; stary instalator odsyła do buildera. | 3: sprzętowe aktualizacje Android i OBS, przerwanie, rollback, migracja starych instalacji i zachowanie danych. |
| 10 | RELEASE i podpisy | 7 | 3 | 3: izolowany kandydat, manifest integralności, konfiguracja Gradle i osobny sprawdzany produkcyjny APK. | 4: rzeczywiste podpisy APK/Windows, pełny pakiet RELEASE, sprawdzenie instalatora, zgodność zależności i migracja podpisu. |
| 11 | Diagnostyka i dokumentacja | 5 | 4 | 4: F8, dokumentacja, lokalne raporty, rozróżnienie metryk i zgód. | 1: sprawdzić raporty lokalne na aktualnym wydaniu, czytelne błędy i instrukcję instalacji. |
| 12 | Końcowy odbiór v1.0 | 5 | 0 | 0: nie ma aktualnego potwierdzenia pełnego odbioru. | 5: 12 godzin pracy na docelowym sprzęcie bez awarii lub narastającego opóźnienia, brak blokujących regresji i komplet podpisanego wydania. |
| | **SUMA** | **100** | **63** | | **37 pozostało** |

## Reguły punktacji
- Stałe wagi i zamknięty zakres do v1.0. Punkty za weryfikację przyznawaj wyłącznie po zapisaniu konkretnego SHA, środowiska, testu i wyniku. Nie uznawaj raportów bez wyników za PASS. Regresja odejmuje punkty; sama liczba commitów nie zwiększa wyniku. Nie przyznawaj drugi raz punktów za istniejący kod.
- Podział punktów pozostałych w danym wierszu jest bramką: do czasu przejścia całego opisanego odbioru nie przyznawaj ich w całości. Można rozbić bramkę na jawne, sumujące się podkryteria przed rozpoczęciem testów, bez zmiany całkowitej wagi. Zmiany zakresu tylko po zgodzie użytkownika.
- W każdej sesji odczytaj ten plik, porównaj rzeczywiste dowody i raportuj poprzedni wynik, aktualny wynik, zmianę w p.p., pozostało. Pierwszy audyt nie ma porównywalnego poprzedniego wyniku.
- Gotowe v1.0 = 100/100, komplet kryteriów, brak blokujących regresji, rzeczywiste testy lokalne i sprzętowe, podpisany pakiet. Bez mnożenia wersji dla samych zmian dokumentacji. Nowe niezwiązane funkcje po v1.0.

## Kolejność zamknięcia
1. Aktualny pełny DEV na Windows (APK/EXE), raporty lokalne i wszystkie regresje. Bez kolejnych zmian kamery na ślepo.
2. Test USB/OBS, ustawień, START/STOP, reconnect, AMOLED, aktualizacji i rollbacku na docelowym telefonie i PC. Napraw tylko wykazane blokery; pomiar F8 i opóźnienia z zegarem.
3. Podpisy, migracja, sprawdzony instalator i pełny RELEASE; weryfikacja obu pakietów przed dystrybucją. Bez sekretów w GitHub.
4. Odbiór wydajności i 12 godzin pracy na statywie. Ukończyć pozostałe kryteria UI/języków. Zamknąć v1.0 dopiero po dowodach.

Źródła audytu: AGENTS.md, PROJECT_RULES.md, CONTINUATION.md (v0.6.40–90), docs/CAMERA_60FPS_SAMSUNG.md, docs/USB_STATYW_PL.md, docs/LOCAL_ACCEPTANCE_PL.md oraz bieżące skrypty buildera. Na początku audytu brak Issues; brak raportu z aktualnego sprzętu. Ocenę można zakwestionować na podstawie dowodów, a nie zmieniać mianownika.

## Aktualizacja v0.6.92
63/100 → 63/100 (+0 p.p.), pozostało 37. Testy izolowane podpisu 10/10 PASS, bez dowodu rzeczywistego DEV/RELEASE ani sprzętu. Żadna pozostała bramka niezaliczona. Priorytet: uruchomić graficzny builder na Windows i odczytać lokalny raport DEV oraz F8 z telefonu; dopiero na tej podstawie kolejne poprawki. Nie podnosić wyniku od samej liczby commitów.

## Aktualizacja v0.6.93
63/100 → 63/100 (+0 p.p.), pozostało 37. Statyczne kontrole polityki instalatora 6/6 PASS, bez dowodu rzeczywistej kompilacji, podpisu lub sprzętu. Żadna bramka odbioru nie została zaliczona. Priorytet: raport DEV i fizyczny odbiór, test instalatora na czystym Windows. Nie mnożyć aktualizacji bez nowych dowodów.

## Aktualizacja v0.6.94
63/100 → 63/100 (+0 p.p.), pozostało 37. Naprawiono potwierdzoną korupcję źródła GUI i odrzucanie etapu deployment-tests. 12/12 kontroli statycznych, brak dowodu aktualnego DEV/RELEASE i sprzętu. Żadna dodatkowa bramka niezaliczona. Wymagany ręczny git pull --ff-only przed uruchomieniem GUI, jeśli poprzednie GUI nie startuje.

## Audyt odbioru v0.6.94 — 2026-12-03 (bez zmiany wersji)
Sprawdzony kod: 60aa14bfca4633beb65bebbef957b3bd4b0c3014. Faktycznie uruchomiono w Linux Python unittest dla dokładnych czterech plików z GitHub (hash-object zgodny 4/4): release_integrity.py df3e31b2410da8db01ad8b216f4610128b847cea, test_release_integrity.py 87e374deae848dcd1aa7a44e8d2aa8856495fac5, release_signing.py 6ebda680daa8f12223f8c30ee6f8ff768f0178b4, test_release_signing.py b75b414e106a33c83b3ec0e3fb85db960df5b728. 21/21 PASS (11 integralność, 10 podpis), py_compile 4/4 PASS. Testy używają plików testowych, symulowanego apksigner, rzeczywistych ZIP i operacji systemu plików Linux; nie są dowodem podpisania prawdziwego APK, kompilacji Inno ani testów NTFS. Kontrola statyczna powtórzonych definicji najwyższego poziomu i identycznych bloków 18 linii (min. 400 znaków) w 11 plikach: builder_gui, build_all, build_android_package, build_signed_apk, deploy_component, deploy_obs, watch_builder, receiver, build_exe, MainActivity, obs-plugin/build_windows — bez kolejnego dopasowania. To ograniczona heurystyka, nie parser ani dowód braku innych regresji. Brak Issues i aktualnego lokalnego raportu; środowisko nie ma pwsh, bezpośredni git ls-remote nie działa (DNS). Bez dostępu do Windows użytkownika, telefonu, OBS i kluczy produkcyjnych. RELEASE nadal incomplete; brak dowodu faktycznego DEV. Wagi bez zmian: 63/100, poprzednio 63, +0 p.p., pozostało 37. Nie zmieniono kodu, wersji ani buildera; commit dokumentacyjny może uruchomić nowy cykl tego samego numeru wersji, dlatego porównywać SHA i nie wymuszać ponownej instalacji APK o tym samym versionCode. Nie wykonywać dalszych seryjnych poprawek bez nowych dowodów. Tytuł niedostępny, bez GitHub Actions.

## Aktualizacja v0.6.95
63/100 → 63/100 (+0 p.p.), pozostało 37. Naprawiono potwierdzoną lukę kontroli procesu przed aktualizacją/rollbackiem OBS. 4/4 odtworzone przypadki, 8/8 testów jednostkowych PASS; brak testu Windows i nowego dowodu odbioru.

## Aktualizacja v0.6.96
63/100 → 63/100 (+0 p.p.), pozostało 37. Testy wyniku aktualizacji Android 4 FAIL przed poprawką, 7/7 PASS po poprawce. Odczyt i porównanie hashy APK po instalacji, bez nowego fizycznego dowodu odbioru.

## Aktualizacja v0.6.97
63/100 → 63/100 (+0 p.p.), pozostało 37. Usunięto fałszywy sukces DEV przy błędzie zapisu obowiązkowego potwierdzenia integralności. 6/6 kontroli statycznych i 15/15 ponownie uruchomionych testów izolowanych USB/OBS, bez dodatkowego odbioru sprzętowego. Następny krok: aktualny raport lokalny, nie kolejny commit bez dowodu.

## Aktualizacja v0.6.98
63/100 → 63/100 (+0 p.p.), pozostało 37. Dodano etapową diagnostykę buildera i obowiązek uzupełniania automatycznej diagnostyki. 7/7 testów filtra PASS; dostarczenie Issues nadal zablokowane: repo publiczny fork, Issues wyłączone. Brak fizycznego odbioru.

## Aktualizacja v0.6.99
63/100 → 63/100 (+0 p.p.), pozostało 37. Zatwierdzony osobny prywatny kanał NikioCam-Diagnostics, kod przekierowania i zabezpieczenia gotowe do testów. Repo nieutworzone, dostarczenie i rzeczywisty DEV/RELEASE niepotwierdzone.

## Aktualizacja v0.7.00
63/100 → 63/100 (+0 p.p.), pozostało 37. Prywatne Issues #1–#4 faktycznie utworzone; raporty wdrożeń i preflight rozszerzone, 16/16 izolowanych testów PASS. Brak dowodu dostarczenia lokalnego raportu i odbioru sprzętowego, bez dodatkowych punktów.

## Aktualizacja v0.7.01
63/100 → 63/100 (+0 p.p.). Dodano niezależny heartbeat raportera. Brak faktycznego raportu lokalnego, testy runtime i RELEASE nadal niepotwierdzone.

## Aktualizacja v0.7.02
63/100 → 63/100 (+0 p.p.). Niezależny cykl raportera podczas kompilacji i pauzy, heartbeat z identyfikacją checkout oraz kolejką. 8/8 testów metadanych. Brak faktycznego raportu lokalnego, podpisy i sprzęt niepotwierdzone.

## Aktualizacja v0.7.03
63/100 → 63/100 (+0 p.p.), pozostało 37. Historia niepowodzeń w komentarzach, 8/8 testów modułu oraz 8/8 ponownych testów metadanych. Brak lokalnego heartbeat i dowodu odbioru.

## Aktualizacja v0.7.04
63/100 → 63/100 (+0 p.p.), pozostało 37. Zabezpieczono końcowy filtr heartbeat i wykrywanie zmian kolejki. 14/14 rzeczywistych testów izolowanych z symulowanym API. Brak lokalnego heartbeat, podpisy i sprzęt niepotwierdzone.

## Aktualizacja v0.7.05
63/100 → 63/100 (+0 p.p.), pozostało 37. Zintegrowano lokalne składanie podpisanego kandydata produkcyjnego: APK, host, OBS DLL, instalator, manifest, ZIP. 13/13 izolowanych testów, 4/4 zgodność hashy, brak rzeczywistego podpisania i odbioru. Priorytet dużych obszarów, bez sztucznego wzrostu punktacji.

## Aktualizacja v0.7.06
63/100 → 63/100 (+0 p.p.), pozostało 37. Migracja znanej starszej wtyczki OBS, zachowanie kopii, odzyskiwanie przerwanych aktualizacji i pierwszej instalacji. 18/18 testów Linux, 6/6 zgodność blobów. Nie zaliczono fizycznego kryterium aktualizacji/rollbacku ani podpisanego RELEASE.

## Aktualizacja v0.7.07
63/100 → 63/100 (+0 p.p.), pozostało 37. Transakcyjna publikacja odbiornika w dist, zachowanie kopii, odzyskiwanie i jawny rollback z GUI, blokada AUTO do udanego DEV. 12/12 testów hosta i 18/18 ponownych testów OBS. Program Files/Inno migration, Windows/NTFS, podpisy i sprzęt nadal niezaliczone.

## Aktualizacja v0.7.08
63/100 → 63/100 (+0 p.p.), pozostało 37. Implementacja migracji równoległej instalatora (oddzielne rejestracje, kanały, wersje i skróty), konfiguracja podpisywania Setup i deinstalatora przez Inno. 15/15 rzeczywistych kontroli statycznych. Bez fizycznego odbioru instalatora i podpisów, bez dodatkowych punktów.

## Aktualizacja v0.7.09
63/100 → 63/100 (+0 p.p.), pozostało 37. Automatyczna obserwacja sesji USB/OBS, FPS, opóźnienie względne, CPU, przerwy próbkowania, termika i bateria; bez dodatkowych komend do telefonu. 14/14 nowych testów izolowanych, 4/4 składnia i zgodność blobów. Nie zaliczono fizycznego odbioru, podpisów ani rzeczywistej stabilności 12 godzin.

## Aktualizacja v0.7.10
63/100 → 63/100 (+0 p.p.), pozostało 37. Odbiornik kończy sesję również przy nieoczekiwanym wyjściu workera; dodano pomiary pamięci, dekodera i liczników oraz usunięto odrzucanie prawidłowych ułamkowych metryk. 32/32 testów izolowanych (w tym symulowany Win32 i API), 9/9 składnia, 9/9 zgodność blobów. Bez odbioru fizycznego ani podpisanego RELEASE. Brak dodatkowych punktów.

## Aktualizacja v0.7.11
63/100 → 63/100 (+0 p.p.), pozostało 37. Android: zasoby PL/EN dla głównych elementów interfejsu i ważnych komunikatów oraz instrukcja pierwszego USB. Kontrole statyczne zasobów i referencji, brak kompilacji Android/Windows i rzeczywistej weryfikacji czytelności. Nie zaliczono całej bramki UI ani odbioru sprzętowego.

## Aktualizacja v0.7.12
63/100 → 63/100 (+0 p.p.), pozostało 37. Rozszerzenie PL/EN, język aplikacji Android 13+, kreator USB, powiadomienia STOP. Kontrole statyczne zasobów, semantyki i braku samoczynnego START; nadal brak kompilacji, fizycznej weryfikacji UI, DEV/RELEASE i USB/OBS.

## Aktualizacja v0.7.13
63/100 → 63/100 (+0 p.p.), pozostało 37. Główny przycisk GUI prowadzi do podpisanej sekwencji APK/host/OBS/instalator/ZIP, weryfikacja DEV przed kompilacją, wspólna blokada, jawne lokalne podpisy, bez debug fallback. Kontrole źródłowe; brak rzeczywistej kompilacji, podpisów i odbioru.

## Aktualizacja v0.7.14
63/100 → 63/100 (+0 p.p.), pozostało 37. Obowiązkowa atomowa bramka potwierdzenia DEV niezależna od raportera, powiązana z manifestem i integralnością; blokuje fałszywy sukces, RELEASE i wdrożenia. 10/10 testów izolowanych Linux, bez faktycznego odbioru Windows/Android/OBS/podpisów.

## Aktualizacja v0.7.15
63/100 → 63/100 (+0 p.p.), pozostało 37. Audyt podpisanego pakietu i faktycznie zainstalowanych plików, w tym podpis deinstalatora, oraz ponowne sprawdzenie wcześniejszego sukcesu DEV. 16/16 izolowanych testów plikowych ze sztucznymi weryfikatorami, brak rzeczywistej kompilacji, podpisów i odbioru.

## Etap 1 — v0.7.16
63/100 → 63/100 (+0 p.p.), pozostało 37. Cel etapu 73/100: całe bramki 08 (+3), 09 (+3), 10 (+4), bez zmiany wag. Kolejne etapy 86 (01/02/03/04/06), 91 (05), 100 (07/11/12). Wykryto brak wspieranej migracji istniejącej wtyczki do podpisanego RELEASE. Dodano spójne pakowanie i podpisaną transakcję OBS z rollbackiem, audyt i raport. 85/85 testów izolowanych rzeczywiście uruchomionych; bez sprzętowego PASS. Android: zgodność klucza nadal wymagana. Zamknąć etap na dowodach z docelowego Windowsa/telefonu, nie mnożyć wersji.

## Etap 1 — v0.7.17
63/100 → 63/100 (+0 p.p.), pozostało 37. Usunięto brak konfiguracji graficznej podpisów (lokalny DPAPI) i dodano jawne logowanie do GitHub oraz wybór istniejących poświadczeń z dostępem do prywatnego repo. 93/93 testów Python (85 istniejących, 8 nowych z symulacją API), 12 asercji kodu źródłowego; bez fizycznego PASS. Test DPAPI/PowerShell oczekuje na Windows. Zamknięcie etapu 73% wymaga rzeczywistych raportów i wykonania kryteriów 08/09/10, bez zmiany wag.

## Etap 1 — v0.7.18
63/100 → 63/100 (+0 p.p.), pozostało 37. Pierwszy rzeczywisty błąd Windows z ekranu v0.7.17: File.Replace w DPAPI, brak prawidłowej ścieżki kopii. Naprawiono cztery ścieżki atomowej publikacji i wprowadzono spójny WPF builder, opt-in RELEASE AUTO. 52/52 izolowanych testów Python, 16 kontroli statycznych i skan 42 skryptów bez null backup. Weryfikacja rzeczywistego Windows/DPAPI, pełnego DEV, RELEASE i instalacji nadal wymagana. Użytkownik dopiero otrzymał builder; raportowanie było wyłączone. Brak podwyższenia punktacji bez potwierdzenia.

## Etap 1 — v0.7.19
Zrzut Windows potwierdza start WPF v0.7.18 i 11 testów polityk Java PASS. DEV nadal kod 1 po testach, przed potwierdzonym APK/EXE. Automatyczne raportowanie domyślnie aktywne na polecenie użytkownika, z istniejącymi poświadczeniami oraz trwałym wyłączeniem; rozszerzone wykrywanie SDK i czytelna diagnostyka podetapu. 56/56 izolowanych testów Python, 16 kontroli statycznych. Bez pełnego odbioru Windows/RELEASE/instalacji. 63/100 → 63/100 (+0), pozostało 37.

## Etap 1 — v0.7.20
Potwierdzono rzeczywisty automatyczny raport v0.7.19 (Issues #1 i #5, SHA f6b7472666bf9a71543ce63fdd631fef120977fb), 11/11 Java PASS, DEV android/sdk kod 1. Raportowanie działa bez ręcznego logowania. Dodano przygotowanie SDK i ponowienie DEV po odbiorze pakietów, diagnostykę bez ścieżek/sekretów. 58/58 testów Python, 15 kontroli statycznych. Windows SDK setup i pełny build oczekują na dowody. 63/100 → 63/100 (+0), pozostało 37; bez zaliczenia nieukończonych kryteriów.

## Etap 1 — v0.7.21
Ekran Windows v0.7.20: SDK częściowo wykryty, niekompletne pakiety, instalator kod 1, 11/11 Java PASS, reporter kolejka 1. Issue #1 nadal wcześniejszy sdk-missing, Issue #5 wcześniejszy heartbeat. Dodano instalację i weryfikację każdego pakietu osobno, lokalny transcript, dozwolone pola SDK oraz ponowienie autoryzacji przy odrzuconym zapisie Issues. 21/21 testów Python (17 auth i 4 niezależne metadane), 14 kontroli statycznych. Bez fizycznego PASS. 63/100 → 63/100 (+0), pozostało 37.

## Etap 1 — v0.7.22
Ekran v0.7.21 identyfikuje SDK packages / manager-exit / platforms;android-37 / kod 1. Issue #1/#5 dotarły wcześniej, ostatnia kolejka 2 oczekuje. Zmieniono compileSdk na 36 (bez target/min i kodu kamery), stabilny kanał i package_file, wybór sdkmanager oraz dodatkowe istniejące poświadczenie źródłowego NikioCam. 18/18 testów autoryzacji Python, 15 kontroli statycznych. Pełne rozwiązywanie zależności i build Windows nadal niepotwierdzone. 63/100 → 63/100 (+0), pozostało 37.

## Etap 1 — v0.7.23
Rzeczywisty transkrypt Windows v0.7.22 potwierdza 45 skryptów, 43 asercje UI, 6 parsera SHA, 24 DPAPI, atomowy zapis, WPF 51 kontrolek i testy SDK PASS, SDK gotowy. DEV nadal assembleDebug failed; brak natywnego wyjścia w transkrypcji. Naprawiono przechwytywanie obu strumieni, kod procesu i filtrowane pola diagnostyki; 13/13 testów Python, 13 kontroli statycznych. Nowy test procesu Windows oczekuje na lokalny DEV. 63/100 → 63/100 (+0), pozostało 37; bez pełnego odbioru.

## Etap 1 — v0.7.24
Rzeczywisty raport użytkownika v0.7.23 potwierdza checkDebugAarMetadata i wymaganie API 37 przez RTSP/RootEncoder. Usunięto błędny baseline API 36, jawne compileSdk release(37) minorApiLevel=0, dokładny pakiet platforms;android-37.0 i zgodne wykrywanie, testy regresji identyfikatora oraz diagnostyka. 18/18 testów heartbeat Python, 14 kontroli statycznych. Bez fizycznego PASS, pełnego Gradle i dostawy kolejki. 63/100 → 63/100 (+0), pozostało 37.

## Etap 1 — v0.7.25
Zrzut Windows v0.7.24 wskazuje deployment-tests/test_obs_deploy kod 1, po Android APK i konfiguracji środowiska Windows. 11/11 testów Android, brak EXE, kolejka 8. Potwierdzony defekt przenośności fixture symlink (brak danych o konkretnym wyjątku), odrębne obowiązkowe testy reparse i rzeczywisty skip wyłącznie przy Windows 1314; produkcyjna ochrona bez zmian. Pełny zestaw deployment z dowodami liczników i identyfikatorów błędów. 13/13 testów OBS/fixture, 4/4 niezależnych kontroli runnera, 9 kontroli statycznych. Bez pełnego odbioru Windows/RELEASE. 63/100 → 63/100 (+0), pozostało 37.

## Aktualizacja v0.7.26
63/100 → 63/100 (+0 p.p.), pozostało 37. Najnowszy rzeczywiście dostarczony DEV v0.7.25: 11/11 polityk Java PASS, sdk-missing, brak deployment/RELEASE. Poprawiono wybór kompletnego automatycznego SDK i klasyfikację braku konfiguracji, 14/14 testów Python polityki diagnostycznej PASS. Windows fixtures i pełny odbiór nadal niepotwierdzone. Nie przyznano punktów za sam kod.

## Aktualizacja v0.7.27
63/100 → 63/100 (+0 p.p.), pozostało 37. Windows v0.7.26 dotarł do deployment: 123 testy, 4 FAIL, 2 ERROR, 2 SKIP; Android 11/11. Odtworzono identyczny wynik w test_android_outcome, naprawiono nieaktualną fixture manifestu i integralności. 10/10 izolowanych testów PASS, compileall PASS, produkcyjna bramka bez zmian. Pełny DEV, RELEASE i odbiór fizyczny nadal niepotwierdzone.

## v0.7.28 — priority suspended
Owner has suspended production RELEASE work in favor of usable PC/phone DEV and native system camera. User confirms PC and phone preview. First native x64 DirectShow candidate with portable C++ protocol test PASS; Windows compilation, device registration and physical capture pending. Do not claim production or system-camera acceptance. See virtual-camera/README.md.

## v0.7.29 — automatic local camera setup, COM acceptance gate and bounded conversion
After verified current DEV the graphical builder automatically starts independent camera preparation when receiver and OBS are closed. No phone command, no OBS plugin, no RELEASE. On failure or declined UAC no repeated attempt at the same SHA; manual retry remains available. Local camera-setup.json records bounded phase/outcome; allowlisted fields appear in private heartbeat #5. Local source-keyed x64 bundle contains DLL and camera probe, verified by hashes and PE type, reuse without compiler if matching bundle exists. No downloaded unverified DLL. Before elevation test direct class factory, after registration test actual DirectShow moniker name, class, output pin and 1080p60/30 + portrait caps as normal user (not physical stream). UAC only when installed binary differs or registration missing. Previous DLLs remain; existing registration rollback on regsvr32 failure unchanged. First build still needs existing developer MSBuild and pinned sources; no validated Windows binary available in this environment. No Windows SDK or PowerShell, raw GitHub DNS unavailable; no COM compilation/registration/physical video claim. C++ output tests actual Linux g++ -O3: 216 byte-exact comparisons, freshness/cache/bounds PASS; synthetic 1080p RGB24 conversion 11.8164 → 7.70807 ms/frame (not device FPS). Python bundle/status tests 10/10 PASS; PE fixtures synthetic, not actual DLLs. New freshness gate waits for advancing writer sequence before revealing image; cached RGB skips repeat conversions and black output after absent/stale input. No Android/USB behavior changed, only coordinated version metadata. No GitHub Actions, RELEASE remains paused. Progress 63/100 unchanged; title capability unavailable. Current main before change 1e8b0c80425ef263c6de58085bb20f7161ec4c7b, private #1–#6 checked; newest heartbeat 2026-12-05 01:00 UTC still v0.7.27, no new camera evidence. Next inspect automatic camera setup report and native compilation, fix actual errors, package verified local DLL and prove OBS capture, FPS, reconnect.

## v0.7.30 — DEV stage 5/6 deferral loop
User observed stage 5/6 repeatedly deferred then full compilation restarted. Fresh main 11cd195faa5c4aaf1e4e3d725b768847831b235c; private #1–#6 checked, newest delivered heartbeat still 2026-12-05 01:00 UTC v0.7.27; no matching latest Windows diagnostic, exact local blocker unconfirmed. Source audit: watcher checks only receiver processes before build; host_transaction publication and recovery use the shared OBS/receiver guard. OBS can therefore defer after APK/tests/PyInstaller; watcher retries from scratch because previous state loses SHA and evidence cleanup deletes prior test results. A malformed tasklist result was also indistinguishable from an actual busy process. Align early and late process guards without stopping any process; distinguish busy (75) from unavailable inventory (1, no automatic same-SHA retry). Save deferred SHA/reason and show precise wait reason in GUI; private heartbeat #5 uses bounded reason codes, build_all records incomplete/75 on late deferral. Same-SHA checkpoints after successful stages 1–4 (APK digest plus Android/deployment test-evidence digests) and after successful EXE smoke (fingerprint and reporter/receiver evidence); resume only verified unchanged artifacts, recover transaction before host reuse, always require final DEV integrity/completion. Keep deferred evidence, never bypass existing guard or rollback. Actual isolated Linux Python tests 21/21 PASS (9 process policy, 12 resume); existing integrity/evidence helper functions copied from source for isolated test, not full Windows execution. Five tested new/changed blobs verified against staged Git tree. Additional Windows process-mock test and heartbeat/transaction integration assertions added but not executed. No new camera features or runtime Android/USB behavior change; version metadata only. Local Windows PowerShell, end-to-end DEV and camera DLL/COM/OBS still unverified; RELEASE paused, no GitHub Actions. 63/100 unchanged. Title capability unavailable. Next confirm stage 5/6 waiting/resume in actual Windows, then automatic camera preparation and native acceptance.

## v0.7.31 — standalone system camera, remove OBS from DEV dependency chain
User explicitly rejected requirement to close OBS and all OBS plugin integration. v0.7.30 source was confirmed: pre-build and publication used shared OBS guard. Separate receiver process set (NikioCam/CamDroid only) from legacy plugin guard. Remove OBS process checks from receiver recovery, watcher preflight, system-camera compilation/registration/admin helper. The camera installation uses immutable hash-addressed DLL paths; old loaded modules are preserved. No forced process closure. Existing OBS plugin AUTO consent file no longer triggers automatic deployment; direct automatic OBS component call is a no-op, legacy explicit scripts remain for maintenance and preserve their guard. Remove GUI controls for legacy plugin deployment (collapsed controls retain binding compatibility), no active legacy event handlers, show system-camera workflow. Receiver always uses own shared I420 bridge, even for old saved external camera modes; external OBS/Unity choices and OBS audio switch removed; disable legacy audio listener while preserving PC monitor. Remove pyvirtualcam from DEV requirements, packaged imports and smoke test; old library modules remain for isolated compatibility tests. User-approved scope supersedes previous OBS-specific behavior. Preserve Android/USB runtime; version metadata updated. Local Linux tests: 10 process-policy + 12 existing resume cases + 2 isolated publication tests (actual transaction functions and mocked Windows inventory) PASS; 24/24. First three changed policy/test blobs verified against staged tree. Additional Windows PowerShell source and process-mock tests not executed. No validated Windows camera DLL, COM registration or real video yet, no claim of actual Windows build. Diagnostics Issues #1–#6 still stale v0.7.27. Previous v0.7.30 watcher may refuse to fetch new source while OBS is open: if blocked, stop builder safely then run one-time `git -C "$env:LOCALAPPDATA\NikioCam-Builder\NikioCam" pull --ff-only origin main` and reopen builder; no need to close OBS for this. Normal next builds must not block on OBS. Progress remains 63/100; no GitHub Actions, RELEASE remains paused; title capability unavailable.

## v0.7.32 — camera missing from actual Windows device list
User screenshot confirms v0.7.31 receiver DEV completed (841 tests total, 835 passed, 6 skipped, no failures/errors; exact SHA e76ddb840743), but OBS device list does not contain NikioCam. Camera status is clipped in builder screenshot and appears to indicate toolchain failure; exact error text not confirmed. Reporter authentication unavailable, 15 pending, remote heartbeat remains v0.7.27. Move independent automatic camera setup into verified watcher cycle (also when DEV already up to date), not dependent on GUI reload. Camera failure must never invalidate/rebuild successful receiver DEV. Show camera status and retry above version details; distinguish DEV OK from actual COM registration; copy bounded camera phase/code/SHA into local report. If developer toolchain missing, explicit graphical consent permits downloading Microsoft's Authenticode-verified Visual Studio Build Tools bootstrapper, selecting C++ workload with recommended SDK, no automatic reboot and no OBS closure. Reuse verified local DLL cache when present; installer route is developer-only, end-user bundled DLL still absent. Actual Python camera-status tests 2/2 pass on Linux including new toolchain-install phase, both tested blobs verified. Added Windows source/layout assertions, not run here. Native Windows compilation, COM enumeration and physical capture still unverified. No new runtime/Android behavior except version metadata; RELEASE paused, no GitHub Actions. No progress increase for unverified camera; global 63%. Next verify exact local camera setup status, approve developer toolchain only if missing, obtain Windows DLL and actual COM/capture evidence; never require manually installing Unity Capture or OBS plugin.

## v0.7.33 — fix native protocol compilation configuration
User screenshot confirms successful local v0.7.32 DEV, same current receipt SHA 3780f68fb5db, 841 tests (835 executed passed, 6 skipped, no failures or errors). Camera setup reaches protocol / code 1. VS 2022 BuildTools is detected, MSBuild fails during PrepareForBuild at Microsoft.CppBuild.targets(463,5); actual diagnostic number clipped horizontally. That location is consistent with MSB8020, but not confirmed. Source review found no explicit PlatformToolset. Pin supported VS 2022 v143 explicitly in project and in every MSBuild invocation; select actual complete installed x64 VC default tools (cl/link/libcmt, platform props) and full Windows SDK headers, x64 libs and rc, prefer newest complete SDK rather than highest directory. Explicit consent repair route adds v143 and Windows 11 SDK 26100 to the existing VS2022 BuildTools instance when available; signed official bootstrapper, no automatic reboot. No install if complete existing toolchain. Preserve actual compiler diagnostic code from local MSBuild errors-only log, display and send only validated MSB/LNK/C numeric code, not paths/logs. Windows synthetic SDK fixture and build source assertions added but not executed here. Python camera telemetry 3/3 PASS on Linux, exact two tested blobs match staged tree. No PowerShell or Windows compiler in this environment, no native DLL/COM/video acceptance. Issues #1–#6 checked, delivery still stale v0.7.27, screenshot indicates 16 pending due authentication. No runtime changes apart from synchronized version; no OBS closure or integration, no RELEASE, no GitHub Actions. Global 63% unchanged, title verification unavailable. Next actual DEV camera protocol/native/probe compile, registration and enumeration. If compiler error remains, new camera status includes actual code rather than generic code 1; don't assume MSB8020 was confirmed.

## v0.7.34 — native DLL compilation confirmed; probe process exit handling
User screenshot confirms local successful v0.7.33 DEV SHA f19e98d01787, reporter 332 (4 skipped), receiver 346, Android 11, deployment 154 (2 skipped): 843 total, 837 passed, 6 skipped, no failures/errors. Native camera/probe compilation completed, test printed PASS for COM activation and 1080p60/30 + portrait caps, but builder reported probe-dll / code 1 before publication. This proves native compilation and the positive in-process COM check, not clean exit, registration, enumeration, real video or FPS. Source used Start-Process -PassThru and deferred ExitCode access without reliably retaining a process handle; possible fast-exit race or genuine teardown crash, actual exit unavailable. Replace probe launch with existing Python venv subprocess.run, timeout and captured stdout, actual 32-bit exit code and exactly one expected PASS line both required; nonzero exit, timeout, launch error, missing marker all fail closed. Explicitly unload native DLL before emitting PASS, after COM objects release, to expose teardown errors. Same gate for cached DLL and registered device. Local status/copied summary/private heartbeat contain bounded result and hexadecimal process exit, no paths/logs. Actual Linux Python tests 10/10 PASS (6 subprocess fixtures including PASS followed by failure/timeout and rapid exits, 4 telemetry tests); exact four tested blobs verified, compileall PASS. Added Windows source assertions and deployment test registration, not executed here. No new native Windows build or camera enumeration confirmed for v0.7.34. User screenshot shows 17 pending reports, credential issue unresolved. Preserve existing Android/USB behavior (version only), no OBS closure, no RELEASE or GitHub Actions. Global progress conservatively remains 63%, pending device acceptance; title capability unavailable. Next verify actual exit then publish, register, enumerate and test image. Do not waive nonzero exit or assume successful capture from PASS.
