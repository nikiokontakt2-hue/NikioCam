# NikioCam — checkpoint kontynuacji
Repozytorium: nikiokontakt2-hue/NikioCam, main.
Wersja funkcjonalna: v0.6.60. Następna: v0.6.61.
HEAD zawsze pobierz z GitHub przed rozpoczęciem; nie wpisujemy SHA własnego commita do jego treści.
## Stan i historia
- v0.6.40: fizyczny raport S22 Ultra: w ciemności matryca ok. 30 FPS / 30.3 ms / ISO 3200; przy lepszym świetle ok. 59.7 FPS / 16.7 ms. H.265 CPU powodował narastanie opóźnienia; termiczny stop level 4. Nie traktować jako aktualny benchmark v0.6.56.
- v0.6.41–48: poprawki odczytu konfiguracji i fixed60, telemetria, AMOLED, ochrona termiczna/energetyczna, AUTO, branding, języki.
- v0.6.49: 13 języków Windows, komplet istniejących katalogów; brak testów czcionek i native-speaker review. Android nadal polski.
- v0.6.50–52: trend energii, F8, F7 STOP, cofanie AUTO, odrzucanie zmian, opcjonalny dekoder AUTO z jedną próbą GPU na sesję.
- v0.6.53: lokalna instalacja APK przez USB (manifest/hash/podpis Android), cztery jawne profile, klasyfikacja spadków FPS.
- v0.6.54: bez wymuszania ekspozycji/FPS, ograniczone próby AMOLED, opcjonalna pamięć zgody AUTO.
- v0.6.55: standby odbiornika na zatrzymaną kamerę, monitor 15 s, backoff błędów, ciągłość pomiarów energii. 11 izolowanych testów opisano w roadmap.
- v0.6.56: kolejka jednego jawnego polecenia USB, START nie ginie podczas monitorowania, STOP anuluje kolejkę. 9/9 izolowanych testów kolejki/cofania PASS (fixture FIELDS); builder ciągły dodany, Windows test oczekuje.
- v0.6.57: wspólna blokada kompilacji, odroczenie podmiany uruchomionego EXE, atomowy manifest, odtworzenie brakującego EXE, restart zmienionego watchera i pojedyncze obliczenie trendu w UI. 9/9 izolowanych testów regresji kolejki PASS (fixture FIELDS), 14/14 kontroli statycznych. Windows test oczekuje; migracja z v0.6.56 wymaga ręcznego git pull przed startem nowego buildera.
- v0.6.58: trójstronna synchronizacja konfiguracji bez utraty niezapisanych zmian, wykrycie konfliktów, odczyt po odrzuconym zapisie, ostrzejsze potwierdzenie AUTO oraz mniej restartów przy brakujących lub sprzecznych danych. 25/25 testów Python lokalnie (19 AUTO, 6 synchronizacja), zgodne bloby Git, compileall 4 plików; integracja Windows/ADB oczekuje.
- v0.6.59: F8 whole_session, ograniczone pamięciowo statystyki całej sesji (FPS, bateria, temperatura, powroty, obserwacje bez obrazu i standby), zachowane po STOP aż do nowej sesji. 6/6 testów modułu lokalnie (symulacja 12 h, zatrzymanie termiczne, liczniki końcowe); fizyczny test otwarty.
- v0.6.60: poprawiona klasyfikacja FPS (zerowy koder/wyjście, limit kamery wirtualnej, brak danych, nieaktualny odbiornik); F8 po aktualizacji standby, STOP ma pierwszeństwo przed połączeniem po START. 18/18 testów lokalnie (12 quality, 6 runtime), F8 zapisuje nieprawidłowe pomiary NaN/Infinity jako null bez zmiany ustawień; integracja Windows oczekuje.
## Następne priorytety
1. Weryfikacja rzeczywistego buildera, pełnego zestawu Python/Java, GUI, USB, OBS. Nie utożsamiać izolowanych testów z działającym EXE/APK. Zebrać F8 z bieżącej wersji, test 1080p60 przy dobrym świetle, 15 min i wielogodzinny pomiar zasilania, temperatury, opóźnienia i FPS.
2. Builder ciągły dodany w v0.6.56; zweryfikować go na Windows (30 s, błąd, nowe SHA, -Retry, skróty, brak przerwania streamu). Wspólną blokadę skryptów dodano w v0.6.57; sprawdzić jej działanie i instalator OBS na Windows. Bezpośredni Gradle/IDE poza lockiem. Brak in-app internet updater, zachować działającą instalację. Obecny potwierdzony plik: Aktualizuj-i-zbuduj-wszystko.bat; EXE windows/receiver/dist/NikioCam/NikioCam.exe, APK release.
3. Optymalizacja bez restartów, stabilny tryb statywu, USB recovery po zmianach stanu, dalszy audyt regresji; pamięć najlepszej konfiguracji na podstawie pomiarów bez samoczynnego zmieniania wybranego trybu.
4. Android języki, kreator pierwszego uruchomienia, czytelna diagnostyka. Nie zmieniać natywnej matrycy bez fizycznego dowodu. Zasilanie/termika pozostają otwarte.
## Prompt przenośny
Kontynuuj wyłącznie NikioCam w nikiokontakt2-hue/NikioCam, main. Pobierz świeży HEAD, przeczytaj AGENTS.md, docs/ai-context/PROJECT_RULES.md, docs/ai-context/CONTINUATION.md, docs/NIKIOCAM_ROADMAP.md, docs/LOCAL_ACCEPTANCE_PL.md, docs/USB_STATYW_PL.md i docs/CAMERA_60FPS_SAMSUNG.md. Kontynuuj konkretny duży pakiet stabilności i bezobsługowego statywu, zgodnie z otwartymi priorytetami. Nie wymuszaj 60 FPS w ciemności, nie zmieniaj automatycznie wybranych FPS/rozdzielczości/ekspozycji, nie omijaj STOP/termiki/zgód. Lokalny builder, bez Actions. Wykonuj rzeczywiste testy, commituj, aktualizuj wersję i checkpoint. Na końcu każdej odpowiedzi daj aktualny prompt kontynuacji z HEAD i realnym zakresem testów.
