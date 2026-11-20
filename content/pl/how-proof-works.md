# Jak działa dowód

Projekt może zdobyć trzy znaki. Każdy z nich to fakt, który sprawdzamy sami i sprawdzamy ponownie, a nie coś, co wpisuje autor.

Znaki są wyliczane z najnowszych sprawdzeń przy każdym wyświetleniu strony, więc znak, który przestał być prawdziwy, po prostu znika. Żaden z nich nie mówi, kto napisał kod.

## Repo owner {#authored}

**Co oznacza:** publiczne repozytorium GitHub powiązane z projektem należy do osobistego konta GitHub osoby, która je opublikowała, albo zawiera plik weryfikacyjny tego projektu, który może dodać tylko ktoś z prawem zapisu. Znak dotyczy repozytorium, a nie tego, kto napisał kod.

**Jak go zdobyć:**

1. Na stronie edycji projektu wpisz repozytorium w postaci `owner/name` i zapisz.
2. Naciśnij „Sprawdź repozytorium”. Pytamy publiczne API GitHuba.
3. Jeśli repozytorium należy do Twojego osobistego konta GitHub i nie jest forkiem, znak się pojawi.
4. Repozytorium organizacji lub zespołu: skopiuj token projektu z sekcji „Repozytorium organizacji lub zespołu?”, dodaj w katalogu głównym domyślnej gałęzi plik `.shipmark-verify` zawierający tylko ten token, a potem znów naciśnij „Sprawdź repozytorium”.

Konta i repozytoria porównujemy po numerycznych identyfikatorach GitHuba, a nie po nazwach: zmiana nazwy niczego nie zmienia, a usunięte repozytorium utworzone ponownie pod tą samą nazwą to inne repozytorium. Czytamy tylko dane publiczne.

**Co jeszcze zapisujemy:** kiedy utworzono repozytorium, jego pierwszy commit, ile commitów pochodzi z Twojego konta i kiedy powstał pierwszy i ostatni, oraz w ilu tygodniach Twoje commity zmieniały kod (boty się nie liczą). Strona projektu pokazuje te fakty w sekcji „Co sprawdzono”. Daty commitów wpisuje ten, kto robi commit, więc opisują historię, ale jej nie dowodzą.

**Jak jest sprawdzany ponownie:** co tydzień znów odnajdujemy repozytorium po jego identyfikatorze.

## Domain verified {#live}

**Co oznacza:** autor kontroluje domenę, na której działa projekt.

**Jak go zdobyć:**

1. Dodaj adres strony na stronie edycji projektu i zapisz. Pojawi się token utworzony dla tego projektu i tej domeny.
2. Pokaż token na jeden z dwóch sposobów:
   - rekord TXT w DNS domeny (działa dla każdej strony) albo
   - tag meta w `<head>` strony głównej, która musi otwierać się publicznie (bez logowania), odpowiadać 200 OK w ciągu 5 sekund i mieć mniej niż 512 KB.
3. Naciśnij „Zweryfikuj teraz”. Zmiany w DNS mogą pojawić się po kilku minutach, czasem po godzinie.
4. Nie usuwaj potem rekordu ani tagu: są sprawdzane ponownie.

`www.example.com` i `example.com` liczą się jako ta sama domena. Głównego adresu hostingu wspólnego dla wielu stron (np. `github.io` czy `vercel.app`) nie da się zweryfikować; Twój własny adres w nim (`yourname.github.io`) tak.

**Jak jest sprawdzany ponownie:** raz dziennie sprawdzamy każdą domenę, która nie była potwierdzona w ciągu ostatnich 30 dni. Znak obowiązuje tylko wtedy, gdy domenę potwierdzono w ciągu ostatnich 35 dni.

## Steady {#steady}

**Co oznacza:** projekt działa, i to nie tylko w dniu premiery.

**Jak go zdobyć:** nic nie trzeba robić. Dopóki projekt ma Domain verified, mniej więcej co 3 godziny wysyłamy zapytanie na jego adres. Sprawdzenie jest udane, gdy strona odpowie statusem HTTP poniżej 400 w ciągu 5 sekund i to z zweryfikowanej domeny (odpowiedź dopiero po przekierowaniu na inną domenę się nie liczy). Znak jest przyznany, gdy w ciągu ostatnich 30 dni:

