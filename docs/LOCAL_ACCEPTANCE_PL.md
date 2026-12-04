# NikioCam — lokalna weryfikacja v0.6.38

Nie uznawać samego uruchomienia lub ustawienia 60 FPS za dowód wydajności. Nie używać GitHub Actions.

## Budowanie
- Uruchomić Aktualizuj-i-zbuduj-wszystko.bat z repozytorium.
- Zapisać pełny komunikat błędu, jeśli którykolwiek etap nie przejdzie.
- APK w release, EXE w windows/receiver/dist/CamDroid. Wtyczka OBS pozostaje bez zmian.

## Test bazowy
- 1080p60, H.264, 20 Mbps, USB, wyłączony mikrofon, stock Samsung.
- Zmierzyć FPS matrycy, kodera, dekodera i OBS po 1 i 10 minutach, osobno w jasnym i słabym świetle.
- Porównać rzeczywiste opóźnienie filmując zegar lub ruch, nie używać wewnętrznego czasu przekazania jako opóźnienia całej kamery.

## Testy A/B (zmieniać jedną opcję)
- Priorytet 60 FPS, adaptacyjna ekspozycja, ręczne ISO/ekspozycja.
- H.265, GPU D3D11VA, ECO Windows, wyłączenie podglądu telefonu.
- Ręczna ostrość, EV, WB, EIS, zoom.
- Blokada ekranu, odblokowanie, STOP z powiadomienia i aplikacji.
- Automatyczny bitrate: porównać żądany i aktywny bitrate oraz zatory przy problemach połączenia; nie uznawać spadku FPS od światła za zator.
- Rozłączenie USB, ponowne połączenie, wyłączenie odbiornika, ponowne uruchomienie, OBS.

## Diagnostyka
- Android: Kopiuj diagnostykę JSON.
- Windows: F8, plik w katalogu użytkownika NikioCam-diagnostyka.
- Zaznaczyć, która opcja była aktywna i kiedy wystąpił błąd.
- Ochrony termicznej nie testować przez celowe przegrzewanie telefonu. W razie krytycznego stanu przerwać test.

## Stabilność sesji
- Szybko START / STOP / START, zmiana obiektywu podczas uruchamiania, utrata USB podczas zamykania odbiornika.
- Zwykły tryb: opuszczenie aplikacji powinno zatrzymać kamerę. Tryb ekranu wyłączonego: kontrola powiadomienia, STOP, zablokowanie/odblokowanie.
- Wyłącz podgląd Windows i zminimalizuj okno; OBS powinien nadal odbierać obraz, po rozłączeniu podgląd Windows powinien być pusty.

## Nowa paczka instalacyjna
- Zamknij stary odbiornik przed budowaniem. Skrypt zapisuje log w release i przy sukcesie manifest z SHA256 i HEAD.
- Poprzedni EXE znajduje się w windows/receiver/dist/CamDroid.previous, jeśli istniał przed pomyślną podmianą.
- --self-test sprawdza podstawowe zależności w spakowanym EXE, nie sprawdza prawdziwej kamery, OBS ani GPU.
- Sprawdź zminimalizowane okno, przywrócenie i ECO; upewnij się, że podgląd działa po powrocie. Porównaj CPU/RAM z wcześniejszym wydaniem.

- Po STOP odczekaj ponad 3 s: OBS nie powinien ponownie pokazać starego obrazu. Następne połączenie powinno wznowić obraz bez ponownej instalacji wtyczki.

## Pulpit Windows
- Sprawdź oba motywy, wszystkie zakładki, rozmiar minimalny, ukrycie panelu, skróty F1/F2/F3/F4/F8/F9 i wklejanie adresu.
- Sprawdź czy podgląd nie zasłania obrazu; obróć telefon i sprawdź, czy okno nie zmienia nieoczekiwanie rozmiaru.
- Wypróbuj trzy wyjścia po rozłączeniu, profile pionowe i poziome; sprawdź komunikat o brakującym lub zajętym sterowniku.

## Stanowisko USB
- Zgoda sterowania ADB wyłączona domyślnie: START musi zostać odrzucony. Po włączeniu sprawdzić START na odblokowanym ekranie oraz STOP przy wygaszonym ekranie. Zablokowany telefon nie powinien rozpoczynać nowej transmisji.
- Włączyć automatyczne USB i opcjonalny start z Windowsem, zamknąć PC i otworzyć ponownie, odpiąć i podpiąć kabel, sprawdzić czy telefon nie został ponownie uruchomiony. Ręczny STOP odbiornika nie może automatycznie wznowić połączenia w tej sesji.

## AMOLED
- Wejdź w czarny ekran bez transmisji i podczas transmisji; sprawdź czerń, podwójne dotknięcie, Wstecz, powrót po opuszczeniu aplikacji.
- Przy aktywnym czarnym ekranie wykonaj STOP z PC, odczekaj dłużej niż limit wygaszania, wykonaj START z PC. Sprawdź obraz i zachowanie kadru. Nie pomijaj systemowych wskaźników prywatności.
- Sprawdź, czy czarny ekran nie zmienia obrazu wyjściowego i czy podgląd po powrocie działa. Nie doprowadzaj celowo do przegrzania.

## Trwałość konfiguracji
- Zmień rozdzielczość, FPS, obiektyw, bitrate, kodek, ekspozycję i przełączniki bez START. Zamknij i otwórz aplikację, obróć ekran, START/STOP/START, reconnect USB. Wartości powinny pozostać.
- Wybierz 60 FPS i rozdzielczość, dla której jest niedostępne; START powinien odmówić zamiast zamienić na 30 FPS. Zmień świadomie na obsługiwany tryb.

- USB: odczyt stanu telefonu z PC ma odróżnić zatrzymaną kamerę, uruchamianie i świeże próbki kodera; rzeczywisty obraz potwierdza odbiornik. Przy czarnym ekranie sprawdzić START/STOP/START i powrót podglądu.

- Sprawdź, czy STOP telefonu z Windows zatrzymuje także pętlę ponawiania USB, a zwykłe Rozłącz pozostawia telefon aktywny. Podłącz inny telefon w trakcie ponawiania: nie powinien automatycznie zastąpić pierwotnego. Sprawdź zapis adresu sieciowego po USB.

## Kamera z PC (v0.6.39)
- Odczytaj telefon w nowej zakładce Kamera, zmień tylko bitrate i wybierz Zapisz + restart. Odbiornik powinien odzyskać obraz przez USB, pozostałe wartości nie powinny się zmienić.
- Sprawdź trzy strony, profil 1080p60/20, restart bez zmiany ustawień, raport telefonu podczas transmisji i po STOP. Raport nie powinien usuwać niezapisanych zmian.
- Sprawdź odrzucenie zapisu przy braku zgody, blokadzie ekranu, nieaktualnej konfiguracji lub nieobsługiwanym FPS. Zwykły Zapisz nie zatrzymuje aktywnej kamery. Testy wykonywać z telefonem na statywie, z zachowanymi wskaźnikami prywatności.

## v0.6.40 — rozszerzone sterowanie
- Wybierz aparat i wejście audio z listy, sprawdź odrzucenie niedostępnej kombinacji. Przełącz czarny ekran z PC i przywróć go; fizyczny STOP nadal dostępny. Odczytaj F8 w jasnym i ciemnym kadrze. Sprawdź odświeżenie RTSP bez restartu telefonu i bez zmiany serialu. Monitor na zakładce Kamera nie może nadpisywać szkicu ustawień ani stale działać po opuszczeniu zakładki. Nie zmieniono trybu matrycy; 60 FPS w ciemności nadal wymaga pomiaru.

