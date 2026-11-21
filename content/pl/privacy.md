# Polityka prywatności

Ostatnia aktualizacja: 21 listopada 2026.

Tłumaczenie dla wygody; obowiązuje wersja angielska.

Ta strona wyjaśnia, co {{ site_name }} przechowuje o Tobie, po co, jak długo i co możesz w tej sprawie zrobić. Opisuje to, co serwis faktycznie robi.

## Kto odpowiada {#controller}

Operator {{ site_name }} i administrator Twoich danych: **{{ legal_operator_name }}**.
Pytania i wnioski: [{{ legal_contact_email }}](mailto:{{ legal_contact_email }}).

## Co przechowujemy i po co {#data}

**Gdy logujesz się przez GitHub.** GitHub przekazuje nam:

- identyfikator i login Twojego konta, imię, bio, link do awatara i pozostałe publiczne pola Twojego profilu GitHub;
- adresy e-mail z Twojego konta GitHub.

Prosimy GitHub tylko o dwa uprawnienia: `read:user` i `user:email`. Przez Twoje konto nigdy nie dostajemy dostępu do Twoich repozytoriów, ani prywatnych, ani publicznych. Nie przechowujemy Twojego tokenu dostępu GitHub po zalogowaniu. Te dane są potrzebne, aby utworzyć konto i rozpoznać Cię następnym razem (wykonanie naszej umowy z Tobą). Twój login GitHub odświeża się przy każdym logowaniu, więc profil zawsze prowadzi do Twojego aktualnego konta GitHub.

**Twój profil.** Nazwa użytkownika, wyświetlana nazwa, krótki opis, „O mnie”, lokalizacja, status (np. „Szukam pracy”), do 10 umiejętności, do 6 linków, przypięte projekty i język. Wszystko poza nazwą użytkownika jest opcjonalne. Wyświetlana nazwa i „O mnie” na początku pochodzą z Twojej nazwy i bio na GitHubie; możesz je zmienić lub usunąć w Ustawieniach. Zapisujemy też adres Twojego obrazu z GitHuba, tylko po to, aby opcja „Użyj mojego obrazu z GitHub” mogła go skopiować; nigdzie go nie pokazujemy. Twoja nazwa użytkownika, wyświetlana nazwa, krótki opis, „O mnie”, lokalizacja, status, umiejętności, linki, przypięte projekty, login GitHub i miesiąc dołączenia są **publiczne**.

**Zdjęcie profilowe i obraz w tle.** Możesz wysłać zdjęcie i szeroki obraz w tle albo raz skopiować swój obraz z GitHuba. Każdy obraz kodujemy na nowo (zdjęcie do 512×512, obraz w tle do 1500×500), co usuwa ukryte metadane, np. lokalizację GPS, nadajemy mu losową nazwę i przechowujemy w naszym magazynie: strony nigdy nie wczytują Twojego zdjęcia z GitHuba. Oba są **publiczne**. Gdy usuniesz lub zastąpisz obraz albo usuniesz konto, plik jest usuwany; kopie zostają w kopiach zapasowych do 14 dni. Bez zdjęcia pokazujemy Twoje inicjały.

**Twój adres e-mail.** Jest przechowywany przy koncie i widoczny tylko dla naszego zespołu. Nigdy nie pokazujemy go na stronie. Dopóki powiadomienia e-mail są w serwisie wyłączone, jedynym wysyłanym mailem jest powiadomienie dla naszego zespołu o wiadomości do wsparcia. Gdy są włączone, wysyłamy na ten adres (albo na inny, potwierdzony w Ustawieniach → Powiadomienia) maile opisane niżej w części „Maile od nas”. Używamy go też, aby skontaktować się w sprawie konta, zgłoszenia lub wiadomości do wsparcia.

**Twoje projekty.** Wszystko, co wpiszesz: nazwa, opis, długi opis, linki, tagi, narzędzia AI, których według Ciebie użyto (pokazywane jako deklaracja autora), zrzuty ekranu i wpisy dziennika rozwoju. Opublikowane projekty są publiczne; szkice widzisz tylko Ty i nasz zespół. Zrzuty ekranu są kodowane ponownie przy wysyłaniu, co usuwa ukryte metadane, takie jak dane aparatu czy lokalizacja GPS.

