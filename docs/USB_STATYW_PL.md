# NikioCam v0.6.33 — stanowisko USB
1. Podłącz telefon kablem danych, włącz debugowanie USB i zaakceptuj autoryzację wyłącznie własnego komputera.
2. W NikioCam Android ustaw aparat, kadr, 1080p60/H.264/20 Mb/s. Włącz „Sterowanie START/STOP z autoryzowanego komputera”. Jeśli chcesz wygasić ekran podczas transmisji, włącz tryb pracy przy wyłączonym ekranie i zezwól na powiadomienia.
3. Uruchom kamerę raz, zamontuj telefon. W Windows w zakładce USB włącz „Automatyczne USB przy starcie” i połącz USB. Odbiornik będzie ponawiał połączenie, gdy kabel lub program zostanie rozłączony. Ręczne rozłączenie kończy próby w danym uruchomieniu; następne otwarcie programu przy aktywnej opcji znów połączy USB.
4. Z Windows można wysłać jawne polecenie otwarcia aplikacji, START (telefon odblokowany, aplikacja na ekranie, aparat gotowy) lub STOP. Polecenie nie omija blokady telefonu, nie uruchamia kamery w tle po restarcie Androida, nie wymusza obejścia ochrony termicznej. Przyjęcie START nie potwierdza obrazu — sprawdź stan odbiornika.
5. Jeśli kamera już nadaje, nie uruchamiaj jej ponownie. Zamknięcie odbiornika nie zatrzymuje telefonu; użyj STOP na telefonie, powiadomienia lub jawnego przycisku PC.
6. Wymaga aktualizacji APK i Windows. Do sprawdzenia na S22 Ultra: zgoda ADB, brak zgody, zablokowany ekran, STOP przy zablokowanym ekranie, ponowne podłączenie kabla, restart Windows, obrót i zachowanie kadru. Nie zakładamy, że blokada ekranu działa na każdym urządzeniu.
7. USB nie oznacza zerowego opóźnienia. Porównaj realny obraz zegara, 20 Mb/s vs 30/60; nie utożsamiaj przyrostu PTS z opóźnieniem end-to-end.

8. W zakładce USB można osobno włączyć „Start z Windowsem” (tylko EXE) oraz automatyczne USB przy starcie. Autostart otwiera widoczny program po zalogowaniu użytkownika, nie uruchamia sam aparatu telefonu. Przycisk „Uruchom i połącz” wysyła jawny START i po potwierdzeniu automatycznie rozpoczyna odbiór USB, jeśli odbiornik był bezczynny.

## v0.6.34 — czarny ekran AMOLED
W aplikacji telefonu wybierz CZARNY EKRAN AMOLED i potwierdź. Ekran aplikacji będzie czarny, telefon pozostanie aktywny i odblokowany; system może nadal pokazywać własne wskaźniki prywatności. Podwójne dotknięcie lub Wstecz przywraca interfejs. Tryb działa także po STOP z komputera; nie włącza ponownie aparatu samoczynnie. Zdalny START działa na dotychczasowych zasadach. Nie jest to sprzętowe wyłączenie ekranu. Dla oszczędności GPU wybierz też wyłączenie podglądu przed START. Po opuszczeniu aplikacji czarny tryb kończy się. Wymaga testu na telefonie. Wystarczy aktualizacja APK, odbiornik 0.6.33 pozostaje zgodny.

## v0.6.37
Przycisk USB nie nadpisuje już zapisanego adresu sieciowego. Zakładka USB zawiera przycisk Sprawdź stan telefonu (wymaga zgody ADB w aplikacji). Stan kodera nie jest dowodem odebrania obrazu. Zaktualizuj APK i Windows razem.

## v0.6.38
W trakcie jednej sesji odbiornik pamięta tożsamość telefonu, aby ponowne podłączenie innego urządzenia nie zmieniało źródła. Polecenia ADB są przypisane do rozpoznanego urządzenia sesji. STOP telefonu z PC kończy ponawianie USB; zwykłe Rozłącz w odbiorniku nie zatrzymuje telefonu. Odczyt stanu telefonu pozostaje na żądanie, bez automatycznego uruchamiania kamery.

## v0.6.40
Zakładka Kamera: Transmisja, Ekspozycja, Obraz, Sprzęt. Odczytaj ustawienia, klikaj pola, zapisz lub zapisz + restart. Sprzęt: wybór aparatu, wejścia audio, trybu tła oraz jawne przyciski czarnego ekranu i powrotu. Ochrona termiczna nadal ustawiana na telefonie. Odśwież odbiornik czyści połączenie RTSP i dekoder bez restartowania telefonu. F8 próbuje pobrać aktualny raport telefonu, oznacza czy odczyt jest świeży. Zgoda ADB i uprawnienia Androida nadal wymagają jednorazowej obsługi telefonu.

### Cofnięcie zmian i telemetria
„Cofnij zapis” przygotowuje wyłącznie poprzednie wartości ustawień, które telefon potwierdził przy ostatnim zapisie. Następnie jawnie zapisz lub zapisz + restart. Funkcja nie przywraca automatycznie ustawień i nie działa po ponownym uruchomieniu programu. Na widocznej zakładce Kamera podczas USB odświeżana jest telemetria; F8 zawiera do 30 ostatnich próbek z tej sesji oraz świeży raport, jeżeli odczyt był możliwy. Odróżniaj FPS matrycy, kodera i dekodera; brak pomiaru nie oznacza 0 FPS. Ochrona termiczna pozostaje lokalna. Zgoda ADB obejmuje sterowanie kamerą, ustawieniami i odczyt diagnostyki; wyłącz ją na telefonie, jeżeli nie chcesz udzielać takiego dostępu.

## v0.6.44
USB > Auto czarny ekran domyślnie włączone. Po wykryciu aktywnej transmisji wysyłane jest jednorazowe polecenie AMOLED. Podwójne dotknięcie, Wstecz lub Pokaż ekran przywraca interfejs; monitor nie włącza ponownie czerni w tej sesji. Nowe jawne połączenie może ponownie uruchomić czerń. Zgoda ADB, aktywna odblokowana aplikacja i ochrona termiczna nadal obowiązują. W Kamera brak wartości pokazuje Odczytaj; kliknięcie pustego pola zleca odczyt i zmianę szkicu po odpowiedzi. Zapis + restart zatwierdza zmiany.

## v0.6.56
Ręczne START, otwarcie aplikacji, stan i AMOLED mogą poczekać na zakończenie pasywnego odczytu USB; kolejka ma jeden slot przypisany do telefonu sesji. STOP anuluje oczekujące polecenia, nie ma samoczynnego START. Po zatrzymaniu termicznym wymagane schłodzenie i jawna decyzja użytkownika.

## v0.6.65
Pierwszy rozpoznany telefon jest przypisany do sesji jeszcze przed przygotowaniem przekierowania ADB. Powrot po odlaczeniu celuje w ten sam identyfikator, nawet gdy podlaczono inne urzadzenie. Nie usuwa cudzych przekierowan. Rozlacz anuluje lokalne oczekiwanie na odczyt przygotowania USB, nie przerywa juz rozpoczetej operacji tworzenia przekierowania. Nie uruchamia samoczynnie kamery. Test na sprzecie oczekuje.