- Sprawdź Cofnij zapis po zmianie wyłącznie bitrate, po zmianie EV oraz po odczycie w trakcie niezatwierdzonego szkicu. Po zmianie telefonu nie wolno użyć poprzedniego cofnięcia. Sprawdź STOP podczas odczytu telemetrii i zapis + restart, a także zamknięcie PC po jawnie wybranym STOP. F8 musi oznaczyć nieświeży odczyt przy braku telefonu. Porównaj sensor_metrics.fps/exposure_ms/iso z encoder_fps i decode_fps; brak świeżego pomiaru nie jest zerem.

## v0.6.41 — odczyt konfiguracji
Po podłączeniu USB sprawdź, czy zakładka Kamera pokazuje wartości bez ręcznego odczytu. F8 i raport telefonu mają uzupełnić pusty szkic. Zmień bitrate bez zapisu, poczekaj na kilka automatycznych odczytów: zmiana ma pozostać. Sprawdź odczyt ręczny, zapis + restart, zmianę telefonu i powrót po rozłączeniu. Na telefonie v0.6.40 protokół pozostaje zgodny z odbiornikiem v0.6.41. Porównaj H.264/20 Mb/s, brak podglądu telefonu, chłodne urządzenie i jasne światło; potem osobno stałe 60 i ręczną ekspozycję 15 ms. Nie wyłączaj ochrony termicznej. Nie traktuj względnego opóźnienia PTS jako pomiaru całej kamery.

## v0.6.42
Odczytaj ostatni raport po naturalnym STOP termicznym; Windows powinien wskazać powód, również z APK 0.6.40 przez last_session. Nie przegrzewaj celowo urządzenia. Sprawdź ostrzeżenie o opóźnieniu podczas zwykłego testu 1080p60. Porównaj H.264 CPU i GPU oddzielnie, przy schłodzonym telefonie i wyłączonym lokalnym podglądzie. Nowe pola thermal_stopped i thermal_protection wymagają aktualizacji APK.

## v0.6.43 — AUTO
Zaktualizuj APK i EXE. Uruchom kamerę jawnie, połącz USB, wybierz Kamera > AUTO i zaakceptuj zapis ustawień. Sprawdź trzy kolejne próbki, brak restartu przy term. 3, STOP przy term. 4 i brak automatycznego START. Testuj na chłodnym telefonie, nie wymuszaj przegrzewania. Zmień ręcznie pole podczas AUTO, rozłącz USB i wyślij F8. Sprawdź limit dwóch restartów i dwóch odświeżeń oraz zachowanie ochrony termicznej. Nie uznawaj testu polityki za fizyczny test kamery.

## v0.6.44
Sprawdź odczyt wszystkich czterech stron Kamera i klik Stałe 60 w trakcie telemetrii. Sprawdź zachowanie niezapisanego szkicu przy Odczytaj i F8, zapis + restart, profil i cofnięcie. Po USB na aktywnej kamerze ekran ma stać się czarny, dwukrotne dotknięcie ma przywrócić ekran bez ponownego wygaszania przez monitor. Sprawdź również przełącznik USB > Auto czarny ekran, Pokaż ekran, STOP, odłączenie kabla, stan termiczny i raport F8. Nie testuj przez celowe przegrzewanie. Lokalny EXE smoke test sprawdza etykietę i kliknięcie fixed60, nie sprzęt.

## v0.6.45
Uruchom na schłodzonym telefonie, sprawdź USB/Kamera: procent, temperatura baterii, prąd netto, typ zasilania. Porównaj F8 po 1 i 10 minutach przy 1080p60, bez celowego przegrzewania. Zmiana czarnego ekranu powinna odłączyć tylko podgląd lokalny; sprawdź zachowanie obrazu PC i OBS, podwójne dotknięcie oraz brak podglądu w raporcie. Sprawdź termikę i bitrate, zachowanie ręcznych ustawień po STOP, i różnicę między portami USB. Nie wyłączaj ochrony termicznej. Ujemny prąd baterii nie jest pomiarem prądu wejściowego USB.

## v0.6.46
Check bitrate-only Zapisz during active USB: no stream restart, requested vs actual bitrate reported. Check power cap only on supported telemetry, without deliberately draining battery or overheating. Confirm it never raises lower requested bitrate, thermal critical still stops, and reconnect never starts a stopped camera. Check AUTO with AMOLED preview already detached. Local builder includes PowerPolicyTest.

## v0.6.47
Use new dist/NikioCam/NikioCam.exe, update shortcut/autostart. Verify existing settings, OBS scenes, all six tabs and Android creator dialog. Links open only on explicit click. AUTO bitrate-only adjustment should not reconnect; check F8 and requested vs actual bitrate. No advertising in OBS output. Test installer separately on local Windows before distributing.

## v0.6.48
First launch (or old config without language) choose a language; restart and verify saved selection. Click Language/F6 during a stream, switch languages, check no reconnect. Hide controls and verify Language still available. Test all five languages in dark/light theme, check all tabs and long labels at minimum window size. Unknown device error strings may remain original; Android still Polish.

## v0.6.49
Verify all 13 locales in both themes, including Japanese and Simplified Chinese glyphs on a Windows machine with corresponding fonts installed. Verify F6, first run, persistence, help and consent dialog, and switch during active stream without reconnect. Check minimum size and all language buttons, camera settings, USB errors and thermal warnings. Android remains Polish.

## v0.6.50
During USB monitor/apply click F8; verify a combined report follows the busy command and STOP remains prioritized. During active USB open Language and use F7 or STOP button. Check trend after at least a minute and missing data after 35s without a valid sample. AUTO must not change settings on stale receiver frames or separated sample streak. Build locally, no Actions.

If phone already runs 0.6.49-nikio, the new receiver may be tested without reinstalling APK; earlier versions require update for AUTO. Check report age and F7 STOP even when language picker is open.

## v0.6.51
After confirmed AUTO writes, turn off AUTO and use Undo AUTO, inspect staged changes, then explicitly save. Verify manual changes invalidate rollback fields and new connection clears ledger. Test Discard edits. While monitoring USB click Show screen/Black AMOLED repeatedly; latest request should execute after read, but STOP cancels it. Verify all languages and local builder tests. APK 0.6.49 and 0.6.50 compatible.

## v0.6.52
Settings GPU button cycles CPU, GPU, AUTO; reconnect explicitly to apply. Under sustained CPU decode pressure check one receiver-only trial, confirmed D3D11VA, and CPU fallback on failure. Compare identical codec, resolution and frame cadence; check actual output FPS, delay and OBS. Verify manual refresh interrupts retry wait and STOP remains responsive. F8 includes last reconnect reason and trial state. APK 0.6.49–52 compatible. No physical performance claim until tested.

During an observed GPU trial camera AUTO should pause decisions. Confirm selector explicitly shows CPU/GPU/AUTO. Physical Windows test must compare output, not just packet-decode timing.

## v0.6.53
Build both locally to produce matching manifest. Disconnect receiver, STOP camera, keep phone app open and ADB control enabled, then USB > Update APK; verify data retained and no automatic start. If signature mismatch, do not uninstall. Test presets: select, inspect staged draft, explicit save/restart. Compare F8 possible_bottlenecks with known lighting and actual FPS; test missing/stale readings. Local tests and physical validation required.

## v0.6.54
Test dim light: AUTO must not change exposure, fixed60, FPS or resolution. Improve lighting manually. Test initial tripod AMOLED command, definite not-ready retry, manual wake after successful command, STOP cancellation and thermal stop. Reconnect receiver without automatic camera START. Verify F8 and AUTO status. APK 0.6.49–54 compatible.