Możesz opublikować opis budowy projektu: rozwiązany problem, sposób wykorzystania AI, najtrudniejszą część i czas pracy. Oznaczamy te informacje jako podane przez Ciebie. Zapisujemy liczbę wszystkich commitów w domyślnej gałęzi i datę sprawdzenia, aby pokazać udział commitów z Twojego konta GitHub. Gdy zespół poleci projekt, zapisujemy tę decyzję i jej datę. Przechowujemy w pamięci podręcznej grafiki do udostępniania utworzone z publicznych danych projektu i profilu. Usuwamy te pliki po usunięciu projektu lub konta.

**Sprawdzenia dowodów.** Aby przyznawać znaki, sprawdzamy fakty sami (nasz uzasadniony interes w pokazywaniu dowodów, którym można ufać):

- *Repo owner:* pytamy publiczne API GitHuba o repozytorium, które podajesz, i co tydzień sprawdzamy je ponownie. Listę innych współtwórców z GitHuba czytamy podczas sprawdzenia i nie zapisujemy jej. Zapisujemy:
    - jego identyfikator, identyfikator konta właściciela, czy należy do Ciebie, datę utworzenia i pole Website;
    - pierwszy commit w jego historii (identyfikator i datę);
    - liczbę Twoich commitów, daty pierwszego i ostatniego oraz liczbę tygodni z Twoimi commitami;
    - stan ręcznej weryfikacji, gdy jest potrzebna;
    - czy znaleziono plik weryfikacyjny, jeśli używasz go dla repozytorium organizacji.
- *Domain verified:* sprawdzamy rekordy DNS domeny Twojego projektu albo pobieramy jego stronę, aby znaleźć Twój token weryfikacyjny.
- *Steady:* wysyłamy żądanie pod adres Twojego projektu co kilka godzin i zapisujemy, czy odpowiedział i jak szybko. Te sprawdzenia przechowujemy przez **90 dni**.

Wyniki są pokazywane na publicznej stronie Twojego projektu.

**Obserwowania i polubienia.** Zapisujemy, kogo obserwujesz i które projekty lubisz. Inni widzą tylko liczby, nie listy.

**Zgłoszenia i moderacja.**

- Jeśli zgłosisz projekt, profil lub wpis w dzienniku rozwoju, zapisujemy powód i szczegóły, które napiszesz.
- Zgłoszenia widzą moderatorzy (osoby z odznaką moderatora) i zespół. Aby podjąć decyzję, widzą też zgłoszoną treść i historię zgłoszonej osoby w {{ site_name }}: kiedy dołączyła, wcześniejsze sankcje, inne zgłoszenia na jej temat i usunięte projekty. Strony moderacji nie pokazują adresów e-mail.
- Zgłoszona osoba nigdy nie dowiaduje się, kto ją zgłosił.
- Gdy moderatorzy podejmują działanie, zapisujemy decyzję i jej powód. Usunięty projekt zachowuje treść i powód (widzisz go tylko Ty, moderatorzy i zespół). Wyczyszczone pola profilu (zdjęcie i okładka, nagłówek i „O mnie” albo linki) są usuwane. Wyciszenia i blokady zapisujemy z powodem, początkiem i końcem.
- Powód widzisz w powiadomieniu na stronie, które przechowujemy, dopóki nie usuniesz konta. Decyzje dotyczące Ciebie i te powiadomienia są w „Pobierz moje dane”.
- Aby odwołać się od decyzji, napisz na [{{ contact_email }}](mailto:{{ contact_email }}).

**Społeczność.** Gdy piszesz w społeczności, zapisujemy:

- Twoje wątki: dział, tytuł, tekst, daty oraz to, czy wątek był edytowany, przypięty, zamknięty lub usunięty;
- Twoje odpowiedzi: tekst i to, na który wpis odpowiadają;
- dołączone obrazy. Są ponownie kodowane jak zrzuty ekranu: ukryte metadane, takie jak lokalizacja GPS, są usuwane, nazwy plików są losowe, a w naszym magazynie przechowujemy kopię do 1600 px i miniaturę 640 px.

