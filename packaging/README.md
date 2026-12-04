# NikioCam — lokalne wydanie

- Android: `release/NikioCam-Android-v0.6.68-nikio-debug.apk`.
- Windows: `windows/receiver/dist/NikioCam/NikioCam.exe` (cały katalog wymagany).
- Aktualizuj-i-zbuduj-wszystko.bat buduje oba komponenty i zapisuje manifest z SHA256.
- Poprzedni nowy odbiornik: `dist/NikioCam.previous`. Stary `dist/CamDroid` pozostaje nietknięty jako kopia; zmień skróty i ponownie ustaw autostart z nowego EXE, jeśli był włączony.

Instalator Inno Setup ma nowy branding i wersję pobieraną z odbiornika, ale wymaga osobnej lokalnej kompilacji i testu aktualizacji. Nie jest podpisanym publicznym wydaniem. Zachowano application ID, identyfikator OBS, DLL, shared memory i ustawienia użytkownika.

[nikio.pl](https://nikio.pl) • [TikTok @nikio1337](https://www.tiktok.com/@nikio1337) • [YouTube @nikiogaming](https://www.youtube.com/@nikiogaming)

Windows: wybór języka przy pierwszym uruchomieniu; Language / F6. Android pozostaje po polsku.

Windows: 13 języków, wybór w dwóch kolumnach; czcionki CJK wymagają lokalnej weryfikacji.

## Builder ciagly (v0.6.56)
Uruchom `BUILDER-NikioCam.bat` z katalogu repo. Tworzy skroty `BUILDER (NikioCam)` i `NikioCam` (po udanym buildzie), sprawdza origin/main co 30 s, buduje lokalnie po zamknieciu odbiornika. Nie zatrzymuje streamu. Zapisuje ostatnie SHA i wynik w `release/builder-state.json`; po bledzie czeka na nowe SHA. Reczna proba: zamknij builder i uruchom `BUILDER-NikioCam.bat -Retry`. Logi `release/build-*.log`. Blokada dotyczy trybu ciaglego i jednorazowego build_all w tym samym checkout; nie uruchamiaj jednoczesnie niezaleznych skryptow Android/Windows ani recznego Gradle. Nie instaluj samoczynnie APK ani pluginu OBS. Windows EXE pozostaje w dist; skrot jest instalacja uzytkownika bez kopiowania do Program Files. Weryfikacja na Windows oczekuje.

## v0.6.57: migracja buildera
Zamknij stary builder, w repo wykonaj `git pull --ff-only`, uruchom `BUILDER-NikioCam.bat`. Jezeli stary builder oznaczyl juz nowy SHA jako nieudany, uzyj `BUILDER-NikioCam.bat -Retry`. Wspolna blokada obejmuje skrypty kompilacji, setup, plugin i instalator w tym samym checkout. Reczny Gradle/IDE nadal poza nia. Test: `powershell -NoProfile -ExecutionPolicy Bypass -File packaging/test_build_lock.ps1`. Weryfikacja Windows oczekuje.

## v0.6.61
Combined builder runs PowerShell syntax/lock preflight before dependency installation and compilation. Manual: `powershell -NoProfile -ExecutionPolicy Bypass -File packaging/test_build_scripts.ps1`. Physical Windows execution pending. Final manifest refused if HEAD changed during the build; this does not make APK/EXE publication a single transaction.

## v0.6.64 — graficzny builder (glowny)
Zamknij stary watcher. W katalogu repo wykonaj `git pull --ff-only` i uruchom `BUILDER-NikioCam.vbs` (BAT jest tylko zgodnym launcherem). Skrot na pulpicie zostanie naprawiony przez worker. Okno pokazuje stan, 30-sekundowe odliczanie po cyklu, ostatni build, log i przyciski Wstrzymaj/Wznow, Sprawdz teraz, Ponow build, Otworz NikioCam, Logi/release. Wstrzymanie lub zamkniecie czeka na koniec aktywnego cyklu; nie zabija kompilacji ani odbiornika. Pelne logi build-*.log pozostaja w release; podglad jest ograniczony. Wymaga Windows PowerShell 5.1 i WSH, bez dodatkowych bibliotek GUI. Testy GUI i pelna kompilacja Windows oczekuja. Bez automatycznej instalacji APK lub OBS. Wsparcie: https://tipply.pl/@nikio.

## v0.6.65
Odczyt origin/main ma 40-sekundowy budzet oczekiwania, takze dla przekierowanego wyjscia. Nie dotyczy fetch, kompilacji ani calego drzewa procesow. Po bledzie GUI wraca do odliczania po zakonczeniu workera. Lokalny preflight zawiera 6 nowych przypadkow parsera SHA; test PowerShell i GUI oczekuje.

### Raportowanie v0.6.84
Raporty lokalne: release/report-DEV.json, report-RELEASE.json, last-success-DEV.json, LAST-ERROR*.txt i kolejki report-queue-DEV/RELEASE (128 wpisow na tryb, po przepelnieniu najnowszy stan zachowany). Po potwierdzeniu wysylki wpis usuwany. Wysylka tylko po zgodzie do prywatnego NikioCam. Skrypt build_all_packages.ps1 przygotowuje czesciowy RELEASE, nie gotowa podpisana paczke. Nie wlaczac raportowania dla publicznego repo. Weryfikacja Windows pozostaje otwarta.

## Lokalny kandydat RELEASE (v0.6.86)
Najpierw poprawny DEV bieżącego SHA z dev-integrity.json. W GUI wybierz Kandydat RELEASE; skrypt weryfikuje pliki, buduje OBS do osobnego katalogu i pakuje instalator oraz APK debug. Wynik lokalny: release/candidates/candidate-*/NikioCam-CANDIDATE.zip i SHA256.txt. Raport RELEASE pozostaje incomplete. Nie instaluj automatycznie; nie publikuj jako finalny release. Podpis produkcyjny Androida, weryfikacja podpisu Windows i fizyczne testy są odrębnymi zadaniami. Starsze buildy DEV wymagają ponownego zbudowania dla pełnej inwentaryzacji. Nie używaj GitHub Actions.

## v0.6.93
Kandydat Inno jest przeznaczony do świeżej instalacji w nieużywanym katalogu. Opcjonalny plugin OBS tylko jeśli nie ma żadnej z dwóch znanych instalacji; istniejący plugin zachowaj i aktualizuj builderem. Nie uruchamiaj starszych destrukcyjnych instalatorów. Samodzielne budowanie instalatora zapisuje unikatowy katalog release/installer-*; preferuj Kandydat RELEASE w GUI. Inno/Windows nadal wymagają testów. Stare skrypty instalowania/usuwania CamDroid i usuwania OBS są wyłączone; nie usuwają plików. Nie używaj starego zarejestrowanego deinstalatora bez sprawdzenia jego zachowania. Nie jest to finalny podpisany RELEASE.

## v0.6.94 — naprawa uruchamiania buildera
Zamknij stary builder i odbiornik, wykonaj `git pull --ff-only` w istniejącym checkout, uruchom `BUILDER-NikioCam.vbs`. Nie polegaj na samoczynnej aktualizacji uszkodzonego GUI. Po cyklu przekaż lokalny `release/report-DEV.json` (po kontroli prywatności) lub dokładny widoczny błąd. Weryfikacja Windows nadal wymagana.

## Podpisany RELEASE z GUI (v0.7.13)
Najpierw aktualny DEV z poprawnym receipt integralności. Przycisk **Podpisany RELEASE** uruchamia lokalną sekwencję APK, host, OBS, instalator, ZIP i manifest. Wymaga lokalnego środowiska ustawionego przed startem buildera: NIKIO_RELEASE_JAVA (java.exe), NIKIO_RELEASE_APKSIGNER_JAR, NIKIO_RELEASE_SIGNTOOL (signtool.exe), NIKIO_WINDOWS_CERT_THUMBPRINT (certyfikat CurrentUser/My), NIKIO_RELEASE_TIMESTAMP_URL (HTTPS), NIKIO_RELEASE_KEYSTORE (poza repo), NIKIO_RELEASE_STORE_PASSWORD, NIKIO_RELEASE_KEY_ALIAS, NIKIO_RELEASE_KEY_PASSWORD, NIKIO_RELEASE_CERT_SHA256 i NIKIO_WINDOWS_CERT_SHA256 (niezależnie potwierdzone odciski certyfikatów). Nie zapisuj sekretów w repo, logach ani Issues. Brak konfiguracji zatrzymuje RELEASE przed kompilacją; nie ma fallbacku do debug. Odrębny debugowy kandydat dostępny przez build_release_candidate.ps1. Wynik w release/production/distribution-*/NikioCam-SIGNED-CANDIDATE.zip. Nie jest finalnym odbiorem: deinstalator po instalacji, OBS i urządzenie nadal do sprawdzenia. Raport incomplete, krok production-package przy powodzeniu. Brak automatycznej instalacji lub publikacji.

## Obowiązkowa bramka DEV (v0.7.14)
Nowy pełny DEV jest wymagany przed RELEASE i wdrożeniami. `last-success-DEV.json` wiąże aktualne SHA, wersję, manifest i receipt integralności; nie jest już zapisywany przez opcjonalny reporter. Błąd zapisu blokuje sukces i AUTO. Stare potwierdzenia nie wystarczą. Nie usuwa działających instalacji. Raportowanie GitHub pozostaje niezależne, dobrowolne.

## Odbiór zainstalowanego podpisanego RELEASE (v0.7.15)
Po zbudowaniu i ręcznym zainstalowaniu bieżącego podpisanego kandydata z opcjonalną wtyczką OBS zamknij OBS i NikioCam. W GUI wybierz Sprawdz instalacje RELEASE i lokalny ZIP z release/production/distribution-*. Audyt wymaga aktualnego SHA, zgodnej rejestracji instalatora, lokalnego checksum, niezależnych pinów i narzędzi weryfikacji. Czyta pliki, nie uruchamia instalatora/deinstalatora, nie modyfikuje instalacji. Weryfikuje podpis APK/Setup/EXE/DLL/deinstalatora i zgodność runtime z lokalnym manifestem, nie potwierdza podpisu samego manifestu ani uruchomienia deinstalatora. Raport incomplete, krok installed-audit; fizyczny USB/OBS i końcowy odbiór pozostają otwarte. Brak lub inny DLL OBS oznacza niezaliczony audyt, bez podmiany plików. Stary sukces DEV bez obowiązkowego potwierdzenia jest ponownie sprawdzany przez watcher; maksymalnie jedna naprawa przed normalnym oczekiwaniem po błędzie.

## Migracja podpisanego OBS i rollback (v0.7.16)
Podpisany pakiet bieżącego SHA zawiera teraz także camdroid-audio.dll i en-US.ini, zweryfikowane i zapieczętowane wraz z instalatorem. Gdy w OBS jest już stara wtyczka, zainstaluj podpisany host bez opcji świeżej instalacji OBS, a następnie zamknij OBS/NikioCam i wybierz **Zainstaluj podpisany OBS** w builderze. Wybierz lokalny ZIP bieżącego RELEASE. Jawne potwierdzenie wyłącza DEV OBS AUTO; nie włączaj go ponownie, jeśli chcesz pozostać przy podpisanym OBS. Przy wymaganym dostępie do ProgramData nie podnosimy uprawnień samoczynnie. Operacja używa istniejącej blokady i transakcji migracji/podmiany, zachowuje poprzednią wtyczkę, nie uruchamia OBS i nie kompiluje DLL DEV. Podpis DLL musi odpowiadać niezależnemu pinowi, plik locale musi odpowiadać zaufanym źródłom aktualnego SHA. Cofnij / odzyskaj OBS nadal przywraca poprzednią kopię, nie reinstaluje automatycznie. Audyt instalacji sprawdza dodatkowo oba pliki OBS i podpis DLL z pakietu. Raport OBS rozróżnia signed-release. Wersje ZIP sprzed v0.7.16 nie mają nowych wpisów i nie przejdą tej ścieżki; nie usuwaj ich. Nie uznawaj testu plikowego za runtime. Android: zmiana klucza z debug na release bez zgodnego certyfikatu pozostaje blokadą migracji; bez usuwania aplikacji lub obchodzenia podpisu. Fizyczne potwierdzenia nadal wymagane.