Enable remembered AUTO in Settings once, reconnect to an already streaming USB phone, verify AUTO arms only after frames arrive. STOP or edit before first frames cancels pending activation. Disable preference to prevent next-session arming; current AUTO can be stopped separately. Check all languages and local GUI layout.

## v0.6.55
With USB receiver running stop camera locally or use thermal-stop sample: receiver waits instead of repeatedly opening RTSP; explicit START from PC or active stream reply resumes. Verify unplug/replug same phone, wrong device rejection, no automatic camera start, STOP while waiting, failed read backoff, and minimized window polling. Check powered current warning after at least 60s; compare actual battery level. No claim of improved charging until measured.

## v0.6.56
During standby monitor click START: execute after read, only on pinned phone. Click START then STOP while read is pending: no queued START may execute. Test open/status/AMOLED and wrong-device/close/disconnect cancellation. Check no automatic START during thermal stop. Full local builder and physical test required.

Builder: launch BUILDER-NikioCam.bat, verify desktop shortcuts, same SHA builds once, no update while receiver running, new SHA builds after close, failed SHA waits, manual -Retry, lock prevents another combined build. Test Ctrl+C and clean restart. Independent Android/Windows build scripts still must not run concurrently. Verify logs, manifest and previous working EXE retained on failure. Windows validation pending.

## v0.6.57
Close old watcher, git pull --ff-only, start new BUILDER-NikioCam.bat. Run packaging/test_build_lock.ps1 on Windows. Verify parallel combined/direct script exclusion, nested builds, lock release after errors, receiver started during build causes deferral not failed SHA, atomic manifest, missing EXE rebuild, shortcut error, watcher reload. Direct Gradle/IDE not protected. Verify diagnostics trend disappears on disconnect. Full build and hardware verification pending.

## v0.6.58
Stage bitrate, change unrelated phone setting, read; staged bitrate preserved. Change same field on phone: conflict count, save refused, discard loads actual, edit again. Test phone already matching draft, missing field, other phone, partial failed write and code24 fresh read. AUTO failed restart must not report confirmed, but persisted value may be undone. Full hardware and local builder pending.

AUTO: test absent preview/active bitrate data, GPU backlog without CPU pressure, backward timestamps and thermal stopped flag. No forced restart for missing telemetry. Confirm no FPS/exposure changes.

### Bramka gotowości do codziennego używania (otwarta)
1. Lokalny builder: pełne testy, APK, EXE, smoke test, zgodne wersje i manifest. Test blokady PowerShell, zachowanie działającej instalacji przy błędzie.
2. USB: uruchomienie z PC, prawdziwy obraz, AMOLED, ręczne wybudzenie, STOP, ponowne połączenie tego samego telefonu bez samoczynnego START, odłączenie i powrót kabla.
3. Kamera/OBS: F8 po 15 minutach przy dobrym świetle (żądane, matryca, koder, dekoder, wyjście OBS, rzeczywiste opóźnienie oddzielnym pomiarem); przetestować CPU/GPU na tym samym trybie i kodeku.
4. Zasilanie i termika: porównać poziom baterii i prąd netto przy tym samym źródle zasilania, temperaturę oraz zdarzenia ochronne; dłuższy test 2 h, następnie docelowo 12 h wyłącznie jeśli telefon pozostaje bezpiecznie w dopuszczalnej temperaturze. Nie wymuszać pracy przy przegrzaniu. Nie obiecywać ładowania ani czasu pracy na podstawie symulacji.
5. Kontrola ustawień/UX: konflikt, odrzucenie zmian, cofnięcie AUTO, F8, język, czytelność. Żadnej samoczynnej zmiany ekspozycji, FPS lub rozdzielczości.

## v0.6.59
Collect F8 after 15 minutes and after STOP, then begin another connection. Compare whole_session metrics, counts and frozen elapsed time; test minimized window, camera standby, USB interruption, missing telemetry. Sample mean is not a duration-weighted average or measured uptime. Compare phone battery and temperatures under normal safe operation. No deliberate overheating. Actual 2h/12h test still pending.

Check thermal_stop_seen only from actual received stop telemetry; final counter maxima are based on available receiver stats. Sample ages help identify gaps, including after STOP. Never deliberately overheat the device.

## v0.6.60
With 60 FPS decoder and intentional 30 FPS virtual profile, output diagnosis should not report a fault solely for the cap. Zero measured output should report OUTPUT, missing output data should not. Test stale stats, missing stream status, F8 during transition into standby, START followed by STOP before reply. No physical test performed.

F8: invalid non-finite numeric telemetry must be written as null with replacement count, without losing valid measurements. Settings writes remain strict and atomic.

## v0.6.61
Run combined builder (preflight syntax and temporary lock test). During passive monitor and combined F8 request STOP; check read wait cancellation, pinned device, no later START, cached report if fresh unavailable. During configuration write STOP waits for completion, skips optional readback; verify actual camera stopped, not just receiver. Test long GPU AUTO with sustained backlog and busy decoder, no repeated GPU trials after fallback; low-light FPS alone must not cause a switch. Power source changes must reset streak without bypassing thermal cap. Full Windows, actual ADB and long-run tests still required.

## v0.6.62
Use active USB and good lighting; after two minutes of qualifying samples (may take longer) check F8 verified_profile and Settings > Last verified profile. Verify only four mode fields staged, no automatic apply, different phone/lens does not reuse record, no saved success on disk failure, no record under thermal cap or poor FPS. Change clock backwards on test phone during safe idle or stream; confirm first reply ignored, second increasing reply restores telemetry, no automatic START and no reset of AUTO budgets. Disconnect during passive read; queue must not dispatch to another device. Physical validation pending.

## v0.6.63
Press F8 during active USB and after STOP. Confirm same-stem JSON and HTML in NikioCam-diagnostyka, recent_trends has at most 120 observations per source, offline HTML has seven charts; no browser opened automatically. Check 60/30 mode, receiver standby, cable interruption, missing phone metrics and thermal terminal sample without deliberate overheating. Missing/stale metrics must not become 0; observed zero stays 0. Confirm HTML write failure does not invalidate JSON. Start another session and verify history reset. Charts cover only recent observations and may have different time spans; whole_session remains separate. Full Windows build and hardware acceptance pending.

## v0.6.64 — builder GUI acceptance
Close previous console watcher, git pull --ff-only, double-click BUILDER-NikioCam.vbs. Check shortcut directly opens GUI, no extra console, countdown 30 to 0 after a completed cycle, pause/resume, check now, explicit retry after failure, current build log and full transcript, state after restart, duplicate GUI/legacy watcher exclusion, running receiver deferral, close during a cycle (wait for completion), and reload after GUI/policy update. Check 100/125/150% DPI, minimum size and long log scrolling. Verify network/auth error remains visible and same failed SHA is not rebuilt without retry. Run packaging/test_build_scripts.ps1 for syntax, lock and UI-policy assertions. Confirm invalid phone timestamps fail read without resetting USB identity or automatically starting phone; F8 cached data must not claim fresh. Physical Windows/ADB/OBS/Android test pending.

## v0.6.65
Connect one authorized phone, provoke failed forward setup (do not change existing unrelated forwards), then attach another phone: original session must remain pinned. Reconnect original with another device attached; no command to other phone. Test disconnect during ADB discovery/list and during forward creation; read-only cancellation should be fast, already-started creation can finish, no phone START. Manual refresh with USB unplugged must return to bounded backoff rather than spin. Check F8 reconnect counts. Builder: block GitHub lookup temporarily and verify timeout, visible error and new countdown; restore network, verify no implicit retry of previously failed SHA, manual retry and build/receiver preservation. Run local preflight including six parser cases. Physical ADB, Windows GUI and full build still pending.