Wpisy, ich obrazy, liczba głosów i Twoja nazwa użytkownika przy nich są **publiczne**. Zapisujemy też Twoje głosy; nikt nie widzi, kto na co głosował, ani na stronie, ani w panelu administracyjnym.

Gdy usuwasz wpis, jego tekst i obrazy są usuwane od razu. Tytuł wątku zostaje, dopóki są pod nim odpowiedzi innych osób, i jest pokazywany jako „[usunięto]”. Gdy wpis usuwają moderatorzy, jego obrazy są usuwane od razu, a tekst zostaje zachowany z powodem i widzisz go tylko Ty, moderatorzy i zespół. Moderatorzy widzą zgłoszone wpisy razem z historią autora, tak jak przy innych zgłoszeniach.

**Powiadomienia o odpowiedziach.** Gdy ktoś odpowie na Twój wątek lub Twoją odpowiedź, zapisujemy dla Ciebie powiadomienie (która odpowiedź, kiedy i kiedy otworzyłeś listę) oraz czas najnowszego nieprzeczytanego, aby menu mogło pokazać znacznik. Widzisz je tylko Ty. Są usuwane po **90 dniach** albo razem z kontem. Nigdy nie wysyłamy ich e-mailem.

**Omijanie blokady.** Gdy konto zostaje zablokowane, zapisujemy jednokierunkowy skrót (z solą) jego identyfikatora GitHub, nigdy sam identyfikator, razem z powodem i datą końca. Pozwala on tylko rozpoznać to samo konto GitHub, jeśli zarejestruje się ponownie w czasie blokady. Skrót jest usuwany, gdy blokada się kończy lub zostaje cofnięta, także jeśli zablokowane konto zostało w międzyczasie usunięte.

**Akceptacja Regulaminu.** Zapisujemy, którą wersję Regulaminu zaakceptowano i kiedy.

**Dziennik audytu.** Prowadzimy wewnętrzny zapis zmian znaków, działań moderacyjnych i usunięć kont, aby decyzje dało się później sprawdzić. Widzi go tylko nasz zespół.

**Dzienniki aplikacji.** Dzienniki naszej aplikacji zawierają metodę żądania, trasę z ukrytymi danymi, status odpowiedzi, rozmiar i czas wykonania oraz oczyszczone komunikaty błędów. Nie zawierają adresów IP, danych przeglądarki, nazw użytkowników, parametrów zapytań ani treści formularzy.

**Dziennik błędów.** Gdy coś się psuje, aplikacja zapisuje krótki wpis w pliku błędów na naszym serwerze. Wpis zawiera:

- czas i losowy numer referencyjny (ten widoczny na stronie błędu);
- metodę żądania i adres strony bez tego, co jest po `?`, z nazwami użytkowników zastąpionymi przez `[user]`;
- status odpowiedzi i część kodu, w której wystąpił błąd;
- techniczny komunikat błędu, z którego usunięto adresy e-mail, adresy IP i wszystko, co wygląda na hasło lub klucz.

Strony, których nie znaleziono, trafiają do osobnego pliku, każdy adres najwyżej raz na minutę. Te pliki nigdy nie zawierają Twojego adresu IP, danych przeglądarki, plików cookie, tego, co wpisano w formularzu, Twojego adresu e-mail ani nazwy użytkownika. Każdy plik jest ograniczony do 5 MB plus 5 starszych kopii; po osiągnięciu limitu najstarsza jest usuwana.

Dzienniki routingu naszego dostawcy hostingu zawierają adresy IP odwiedzających. Dzienniki routingu i dzienniki JSON stdout aplikacji są przechowywane w strumieniu dzienników dostawcy przez okres do około tygodnia. Dostęp do tego strumienia ma tylko właściciel konta hostingowego. Dzienniki aplikacji nie zawierają adresów IP ani danych osobowych. Przy uruchomieniu nie korzystamy z długoterminowego archiwum ani dodatku do dzienników, a dostawca DNS nie pośredniczy w ruchu witryny jako proxy. Przed dodaniem archiwum lub włączeniem proxy ruchu aktualizujemy tę politykę.

