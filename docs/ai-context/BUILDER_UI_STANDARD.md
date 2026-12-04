# NikioCam — spójny builder NIKIO (WPF)

Wymaganie użytkownika z 2026-12-04: builder NikioCam ma wyglądać i zachowywać się jak pozostałe buildery NIKIO. Referencja tylko do odczytu: NikioYouTubeManager, main, 4d9497e5923b86397ce9750801eb8d6b6010153e, scripts/builder-gui.ps1 oraz zrzuty porównawcze użytkownika. Nie zmieniaj innych repozytoriów.

- WPF, Segoe UI, nagłówek NIKIO / BUILDER, tło #111827, karty #151E2D, obramowania #42516A, akcent #A78BFA, przycisk główny #6542A0. Czytelny stan disabled i skalowanie okna. Bez paska siedmiu obciętych kafelków, bez chaotycznej listy akcji.
- Lewa karta DEV: aktualny stan, rzeczywisty etap, pasek etapów (nie szacunkowy czas), następne/ostatnie sprawdzenie, czas od potwierdzonego sukcesu, wersja EXE i docelowa, SHA i liczniki rzeczywistych testów; start/bezpieczne zatrzymanie/wymuszenie/uruchomienie. SHA DEV oznacza ostatni potwierdzony build, nie automatycznie fizyczny odbiór lub zainstalowany RELEASE.
- Prawa karta RELEASE: ręczny podpisany kandydat, konfiguracja kluczy, folder, audyt; osobny RELEASE AUTO, wyłącznie po jawnej zgodzie, od razu po cyklu poprawnego bieżącego DEV, maksymalnie jedna nieodroczona próba na SHA bez ręcznego Retry. Pełne podpisy, weryfikacja integralności, brak instalacji lub publikacji. Nie myl gotowego ZIP z ukończonym odbiorem.
- Raporty: jawny checkbox zgody, Połącz GitHub, Zgłoszenia, liczba oczekujących. Dotychczasowy prywatny kanał i filtr. RELEASE origin auto/manual/audit oraz stan AUTO w heartbeat. Bez sekretów.
- Osobna zakładka Android USB / OBS / rollback. Zachowaj wszystkie wcześniejsze zabezpieczenia, blokady, zgody, ścieżki odzyskiwania, brak automatycznego START. Logi DEV, AUTO, RELEASE, USB/OBS osobno, ograniczony podgląd i pełne lokalne transkrypcje, kopiowanie wyłącznie streszczenia stanu. Nie zabijaj aktywnej kompilacji; zamknięcie i aktualizacja GUI po zakończeniu workerów.

Lokalny DEV uruchamia testy parsera, ładowania WPF bez wyświetlania, polityki sterowania oraz atomowej publikacji plików. Fizyczny odbiór interfejsu na Windows (różne DPI, rozmiary, logi, bezpieczne zamknięcie, ponowienie) pozostaje wymagany. Nie zmieniaj oceny gotowości na podstawie samego kodu.