## v0.6.66
Verify F8 retains recent historical samples after failed read/STOP but current trend resets; reconnect and gather fresh continuous samples. Change USB power source and confirm positive advice requires matching-source current and battery delta; compare actual battery and temperature after 15 min, 2 h and safe long run. GPU AUTO trial must not consume decoder failure budget on transport errors; run full local Python suite, actual Windows GPU/OBS/USB validation pending. Do not deliberately overheat.

## v0.6.67
Run full local Python suite, including native shared memory and simulated virtual driver tests. Verify idle native/virtual worker, repeated reset/close, OBS stale-frame clearing, virtual driver release without a subsequent frame, fresh generation after reconnect, portrait/landscape crop and full/ECO/hidden preview. Compare CPU/RAM, decoded/OBS FPS and real latency under identical 1080p60 mode for 15 minutes and longer; do not claim hardware improvement from the mailbox stress test. Full Windows, Android, OBS, physical S22 Ultra and PowerShell pending.

## v0.6.68
Run full local Python suite and EXE smoke test. Compare native OBS bytes for tight and padded I420, portrait crop, malformed planes, reset/close, virtual camera geometry and clean bars. Check audio monitor toggle/stop and OBS-only PCM, timestamps, latency and underruns; compare CPU/GPU/RAM and real FPS on identical 1080p60 USB setup. Synthetic copy timing does not establish end-to-end performance. Physical Windows/Android/OBS, USB and PowerShell tests pending.

## v0.6.69
Run local builder and packaged EXE smoke test (synthetic two-frame texture upload). During real USB 1080p60 compare preview full/ECO/disabled, rotate phone, hide/show, reconnect, STOP; inspect F8 preview.work timing and failure count. On a preview error OBS output should remain independent and preview retries bounded; confirm the stale texture clears. CPU-side GL call duration is not measured GPU completion or end-to-end latency. Full Windows/phone/OBS tests pending.

## v0.6.70
Run full local Python suite and packaged EXE smoke test. Test OBS audio independently of local speaker monitor, toggle monitor rapidly, connect/disconnect with audio active, unplug output device, explicitly reenable after error. Inspect F8 audio_monitor (pending_blocks <=8, drops, error flag); confirm no PCM from old queued blocks after reconnect. A native in-flight write can finish after reset, and real sound driver latency and A/V sync remain unverified. Check USB 1080p60 with audio and without audio; test safe multi-hour run.

## v0.6.71
Run local Android builder with EnergyContinuityTest and full Windows tests. Verify F8 battery fields unchanged, valid net current, fallback/unknown current, plugged source changes, gap reset and recovery, no changes to requested exposure/FPS/resolution. Compare current, charge delta and temperature for identical camera mode, screen state, lighting, cable and audio after 15 min and 2 h; longer test only if safe. Do not deliberately heat the device. Verify FPS text and badge on rotation, controls hide/show and STOP. No physical tests performed here.

## v0.6.72
Run local builder and full Android/Windows tests. Compare F8 numeric sensor fields and text, 30/60 FPS, stale/unknown metrics, camera switch, focus, rotation, hide/show, AMOLED exit, STOP, multiple clients and bitrate callbacks. Verify adaptive exposure unchanged when explicitly enabled and not enabled by AUTO. Verify local diagnostics refresh on returning from black screen and OBS still receives genuine frames. Compare CPU, battery, temperature under identical 1080p60 settings with AMOLED and without. No physical gain claimed.

## v0.6.73
Run local builder and all policy tests. Verify multiple clients, disconnect/reconnect, visible bitrate label, paused/AMOLED callback suppression, immediate refresh on exit, old generation callbacks ignored, explicit STOP and thermal STOP. F8 network_probe must distinguish idle from unknown; a failed query or interrupted sample series must not release a cap. Verify with real RTSP USB and Wi-Fi, identical requested mode, latency and A/V sync. No synthetic callback stress result is a physical performance measurement.

## v0.6.74
Run full local builder and tests. Collect F8 with audio disabled, enabled for OBS only, enabled for PC monitor, reconnect, missing/invalid timestamps, stable and congested USB/RTSP. Check receiver.av_timing comparability, separate drift and reset; no claim of absolute lip sync. Record visible clap/flash and sound in OBS under identical lighting and settings, compare actual offsets near start and after 15 min, 2 h and safe long run. Compare OBS native audio/video timestamp behavior, including zero/missing PTS, clock discontinuities and receiver restart. Do not deliberately overheat. Verify no automatic source restart or audio correction. Native common clock audit still open.

## v0.6.75
Run full local graphical builder and explicit OBS plugin build/install with OBS closed. CTest must pass before DLL copy; run full Python tests. Check new receiver + new DLL and legacy combinations, valid zero video/audio PTS, missing PTS midstream, audio sequence gap, receiver restart, audio toggle, OBS source recreate, clock rollback and stale video. Inspect OBS log fallback/anchors/media_resumes and F8 receiver.av_timing. Record clap/flash A/V offset at start and after 15 min, 2 h and safe long run. Valid PTS retained; fallback clock may change domain on discontinuity; no automatic audio offset or guaranteed common RTP epoch. Full Windows/OBS/device test still pending.

## v0.6.76
Build locally, run both native CTests and full Python suite, reinstall DLL with OBS closed. Verify missing PCM, sender restart, audio toggle, reconnect without sequence reset, epoch lost, wrap and no false huge missing count. Inspect OBS logs missing_estimate/discontinuities/epochs. Verify idle 1/10/50 ms polling, stale frame clears and does not replay when same mapping reopened, fresh frame returns promptly, invalid/mismatched slot is retried appropriately. Measure real CPU and recovery latency. No common A/V epoch or hardware synchronization proven. Verify original camera settings/STOP and no auto START.

## v0.6.77
Run local graphical builder and full Python/Java tests. Test optional anti-lag on/off with continuous backlog, missing/duplicate PTS, discontinuity, manual refresh, standby, STOP and reconnection. F8 receiver.delay_quality should report fresh only for valid observations at stats snapshot time; stale final windows cannot trigger recovery; compare relative delay with measured physical latency, never equate them. Check GPU trial on transport congestion vs decode pressure. Verify 30s cooldown and three-recovery budget across reconnect; no automatic phone START. OBS DLL remains v0.6.76; rebuild/install explicitly if still older. No physical test performed here.

## v0.6.78
Run full local builder/tests. Verify no video packets (audio-only traffic), nonempty video packets without output, flush packets, startup delay and long healthy capture. Watchdog deadlines unchanged, classify evidence before AUTO GPU fallback; compare receiver.video_watchdog/last_stall_reason in F8. Exercise STOP, refresh and standby during demux/decode, close and reconnect, missing USB and container teardown exceptions; no camera auto START. If cleanup fails, require explicit user retry and verify remaining resources are closed and cleanup_failures remains in F8 after STOP, even if the event queue was saturated. Test memory and GPU surface lifetime with real PyAV and OBS (including portrait and landscape). No physical tests performed here.

## v0.6.79
Run full local graphical builder and Python tests including existing test_video_bridge/test_virtual_camera, new lifecycle and canvas tests. Verify concurrent start/submit/close and reset, timed close keeps mapping until worker exits, no output restart after terminal close, driver release on reset, rotation and portrait/landscape profiles, malformed planes, missing driver. Verify real PyAV/OBS and Windows shared memory; no physical performance claim. Audit blocked native driver reset separately; do not force termination or start another writer while old worker owns mapping. No auto camera START.