**Ochrona przed nadużyciami.** Aby ograniczać nadużycia, liczymy niektóre działania (na przykład polubienia na godzinę) w bazie danych serwisu. Każdy licznik to liczba przypisana do Twojego konta lub projektu, bez adresu IP, obowiązująca najwyżej 24 godziny. Potem nie jest już używany, ale wiersz może zostać w bazie, dopóki nie zostanie wyczyszczony. Jeden wyjątek: gdy szukasz ludzi bez logowania, licznik jest na 10 minut przypisany do solonego, jednokierunkowego skrótu Twojego adresu IP (nigdy do samego adresu). Tego, czego szukasz, nigdy nie zapisujemy.

**Reklamy i śledzenie.** Nie używamy reklam ani skryptów śledzących firm trzecich. Czcionki udostępniamy z własnego serwera.

**Kopie zapasowe.** Codziennie robimy kopię bazy danych i wysłanych obrazów (zrzutów ekranu, zdjęć profilowych i obrazów w tle) i przechowujemy każdą kopię przez 14 dni. Jeśli usuniesz konto, Twoje dane zostają w tych kopiach, dopóki ostatnia, która je zawiera, nie zostanie zastąpiona, czyli do 14 dni.
**Informacje dla osób zatrudniających.** W publicznym profilu możesz podać status zawodowy, specjalizację i adres kontaktowy. Jeśli podasz status lub specjalizację, profil pojawi się w katalogu twórców. Adres kontaktowy jest publiczny tylko wtedy, gdy podasz go samodzielnie. Może to być adres e-mail lub link do strony. Nie pobieramy go z Twojego konta GitHub.

**Historia pieczęci.** Przechowujemy daty pierwszego uzyskania, ostatniego potwierdzenia i ewentualnej utraty pieczęci do czasu usunięcia projektu lub konta. Karta dowodów w publicznym profilu pokazuje daty aktualnych pieczęci opublikowanych projektów. Historia jest dostępna w eksporcie danych.

**Statystyki dla właściciela.** Aby pokazać, jak często oglądany jest Twój profil i projekty, liczymy wyświetlenia profilu, wyświetlenia każdego projektu oraz kliknięcia „Otwórz stronę” i „Kontakt”. Przechowujemy tylko tygodniowe sumy dla profilu lub projektu (np. „34 wyświetlenia profilu w tygodniu 47”), nigdy tego, kto odwiedził: bez adresu IP, danych przeglądarki, cookie ani identyfikatora odwiedzającego. Aby jedna osoba liczyła się raz dziennie, serwis trzyma w pamięci podręcznej do końca dnia solony jednokierunkowy skrót adresu i przeglądarki odwiedzającego (lub id konta po zalogowaniu); sól zmienia się codziennie. Twoje własne wyświetlenia, zespół, wyszukiwarki i inne boty oraz podglądy linków nie są liczone. Swoje liczby widzisz tylko Ty (Ustawienia → Statystyki). Wyświetlenia liczy mały skrypt po pokazaniu strony; bez JavaScriptu liczone są tylko kliknięcia.

**Maile od nas.** Tylko gdy powiadomienia e-mail są w serwisie włączone i tylko tak, jak wybierzesz w Ustawieniach → Powiadomienia: stan projektu (domena przestaje się weryfikować, strona przestaje odpowiadać lub znów odpowiada, Steady zdobyty lub utracony; domyślnie włączone), nowi obserwujący (najwyżej jeden mail dziennie; domyślnie wyłączone), tygodniowe podsumowanie Twoich liczb, serii, znaków i tego, co wysłali obserwowani (domyślnie wyłączone) oraz nowości Shipmark (domyślnie wyłączone). Jeśli podasz inny adres, wyślemy na niego link potwierdzający i użyjemy go dopiero po jego otwarciu. Każdy mail ma link wyłączający jego rodzaj bez logowania. Maile nie zawierają pikseli śledzących ani przekierowujących linków, więc nie wiemy, czy je otwierasz. Zapis każdego maila (rodzaj, adres, stan, czas) i jego treść przechowujemy 90 dni, aby go wysłać i w razie potrzeby ponowić. Jeśli dostawca poczty zgłosi, że adres trwale odrzuca pocztę albo mail oznaczono jako spam, zapisujemy to i przestajemy na niego pisać. Linki do potwierdzenia wygasają po 3 dniach, a linki do rezygnacji po 90 dniach. Wybór zawsze możesz zmienić w ustawieniach.


