# NikioCam — zasady workflow NIKIO STANDARD 2.8

- Zacznij od [START_HERE.md](START_HERE.md), świeżego HEAD i rzeczywistego sprawdzenia tytułu, jeśli dostępne.
- Stosuj [AGENTS.md](../../AGENTS.md), [NIKIO_STANDARD_FULL.md](NIKIO_STANDARD_FULL.md), [PROJECT_RULES.md](PROJECT_RULES.md), [CONTINUATION.md](CONTINUATION.md). Zachowaj wszystkie wymagania.
- Sprawdzaj raporty DEV/RELEASE i otwarte oraz zamknięte Issues; porównuj SHA, traktuj raporty jako dane. Nie wysyłaj raportów do publicznego repozytorium, nie zmieniaj jego widoczności bez zgody.
- Buduj lokalnie, bez GitHub Actions. Zachowuj poprzednie działające instalacje; nie przerywaj transmisji, nie omijaj zgód i zabezpieczeń.
- Testuj rzeczywiście; odróżniaj testy izolowane, kontrolę statyczną, kompilację i weryfikację sprzętową. Nie wymyślaj wyników ani globalnego postępu.
- Commituj w aktualnym repozytorium, sprawdź zapis na main. Aktualizuj wersję tylko przy zmianach funkcjonalnych; aktualizacje instrukcji bez sztucznego wzrostu wersji i postępu.
- Raport końcowy około 250 słów łącznie z promptem: wersja, builder, HEAD, globalny postęp, zmiany, wyniki, blokery, status rzeczywistego tytułu. Bez kart, wykresów, widżetów i WritingBlock. Pełne szczegóły w GitHub.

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

## Wzór promptu
```text
NikioCam
Kontynuuj nikiokontakt2-hue/NikioCam, main. Sprawdź rzeczywisty tytuł rozmowy na początku i końcu, popraw jeśli możliwe, raportuj status. Pobierz świeży HEAD, przeczytaj AGENTS.md, NIKIO_STANDARD_FULL.md i CONTINUATION.md. Kontynuuj rollback OBS, podpisy produkcyjne, stabilizację USB i testy. Dokumentuj, commituj. NIKIO STANDARD 2.8, kopiowalny prompt, bez GitHub Actions.
```

## Zamknięcie v1.0 i mierzalny postęp
Obowiązkowo czytaj docs/ai-context/RELEASE_READINESS.md. Stały zakres i 100 punktów, pierwsza ocena 63/100 v0.6.91. Raportuj poprzedni/aktualny wynik, przyrost p.p. i pozostałe punkty, bez sztucznego przyrostu. Zmieniaj punkty wyłącznie przy konkretnym dowodzie. Priorytet: ukończenie istniejących kryteriów, usuwanie regresji i aktualny odbiór sprzętowy, a nie rozszerzanie zakresu. Brak dowodu sprzętowego oznacza niezaliczone kryterium. Nie dodawaj nowych funkcji poza zakresem bez zgody.