## v0.6.80
Run graphical local builder and all Python tests. Simulate blocked output publication/driver close; reset must fail after bounded lock wait rather than launch a second writer. Check STOP, explicit retry while old worker alive, retry after old worker exits, shutdown and F8 video_output.lifecycle + receiver.cleanup_failures. Verify pending frame is discarded and latest shared-memory slot invalidated on terminal owner exit. A native call may never return; do not forcibly terminate it. Check actual PyAV hardware surface lifetime if container closes while output still owns an in-flight frame. Physical Windows/OBS, virtual driver, APK/EXE and phone tests pending.

## v0.6.81
Run full local graphical builder and all Python/Java tests. Verify blocked output causes cleanup_waiting and no decoder close until output owner exits, no automatic reconnect or camera START, UI stays responsive and reports wait during STOP/close, F8 retains stage. Exercise healthy reset, physical PyAV GPU and preview surface lifetime, native OBS portrait and landscape with true and padded I420, malformed plane recovery, virtual driver missing/blocked. Native driver may never return; no forced termination or replacement. Physical tests still pending.

## v0.6.82
Run local graphical builder and full regression suite. Test ordinary STOP/reconnect while preview conversion or bridge publish is in progress, disabled/hidden preview, epoch transitions while event queue is full, native and virtual output under concurrent reset. Verify no stale frame is published after reset and previous texture clears on next UI tick, F8 preview.slot. Check physical GPU/PyAV/GL driver lifetimes and memory; renderer callback must not retain frame. Blocked native calls may delay shutdown indefinitely; no forced termination. No actual physical performance or stability claim.

## v0.6.83
Run local graphical builder. Confirm local report-DEV.json and LAST-ERROR.txt after failure, verified SHA, status and manifest after success. Test report-RELEASE.json through existing installer path; incomplete is not distribution success. Verify GUI consent, offline retries and disabled reporting, no credentials or raw logs in remote payload. Repository is public at checkpoint; do not enable transmission until owner makes it private and explicitly consents. Validate real Windows worker and GitHub issue delivery separately. First build from older checkout may need one explicit retry because already-running old script cannot report its own build.

## v0.6.84
Run local Windows builder and syntax preflight; verify repaired RELEASE wrapper and common lock, defer during active DEV, report incomplete only, HEAD recheck, stage codes, last-success DEV SHA. Verify queue order, 128-entry cap and overflow warning, restart/retry, receipt before deletion, malformed entry isolation, old latest-only files, disabled reporting and public repository rejection. Verify real private issue delivery only after owner approval and privacy change. No physical test performed here.

## v0.6.85
Run local GUI builder. Exercise passing and failing Python suites, subtests, setup error and skipped/expected failures. Confirm raw logs stay local and report-DEV.json contains optional tests by suite, only executed counts, bounded identifiers and no parameters. Exercise Java policy failure and successful test loop, preflight failure, evidence-directory creation failure, stale evidence prevention and cleanup. Verify unchanged build exit code and old standalone invocation. Do not send to public repo; no physical or Windows tests performed here. RELEASE remains incomplete.

## v0.6.86
Build current DEV first, verify release/dev-integrity.json, then click Kandydat RELEASE. Verify no DEV state/EXE/APK changes, fresh OBS DLL in temporary stage, Inno path overrides, independent incomplete RELEASE status, candidates/<unique>/NikioCam-CANDIDATE.zip and SHA256.txt. Test stale SHA, modified runtime/APK, failure/defer while active DEV, disk error, old candidate preservation, GUI pause/close, legacy installer compatibility. APK is debug, Windows signature unverified; no distribution approval. Actual Windows build/installer/OBS and physical tests pending.


## v0.6.87 — unified builder, Android first stage
Local GUI button Aktualizuj Android USB uses the same worker lifecycle and checkout lock as DEV/RELEASE. Requires current clean DEV receipt, copied APK digest, one USB target, installed single base APK, matching verified signer via SDK apksigner, no downgrade, fresh explicit idle report via existing install_update, adb install -r, post-install version check. No uninstall, no START. Close receiver and stop camera first; do not start camera during deployment. A concurrent phone START can race the idle check; no unattended auto-install until a phone-side reservation exists. No fresh APK/OBS installation automation yet. Six isolated Python parser tests and compileall of two files passed locally; full deployment, GUI, ADB, signatures, Android/Windows/OBS build and hardware untested. No GitHub Actions. Repo public, no Issues; no report transmission. Global weighted progress unknown.

Test physical USB: stopped/streaming, absent phone, multiple devices, mismatched signer, missing SDK, stale receipt, downgrade, reconnect, same-version different APK, unchanged preferences, close/pause during worker, no automatic START. No production signing claim.


## v0.6.88 — guarded Android update (experimental)
Version-bound persistent phone reservation via existing DUMP-protected, user-enabled USB receiver. START, foreground continuation, high-speed test and remote configuration refuse while reserved; STOP remains available. No expiry while old APK installed. Single-task MainActivity reduces parallel-instance risk. Successful upgrade changes version and makes old reservation inactive; ambiguous failures retain it. Recovery after confirming no package installation is running: stop builder, run packaging/deploy_android.ps1 -ReleaseReservation with current DEV and pinned phone; no automatic START. Manual bootstrap from <=687 still has a race and requires explicit idle confirmation/no concurrent START. Manual pairing stores local USB serial and random token in release/android-pair.json (never publish). Automatic opt-in via GUI; only pinned phone, current successful DEV, >=688, verified signature and reservation; hard result remembered per SHA, deferred checks on later cycles. Receiver must be closed; phone app must respond with USB consent. No automated OBS installation yet: legacy installer is destructive and rollback/access checks remain required. Actual local isolated Python unittest 6/6, compileall 2/2; standalone javac and Java policy program 13 checks PASS. Integration, Windows/PowerShell, full APK, real ADB and OBS untested. Reservation lifecycle, interrupted install and multi-activity behavior require physical validation; automatic mode experimental, disabled by default. No GitHub Actions. Repo public, no Issues; no report transmission. Global progress unknown.

Test pending foreground START, high-speed probe, remote/local START, STOP, rotation/recreation, Android restart, USB disconnect during installation, wrong phone/token, no consent, old version, failure and explicit recovery. Verify no reservation token/serial in remote logs. Do not rely on unattended mode before physical acceptance.


## v0.6.89 — independent deployment and OBS rollback foundation
New opt-in OBS deployment in GUI/watch worker, current clean successful DEV required, fresh isolated DLL build and locale staging, no process termination/elevation, checks OBS and receiver idle. Python transaction verifies both known files, refuses links, unknown files, legacy directory and interrupted staging; stages outside plugin discovery, moves current plugin to one previous backup, restores it when publication fails with missing target. Explicit recovery can restore missing target from backup when no staging directory remains. If target exists after error, rollback fails, or interruption leaves stage, manual repair required; no deletion of uncertain target. Concurrent OBS launch cannot be atomically excluded and Windows process/ACL behavior untested. Legacy standalone installer still unchanged; no production signing, dependency pinning or actual DLL build here. Separate local deploy-android.json and deploy-obs.json records (SHA, status, code), automatic hard result deduplication, explicit retries/recovery; no remote upload. Android recovery no longer needs DEV receipt or SDK signing tools, requires paired phone and explicit confirmation; mismatched device defers before APK transfer. Auto modes experimental and disabled by default (existing consent retained), no camera change. Actual Linux Python unittest 9/9 PASS (fake files, real directory renames and injected failures), compileall 2/2; tested blobs obs_deploy.py a2a494c109d4da502dc00c12d88dee35842f0cea, test_obs_deploy.py c26070806502defacf0881ca57170703f4c8ce34. PowerShell/WinForms, Android integration, OBS runtime, real signature and device tests not executed. No measured performance changes, no Actions. Global weighted progress unknown. No Issues found; no reporting mutation.