## Wiadomości do wsparcia {#support}

Gdy piszesz do nas przez [formularz wsparcia](/support/), zapisujemy temat, tytuł, Twoją wiadomość, podany adres e-mail (lub adres konta), konto, z którego pisałeś, numer strony błędu, jeśli z niej przyszedłeś, oraz do 3 załączników. Obrazy są kodowane na nowo jak inne zdjęcia (ukryte metadane, np. lokalizacja GPS, są usuwane); pliki tekstowe są przechowywane jako tekst. Załączniki leżą w prywatnym magazynie, który nie ma publicznego adresu: pobrać je może tylko personel z dostępem do skrzynki wsparcia. Twojego adresu e-mail używamy tylko do odpowiedzi.

Nie zapisujemy adresu IP ani danych przeglądarki razem z wiadomością. Aby ograniczać spam, pamięć podręczna serwera przechowuje liczniki identyfikowane przez solony jednokierunkowy skrót adresu IP, nigdy przez sam adres. W środowisku produkcyjnym ta pamięć podręczna korzysta z bazy danych. Licznik obowiązuje najwyżej przez 24 godziny. Wygasłe wiersze pamięci podręcznej mogą pozostać w bazie do usunięcia podczas codziennej konserwacji. Skrót nie jest zapisywany z wiadomością do pomocy ani w dziennikach aplikacji.

Gdy wiadomość dotrze, nasz serwer wysyła na skrzynkę zespołu krótkie powiadomienie tekstowe z Twoją wiadomością i adresem e-mail, przez naszego dostawcę poczty (zob. „Kto jeszcze otrzymuje dane”). Personel może dodawać notatki wewnętrzne i ustawiać status (nowa, przeczytana, z odpowiedzią, zamknięta). Czytamy każdą wiadomość, ale nie możemy obiecać odpowiedzi na wszystkie. Zamknięte wiadomości są usuwane 12 miesięcy po wysłaniu; pozostałe zostają, dopóki nie zostaną zamknięte. „Pobierz moje dane” zawiera wiadomości wysłane z Twojego konta, a usunięcie konta je kasuje, także te wysłane bez logowania z adresu e-mail Twojego konta.

## Jak długo to przechowujemy {#retention}

- Konto, profil, projekty, obserwowania i polubienia: dopóki ich nie usuniesz albo nie usuniesz konta.
- Wiadomości do wsparcia i załączniki: zamknięte 12 miesięcy po wysłaniu, pozostałe do zamknięcia; razem z kontem.
- Wątki, odpowiedzi i obrazy w społeczności: dopóki ich nie usuniesz albo nie usuniesz konta (co zostaje, opisuje sekcja „Społeczność” powyżej). Głosy: dopóki ich nie cofniesz albo nie usuniesz konta.
- Powiadomienia o odpowiedziach: 90 dni.
- Zdjęcie profilowe i obraz w tle: dopóki ich nie usuniesz lub nie zastąpisz albo nie usuniesz konta.
- Sprawdzenia dostępności: 90 dni.
- Decyzje moderacji dotyczące Ciebie (wyciszenia, blokady, usunięte projekty) i powiadomienia: dopóki istnieje Twoje konto; są usuwane razem z nim. Zgłoszenia dotyczące Ciebie zostają bez powiązania z kontem, tylko z ówczesną nazwą.
- Skrót identyfikatora GitHub zablokowanego konta: tylko do końca lub cofnięcia blokady.
- Sesje logowania: 2 tygodnie lub do wylogowania.
- Zgłoszenia, które wysłano z Twojego konta: zostają po rozpatrzeniu. Jeśli usuniesz konto, zostają bez Twojego imienia.
- Dziennik audytu: jest zachowywany. Wpisy o usuniętym koncie nie zawierają nazwy użytkownika ani adresu e-mail.
- Liczniki ochrony przed nadużyciami: najwyżej 24 godziny.
- Kopie zapasowe: 14 dni. Usunięte konto znika z nich w ciągu 14 dni.
- Pliki dziennika błędów: do zapełnienia (5 MB plus 5 starszych kopii po 5 MB), potem najstarsze wpisy są usuwane.
- Dzienniki routingu hostingu i stdout aplikacji: do około tygodnia w strumieniu dzienników hostingu; bez długoterminowego archiwum przy uruchomieniu.
- Statystyki dla właściciela: tygodniowe sumy przez 104 tygodnie; skrót liczący jedną wizytę dziennie tylko do końca tego dnia.
- Maile wysłane do Ciebie (rodzaj, adres, stan, treść): 90 dni. Zapis, które tygodniowe podsumowania wysłano: 1 rok.

