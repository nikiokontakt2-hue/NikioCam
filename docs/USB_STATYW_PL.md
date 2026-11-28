# NikioCam v0.6.33 — stanowisko USB
1. Podłącz telefon kablem danych, włącz debugowanie USB i zaakceptuj autoryzację wyłącznie własnego komputera.
2. W NikioCam Android ustaw aparat, kadr, 1080p60/H.264/20 Mb/s. Włącz „Sterowanie START/STOP z autoryzowanego komputera”. Jeśli chcesz wygasić ekran podczas transmisji, włącz tryb pracy przy wyłączonym ekranie i zezwól na powiadomienia.
3. Uruchom kamerę raz, zamontuj telefon. W Windows w zakładce USB włącz „Automatyczne USB przy starcie” i połącz USB. Odbiornik będzie ponawiał połączenie, gdy kabel lub program zostanie rozłączony. Ręczne rozłączenie kończy próby w danym uruchomieniu; następne otwarcie programu przy aktywnej opcji znów połączy USB.
4. Z Windows można wysłać jawne polecenie otwarcia aplikacji, START (telefon odblokowany, aplikacja na ekranie, aparat gotowy) lub STOP. Polecenie nie omija blokady telefonu, nie uruchamia kamery w tle po restarcie Androida, nie wymusza obejścia ochrony termicznej. Przyjęcie START nie potwierdza obrazu — sprawdź stan odbiornika.
5. Jeśli kamera już nadaje, nie uruchamiaj jej ponownie. Zamknięcie odbiornika nie zatrzymuje telefonu; użyj STOP na telefonie, powiadomienia lub jawnego przycisku PC.
6. Wymaga aktualizacji APK i Windows. Do sprawdzenia na S22 Ultra: zgoda ADB, brak zgody, zablokowany ekran, STOP przy zablokowanym ekranie, ponowne podłączenie kabla, restart Windows, obrót i zachowanie kadru. Nie zakładamy, że blokada ekranu działa na każdym urządzeniu.
7. USB nie oznacza zerowego opóźnienia. Porównaj realny obraz zegara, 20 Mb/s vs 30/60; nie utożsamiaj przyrostu PTS z opóźnieniem end-to-end.

8. W zakładce USB można osobno włączyć „Start z Windowsem” (tylko EXE) oraz automatyczne USB przy starcie. Autostart otwiera widoczny program po zalogowaniu użytkownika, nie uruchamia sam aparatu telefonu. Przycisk „Uruchom i połącz” wysyła jawny START i po potwierdzeniu automatycznie rozpoczyna odbiór USB, jeśli odbiornik był bezczynny.