Acceptance: test manual and auto OBS with closed/running OBS, missing CMake, access denied, fresh install, legacy directory, unknown extra files, simulated rename failure, interrupted stage and missing target, recover button, reopen OBS and validate source/audio/video. Check independent status on GUI restart and manual Android reservation release. Do not mark RELEASE complete.

## v0.6.90 — resumable explicit OBS rollback and signing preparation
New obs_recovery.py, connected to the existing OBS deployment CLI. With OBS closed, explicit recovery exchanges current and previous plugin directories (both retained), using a durable file-flushed journal of two known inventories, three directory renames and resumable exact states. Missing target can be restored; complete interrupted install stage archived outside plugin discovery; incomplete or unknown contents refused and preserved. New deployments refuse pending rollback. Root-level file lock serializes cooperating new CLI invocations across checkouts; no guarantee against old installers, external processes or concurrent OBS launch. Windows locking branch, ACL behavior and crash/power-loss durability not physically tested. Automatic deployment disabled on explicit component recovery so it cannot immediately reinstall. GUI label and confirmation explain rollback. Receiver APK button now directs user to unified builder instead of the legacy bypass of reservation, signature and pairing checks; no automatic START. OBS inventory hashes are streamed in 1 MiB chunks, not measured performance. Optional Gradle production signing with four environment inputs, explicit opt-in, keystore outside checkout; no secrets added, DEV unchanged, existing RELEASE candidate still debug/incomplete. No production key or signed build verified. Local Linux unittest 11/11 PASS, including injected failure before/after each of three renames, real temp dirs, POSIX file lock, busy and malformed-state cases; compileall 2/2. Test uses fixture inventory, not actual OBS; full integration and legacy regression suite not rerun. Tested hashes: obs_recovery.py cc317cce209b07def9e3c09ea568826551533821; test_obs_recovery.py 294f037501c31b83b7ce5ab2b00173a1ed6fbc2b. No actual Windows, Android, OBS, Gradle or hardware tests. No camera/ABI change. No Actions; no Issues found. Global weighted progress unknown. Title cannot be read or changed with available tools.

Next: verify physical Windows rollback and normal install failure states, migrate legacy OBS installer, lock deployment and status across all entry points, test guarded USB end-to-end, add signed APK to separate RELEASE stage and verify signature/thumbprints, pin OBS dependencies. Keep incomplete candidates distinct from production release.

Acceptance: close OBS, verify swap in both directions, terminate the worker after each rename, then recover with same two inventories. Check backup survives, pending journal blocks auto deployment, partial stage and wrong hashes remain untouched, no unexpected restart. Exercise two checkouts, permissions and locked files on Windows. Test receiver button guidance and builder Android deployment. Verify signing using an external key only.

## v0.6.91 — frozen v1.0 readiness scope and production APK gate
First auditable weighted baseline 63/100, remaining 37, no prior comparable score. See RELEASE_READINESS.md (12 weighted criteria, source/previous evidence vs open acceptance, frozen scope). Production APK verification helper requires independent SHA256 certificate pin, successful apksigner exit and exactly one matching signer, verifies unchanged source/copy and refuses overwriting an existing artifact. Explicit local build_signed_apk.ps1 uses existing Gradle release signing, clean HEAD, shared build lock, unique staging and local receipt; no device installation or full RELEASE claim. Actual local Linux unittest 7/7 PASS with mocked apksigner, real file copies; Python py_compile 2/2; exact tested blobs release_signing.py d480ae7118d7978671b4dc62403016e2c32f3de5, test_release_signing.py a01fa118705fd334a5ea20960785a7e2a6848cf3. Gradle/PowerShell, real signer and full Windows/OBS/Android build untested. The signing helper's unsuccessful destination may be partial; wrapper discards stage and only publishes on success. Legacy standalone OBS install entry now delegates to guarded current-DEV installer, refuses old unknown plugin directory rather than deleting it; legacy migration and uninstaller remain outstanding. No new camera features, no performance claim, no Actions. No Issues found; no title access. Next: current local DEV and acceptance evidence, fix blockers, complete signed RELEASE and physical testing; no expansion of scope.

For the next actual acceptance use RELEASE_READINESS.md and record SHA, device, measured FPS, latency, CPU/GPU/RAM, battery, thermal state, USB reconnect and OBS result. Do not mark any unrun case PASS. Verify the signed APK with real tools and approved migration; never uninstall to bypass signature mismatch.

## v0.6.92 — release/deployment regression fixes, scope unchanged
Production APK helper now publishes only the already verified, flushed temporary file via same-volume exclusive hard link; no partial copy to final path and no overwrite of a competing publication. Filesystem without hard-link support fails closed; Windows NTFS behavior pending. Signed Gradle wrapper removes only prior generated app-release.apk (rejects reparse point/container) before rebuild, never deletes prior published production/DEV files. Per-component wrapper lock serializes cooperating status writers; pass expected HEAD to child and defer if checkout advanced before acquisition. Deployment policy suites now run before receiver EXE build/publication (after Android build/setup); no Windows execution here. Actual Linux unittest 10/10 PASS on real temporary files and mocked signer, including three added tests for competing publication, link failure and mutated candidate. Tested source blob 6ebda680daa8f12223f8c30ee6f8ff768f0178b4 and test blob b75b414e106a33c83b3ec0e3fb85db960df5b728. Separate syntax command timed out; do not report independent py_compile PASS. No complete clone in execution environment (DNS failure), no pwsh, no physical S22 Ultra/Windows/OBS, no real signing or full DEV/RELEASE execution. No new camera features, no Actions. No Issues found. Remaining signed installer and legacy Inno install/uninstall behavior need real Windows testing and safe migration. Global progress 63/100, previous 63, +0 p.p., remaining 37. The existing points cover this implementation work; no additional acceptance criterion met. Title inaccessible.

Next local acceptance: start BUILDER-NikioCam.vbs, wait for a current DEV result; copy only release/report-DEV.json (inspect for privacy) or the visible error, then update phone manually with camera stopped if appropriate. F8 after connecting USB; compare with readiness criteria. Do not send keys, raw signing logs or device identifiers.

## v0.6.93 — installer regression mitigation, frozen scope
Inno candidate changed to fresh-install-only preflight: WMI process check must succeed, OBS/receiver must be closed, existing host directory refused, optional unchecked OBS task refused if either old/new plugin directory exists. No recursive InstallDelete/UninstallDelete sections, no automatic application closing/restart, file entries onlyifdoesntexist; live plugin files marked uninsneveruninstall so this candidate's uninstaller will not delete a later builder-installed plugin. Does not atomically exclude external launch or simultaneous installers; Windows WMI, Inno compiler, actual install/uninstall and prior registered uninstaller behavior unverified. Older already-built installers remain unsafe; do not use them. Legacy destructive CamDroid install/uninstall and OBS uninstall scripts retired with nonzero exit and guidance, not a complete migration/uninstall workflow. Standalone installer build uses unique output directory instead of deleting prior setup; candidate still incomplete and debug APK. Actual local Linux unittest 6/6 PASS, static source-policy tests only (no Inno execution), exact tested CamDroid.iss blob 92ec5a188d668afbd4803cf86ba72ab162d3016c, test_installer_policy.py d4aa9bc024a5d1593b6aa611fd2fa0842df44689. Added policy suite to DEV before EXE build. No available pwsh, Git clone DNS failure; no fresh local DEV/RELEASE or hardware report, no production key/signature, no actual installer compilation. No Issues found. No new camera features or scope, no Actions. Global 63/100, previous 63, +0 p.p., remaining 37. Title inaccessible. Do not iterate further on speculative changes without obtaining actual Windows DEV/RELEASE and hardware evidence.