{{ billing_privacy }}

## Kto jeszcze otrzymuje dane {#recipients}

- **Dostawcy hostingu i zarządzanej bazy danych** obsługują aplikację i przechowują jej rekordy w naszym imieniu.
- **Magazyn obiektowy zgodny z S3** przechowuje przesłane obrazy i prywatne załączniki pomocy w naszym imieniu.
- **GitHub** zapewnia logowanie oraz dane profilu i publicznych repozytoriów do naszych kontroli. Korzystanie z GitHuba podlega jego własnej polityce prywatności.
- **Dostawca usługi e-mail** dostarcza nasze maile: powiadomienia o wiadomościach do wsparcia dla zespołu (z treścią i adresem nadawcy) oraz, gdy powiadomienia są włączone, maile do Ciebie (Twój adres i treść maila). Informuje nas też, gdy adres odrzuca pocztę lub zgłasza spam.
- **Serwery DNS i WWW Twojego projektu** otrzymują nasze żądania weryfikacyjne. Widzą adres naszego serwera, a nie odwiedzającego.

Nie sprzedajemy Twoich danych ani nie udostępniamy ich do celów reklamowych.

## Twoje prawa {#rights}

- **Zobacz i pobierz swoje dane:** Ustawienia → „Pobierz moje dane” daje plik JSON z Twoim profilem (z linkami, umiejętnościami, przypiętymi projektami i adresami zdjęcia i obrazu w tle), danymi z GitHuba, projektami, dziennikiem rozwoju, polubieniami, obserwowanymi, wysłanymi zgłoszeniami oraz decyzjami moderacji i powiadomieniami dotyczącymi Ciebie. Zawiera też Twoje statystyki dla właściciela i ustawienia e-mail z listą wysłanych do Ciebie maili.
- **Popraw je:** edytuj profil w Ustawieniach, a projekty na ich stronach.
- **Usuń je:** Ustawienia → „Usuń konto”. To od razu usuwa Twój profil, zdjęcie i obraz w tle oraz wszystkie projekty, polubienia i obserwowania i nie można tego cofnąć. Twoja nazwa użytkownika staje się wolna.
- **Społeczność:** „Pobierz moje dane” zawiera też Twoje wątki, odpowiedzi, adresy Twoich obrazów, głosy i powiadomienia o odpowiedziach. Usunięcie konta kasuje Twoje obrazy w społeczności, głosy, powiadomienia oraz wątki bez odpowiedzi innych osób; pozostałe posty zostają bez Twojej nazwy, zdjęcia i linku. Obrazy ze społeczności trafiają do codziennych kopii zapasowych, jak inne przesłane pliki (14 dni).
- **Sprzeciw lub skarga:** napisz na [{{ legal_contact_email }}](mailto:{{ legal_contact_email }}). Jeśli mieszkasz w UE, Wielkiej Brytanii lub na Ukrainie, możesz też złożyć skargę do organu ochrony danych.

## Pliki cookie {#cookies}

Używamy tylko plików cookie potrzebnych do działania serwisu. Zobacz [politykę plików cookie](/legal/cookies/).

## Zmiany {#changes}

Jeśli ta polityka się zmieni, zaktualizujemy datę na górze. Jeśli zmiana będzie ważna, poprosimy Cię o zaakceptowanie zaktualizowanego Regulaminu przy następnej wizycie.