- było co najmniej 40 sprawdzeń oraz
- co najmniej 95% z nich się udało.

Strona projektu pokazuje procent dostępności i pasek z 30 dni. Wyniki przechowujemy 90 dni.

## Gdy sprawdzenie się nie uda {#when-checks-fail}

Znak znika, gdy tylko jego fakt przestaje być prawdziwy, i wraca, gdy sprawdzenie znów przechodzi. Każde przyznanie i odebranie znaków Repo owner i Domain verified zapisujemy w wewnętrznym dzienniku.

- **Repo owner** znika, gdy repozytorium zostanie usunięte, ustawione jako prywatne lub przeniesione na inne konto, stanie się forkiem, zniknie plik weryfikacyjny albo autor powiąże inne repozytorium. Gdy GitHub nie odpowiada, nic się nie zmienia, a następne uruchomienie próbuje ponownie.
- **Domain verified** znika od razu, gdy tokenu nie ma już w DNS ani na stronie głównej. Gdy strona lub jej DNS nie odpowiada, próbujemy przy następnym uruchomieniu; po 35 dniach bez potwierdzenia znaku już nie ma. Zmiana adresu projektu na inną domenę zaczyna wszystko od nowa.
- **Steady** znika, gdy dostępność z ostatnich 30 dni spadnie poniżej 95% albo projekt straci Domain verified. Krótka awaria go nie odbiera.

Nieudane ręczne „Zweryfikuj teraz” nigdy nie odbiera znaku: możesz po prostu próbować drugiego sposobu.

## Jak zapobiegamy oszustwom {#anti-gaming}

- Domenę można zweryfikować tylko dla jednego projektu naraz, a repozytorium powiązać tylko z jednym projektem.
- Tokeny są losowe, tworzone dla jednego projektu i jednej domeny i nigdy nie są używane ponownie.
- Forki nigdy się nie liczą, na żadnej drodze do Repo owner.
- Repo owner czeka na krótki ręczny przegląd w trzech przypadkach: pierwszy commit jest dużo starszy niż repozytorium, ten sam pierwszy commit ma repozytorium powiązane z innym projektem tutaj albo GitHub nie pokazuje żadnego commitu z Twojego konta.
- Liczba sprawdzeń jest ograniczona: do 5 sprawdzeń domeny na 10 minut, a to samo repozytorium raz na 10 minut.
- Każdy może zgłosić projekt, który uważa za skopiowany lub wprowadzający w błąd. Moderatorzy rozpatrują zgłoszenia i mogą ukryć projekt.

## Co jest deklaracją autora {#self-declared}

Te elementy projektu pisze autor, a my ich **nie** sprawdzamy. Strona oznacza je jako „deklaracja autora”:

- „Zbudowano z”: narzędzia AI, których według autora użyto;
- czas budowy i historia tego, jak powstał projekt;
- nazwa, opis, długi opis, zrzuty ekranu, tagi i data premiery.

## Czego nie możemy sprawdzić {#limits}

{{ site_name }} sprawdza fakty, które da się udowodnić: do kogo należy powiązane repozytorium GitHub, kto kontroluje domenę i czy strona odpowiada. Nie sprawdzamy i nie możemy sprawdzić, kto napisał kod, ile użyto AI ani jakości czy bezpieczeństwa produktu. Historię i daty commitów właściciel repozytorium może zmienić. Jeśli uważasz, że projekt jest skopiowany, zgłoś go.

## Plakietki przy nazwie {#badges}

Plakietki opisują rolę osoby w {{ site_name }}, a nie jej projekty. Przyznają je administratorzy serwisu i widać na nich, kiedy zostały przyznane.

- **Konto oficjalne:** prowadzone przez zespół {{ site_name }}, na przykład konto publikujące aktualności. Nie ma specjalnych uprawnień w serwisie.
- **Moderator:** osoba, która pomaga moderować {{ site_name }}. Moderatorzy rozpatrują zgłoszenia i mogą usuwać treści lub ograniczać konta w ustalonych granicach, zawsze z powodem widocznym dla danej osoby.

Dotknij lub kliknij plakietkę, aby zobaczyć, co oznacza i od kiedy dana osoba ją ma. Plakietek nie można kupić ani o nie poprosić.