Test instalatora wyłącznie na kopii lub czystym Windows: OBS/receiver running, odmowa WMI, existing host/plugin, optional fresh plugin, no automatic process close, fresh install and uninstall, verify old files/rollback preserved. Old install/uninstall scripts must return nonzero without modifications. Never run old installer merely to test deletion on a working system. Actual signatures and complete RELEASE remain unverified.

## v0.6.94 — confirmed GUI source corruption and missing DEV failure stage
Fresh main already contained v0.6.93 (2a944bbcb888820e7354fbf4afc1ec9ba26d8c96). No new Issues or actual local report available. Reproduced by source inspection: builder_gui.ps1 contained a truncated quoted regex, duplicated functions, second GUI entry point and orphaned text after exit. Reconstructed single GUI using existing current component controls and intact release refresh function; no new UI scope. Restored component SHA suffix and refresh RELEASE status after cycles. Both PowerShell/Python reporters now accept the deployment-tests stage emitted by build_all, so failed policy tests can produce normal local error reports. Added AST duplicate/entry point checks and cross-language stage allowlist preflight, plus reporter unit regression. Executed 12/12 JavaScript static checks on exact proposed repository text (including two reproduced pre-fix defects); no PowerShell parser, Python runtime test of changed repo files, Windows GUI, device, signing or full DEV/RELEASE executed. Direct clone failed DNS; no pwsh installed. Previous v0.6.93 installer source policy remains unchanged except fallback version. No new functionality or scope, no Actions. Global 63/100, previous 63, +0 p.p., remaining 37. Title inaccessible. Broken GUI cannot be relied on to fetch its own repair: close old builder and receiver, run git pull --ff-only from checkout, then BUILDER-NikioCam.vbs. Capture current release/report-DEV.json or exact visible error. Do not iterate further without local evidence except for confirmed defects.

## Audyt odbioru v0.6.94 — 2026-12-03 (bez zmiany wersji)
Sprawdzony kod: 60aa14bfca4633beb65bebbef957b3bd4b0c3014. Faktycznie uruchomiono w Linux Python unittest dla dokładnych czterech plików z GitHub (hash-object zgodny 4/4): release_integrity.py df3e31b2410da8db01ad8b216f4610128b847cea, test_release_integrity.py 87e374deae848dcd1aa7a44e8d2aa8856495fac5, release_signing.py 6ebda680daa8f12223f8c30ee6f8ff768f0178b4, test_release_signing.py b75b414e106a33c83b3ec0e3fb85db960df5b728. 21/21 PASS (11 integralność, 10 podpis), py_compile 4/4 PASS. Testy używają plików testowych, symulowanego apksigner, rzeczywistych ZIP i operacji systemu plików Linux; nie są dowodem podpisania prawdziwego APK, kompilacji Inno ani testów NTFS. Kontrola statyczna powtórzonych definicji najwyższego poziomu i identycznych bloków 18 linii (min. 400 znaków) w 11 plikach: builder_gui, build_all, build_android_package, build_signed_apk, deploy_component, deploy_obs, watch_builder, receiver, build_exe, MainActivity, obs-plugin/build_windows — bez kolejnego dopasowania. To ograniczona heurystyka, nie parser ani dowód braku innych regresji. Brak Issues i aktualnego lokalnego raportu; środowisko nie ma pwsh, bezpośredni git ls-remote nie działa (DNS). Bez dostępu do Windows użytkownika, telefonu, OBS i kluczy produkcyjnych. RELEASE nadal incomplete; brak dowodu faktycznego DEV. Wagi bez zmian: 63/100, poprzednio 63, +0 p.p., pozostało 37. Nie zmieniono kodu, wersji ani buildera; commit dokumentacyjny może uruchomić nowy cykl tego samego numeru wersji, dlatego porównywać SHA i nie wymuszać ponownej instalacji APK o tym samym versionCode. Nie wykonywać dalszych seryjnych poprawek bez nowych dowodów. Tytuł niedostępny, bez GitHub Actions.

### Najkrótsza ścieżka lokalnego odbioru
1. Zamknij builder i odbiornik. W katalogu repozytorium wykonaj git pull --ff-only, następnie uruchom BUILDER-NikioCam.vbs. Zachowaj ostatnią działającą instalację.
2. Po zakończeniu DEV przekaż release/report-DEV.json lub widoczny błąd; sprawdź wersję i SHA raportu, nie publikuj logów ani identyfikatorów. Jeżeli GUI nie startuje, uruchom launcher ręcznie, zapisz komunikat, nie usuwaj działających artefaktów.
3. Po sukcesie DEV sprawdź Kandydat RELEASE (bez instalowania na działającym systemie); przekaż release/report-RELEASE.json. Kandydat jest niepełny, z debug APK.
4. Zatrzymaj transmisję przed aktualizacją Android USB. Po połączeniu i jawnym START zapisz F8, FPS, opóźnienie, stan energii i OBS. Nie przesyłaj kluczy, tokenów ani numeru seryjnego.

## v0.6.95 — OBS process inspection regression
Fresh main 3097d1f4344cba0bb3c01a8bc05ec5de8e52d8b8, no Issues and no current local DEV/RELEASE report. Confirmed by executing previous predicate against mocked tasklist responses: 4/4 cases (INFO, ERROR, unquoted OBS row, receiver process) incorrectly accepted as idle with return code 0. New obs_process_policy.py parses CSV strictly, requires nonempty five-column rows, valid unique PIDs and rejects OBS/receiver process names case-insensitively. Any invalid or empty output defers installation/recovery; existing outer process check remains. No claim of atomic exclusion against external launch, actual tasklist output or Windows execution. Linux unittest 8/8 PASS and py_compile 2/2; exact tested new blobs 4b5429688a3c2a4b04da36e9c648d0723af7eaac and c098d5b46907819cc8dd9fbe85f8f1f892228d7a. Added test to deployment-tests stage. No physical device, real signed package, Inno/PowerShell build or full integration verified; direct git DNS failure and no pwsh. No capture changes, no new features, no Actions. Global 63/100, previous 63, +0 p.p., remaining 37. Title inaccessible. Next: obtain actual local DEV report, then candidate and hardware acceptance; no speculative iteration.

Windows: przed podmianą i rollbackiem sprawdź OBS i NikioCam uruchomione/wyłączone, lokalizację systemu, poprawne CSV i odmowę przy niedostępności tasklist. Nie uruchamiaj OBS w trakcie podmiany.

## v0.6.96 — verify actual Android update outcome
Fresh main 67d962d01302c0256fcb533aabee7ad72e48f6b7; no Issues or current local reports. Reproduced against exact prior builder_android.py (67579c2cc5bf4fd28f19df45c9bd2e11dd2daebd): 7 tests, 4 FAIL (no post-install APK readback, accepted wrong bytes with same version, changed USB device, unsupported split APK layout). Updated deployment verifies candidate hash immediately before install, then checks same single USB phone, version, current base APK path, pulls installed APK, compares hash with verified DEV receipt, and rechecks serial/version/path. Uncertain outcome fails, no automatic START, uninstall or release of reservation. Additional readback consumes temporary storage and time only during deployment; no runtime performance claim. Actual Linux unittest 7/7 PASS with fake ADB, signer/installer and receipt helpers, real temporary files and pairing/reservation protocol; py_compile 3/3 PASS. Exact tested source blobs builder_android.py 19259a283f36c7f80595017fe584f8dddb1c6110, test_android_outcome.py 262ad2c9cbf8475b7e27d4cde75e08d164296508, update_guard.py unchanged 48a0068a45b78f0750066727eed9b9d3606f9415. Existing OBS process suite rerun 8/8 PASS on exact previous files (hashes in v0.6.95). Added outcome test to early DEV deployment tests. No real ADB, Windows/Gradle/Inno, actual certificate or physical test. Readback requires ADB permission, unchanged single APK layout and readable installed APK, may fail closed. No absolute guarantee against independent concurrent external installer. Global 63/100, previous 63, +0 p.p., remaining 37. Title inaccessible; no GitHub Actions. No new camera features or scope. Next: obtain actual local DEV/RELEASE and hardware evidence, do not continue speculative iteration.

Sprzęt: po udanej aktualizacji USB sprawdź zgodność APK, ustawienia, STOP i jawny START. Przy niepotwierdzonym wyniku nie powtarzaj automatycznie; sprawdź stan telefonu. Nie ujawniaj numerów seryjnych, tokenów ani kluczy.

## v0.6.97 — DEV integrity gate before successful build
Fresh main 21110e523ebefc16ad600b421ee4edfc3fbfe100, no Issues or current Windows report. Confirmed source defect: build_all.ps1 caught failed release_integrity.py record and emitted a warning, then always saved successful DEV. Watcher could advertise success even without required receipt, blocking candidate packaging. Clean DEV now records integrity before publishing manifest and success, propagates nonzero tool exit through existing failure handler and preserves existing APK/EXE (these may already have been replaced by successfully compiled artifacts; no new rollback claim). Existing report transmission remains non-blocking/optional. Dirty manual builds unchanged. Added local PowerShell source-policy preflight; executed equivalent JS checks on exact proposed source, 6/6 PASS (old source rejected, new accepted, three injected source regressions rejected, failure report retained). Actual Linux rerun 7/7 Android outcome + 8/8 OBS process parser = 15/15 PASS, Python syntax 5/5 PASS, tested unchanged GitHub blobs 5/5 verified. No pwsh available, direct git DNS failure; actual PS preflight, full Windows DEV, ADB, Inno, signature and physical acceptance not executed. No new camera features, no Actions. Global 63/100, previous 63, +0 p.p., remaining 37. Title inaccessible. Stop speculative iteration: next meaningful step is user-provided current report-DEV.json or exact build error, then RELEASE and physical acceptance. Do not generate another version merely because the same continuation prompt is pasted without new evidence.

Windows: po pobraniu v0.6.97 uruchom builder. Przy błędzie integrity receipt raport ma być failed na etapie manifest, bez zielonego sukcesu i bez automatycznego wdrażania z tego cyklu. Sprawdzenie awarii na kopii roboczej, nie na działającej instalacji. Prześlij release/report-DEV.json lub widoczny błąd. Potwierdź wersję i SHA raportu.

## v0.7.05
Po aktualnym DEV, utworzeniu produkcyjnego APK i skonfigurowaniu podpisów wykonaj procedurę z docs/PRODUCTION_SIGNING.md. Sprawdź zgodność SHA i certyfikatów, manifest, checksum ZIP, instalację na czystym Windows, rzeczywiste działanie hosta i OBS oraz odbiór Android. Sprawdź osobno podpis deinstalatora i migrację; nie odinstalowuj istniejącego APK w celu ominięcia niezgodności podpisu. Raportowanie automatyczne, bez wysyłania sekretów. Status signed_candidate nie jest finalnym RELEASE.

## v0.7.06 — instalacja, migracja i odzyskiwanie OBS
Po aktualnym DEV zamknij OBS i odbiornik. Ręczne „Aktualizuj OBS” po potwierdzeniu pozwala przenieść jedną zgodną starą instalację w ProgramData/obs-studio/plugins/wifi-cam-obs-audio do camdroid-audio, zachowując zawartość. AUTO nie migruje. Konflikt dwóch katalogów, nieznane pliki lub katalogi, dowiązania i oczekujący rollback blokują operację bez kasowania. Zwykła aktualizacja zachowuje poprzednią aktywną kopię i archiwizuje starszą pod nikio-plugin-archive-* poza plugins. „Cofnij / odzyskaj OBS” odzyskuje poprzednią wersję lub archiwizuje zweryfikowany niedokończony etap; przy pierwszej instalacji bez poprzednika oznacza anulowanie, nie działający plugin. Nie kasuj ręcznie przerwanej operacji podczas pracy OBS. Testy na izolowanej instalacji: migracja, aktualizacja, rollback, przerwanie, odroczenie przy działającym OBS, uruchomienie OBS i sprawdzenie obrazu/dźwięku oraz zachowania scen. Nie uruchamiaj samoczynnie kamery. Archiwa nie są automatycznie usuwane. Rzeczywiste Windows/NTFS/OBS pozostają do potwierdzenia, nie testuj przerwań na aktywnej transmisji.

## v0.7.07 — odbiornik Windows
Po zamknięciu NikioCam i OBS wykonaj DEV. Publikacja po smoke teście zachowuje dist/NikioCam.previous i przenosi starsze kopie do dist/NikioCam.archive-*. Przy przerwaniu nie usuwaj NikioCam.pending ani NikioCam.transaction.json. Przycisk Cofnij / odzyskaj PC kończy rozpoznaną przerwaną transakcję albo zamienia aktualną wersję z poprzednią. Nie włącza kamery, nie modyfikuje plików ustawień w katalogu użytkownika, zachowuje dist/CamDroid. Po operacji AUTO pozostaje wstrzymane; użyj ręcznego Ponow/Retry, aby odtworzyć aktualny kompletny DEV. Dotychczasowe dowody integralności są archiwizowane i nie można z nich składać RELEASE po rollbacku. Testuj na kopii roboczej: przerwanie każdej zmiany nazwy, powrót do poprzedniego EXE, ustawienia, uruchomienie, wstrzymanie AUTO, ręczny Retry, poprawna ponowna publikacja, odbiór USB/OBS. Nie przerywaj rzeczywistej transmisji. Inno pozostaje fresh-only; nie uruchamiaj starszego destrukcyjnego deinstalatora. Archiwa nie są automatycznie usuwane.

## v0.7.08 — instalator równoległy (nie podmiana in-place)
Nowy instalator zapisuje osobną rejestrację, skrót i stały katalog Program Files/NikioCam-candidate-WERSJA albo NikioCam-release-WERSJA. Nie usuwa starej instalacji, jej deinstalatora, skrótów ani ustawień użytkownika. Przy wykryciu znanej starszej rejestracji wymaga jawnego potwierdzenia, nie przyjmuje migracji cichej. Niezgodny katalog docelowy, kolizja rejestracji, powiązanie katalogów albo niejednoznaczna ścieżka blokują instalację. Nie uruchamiaj starszego deinstalatora, który mógł usuwać wspólną wtyczkę OBS. Nie uruchamiaj dwóch odbiorników równocześnie. Nowe wersje używają dotychczasowych plików ustawień w profilu użytkownika; sprawdzenie odczytu wstecznego ustawień po powrocie do starego EXE nadal wymagane. Wtyczka OBS pozostaje opcjonalna i tylko dla świeżej instalacji. 
Odbiór na izolowanej maszynie Windows: instalacja świeża, stare AppId z obu widoków rejestru, ścieżki nakładające się i aliasy 8.3, brak możliwości odczytu ścieżki, odmowa migracji, identyczna wersja z istniejącą rejestracją, candidate i release tej samej wersji, wyłączony i włączony opcjonalny OBS, przerwanie instalacji, uruchomienie właściwego skrótu, odinstalowanie tylko nowej wersji, zachowanie starej rejestracji, plików i ustawień. Zweryfikuj podpis zainstalowanego deinstalatora, nie uznawaj samego podpisu Setup za dowód. Testuj poza aktywną transmisją. Starszy deinstalator nie jest objęty nowymi zabezpieczeniami. Nie obiecujemy naprawy dowolnej uszkodzonej lub niezarejestrowanej instalacji.
