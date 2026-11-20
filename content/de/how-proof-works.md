# So funktioniert der Nachweis

Ein Projekt kann drei Prüfzeichen verdienen. Jedes ist eine Tatsache, die wir selbst prüfen und erneut prüfen, nie etwas, das der Autor einträgt.

Prüfzeichen werden bei jedem Seitenaufruf aus den neuesten Prüfungen berechnet. Ein Zeichen, das nicht mehr zutrifft, verschwindet also einfach. Keines sagt aus, wer den Code geschrieben hat.

## Repo owner {#authored}

**Was es bedeutet:** Das mit dem Projekt verknüpfte öffentliche GitHub-Repository gehört dem persönlichen GitHub-Konto der Person, die es veröffentlicht hat, oder enthält die Prüfdatei dieses Projekts, die nur jemand mit Schreibzugriff hinzufügen kann. Es geht um das Repository, nicht darum, wer den Code geschrieben hat.

**So erhältst du es:**

1. Gib auf der Bearbeitungsseite des Projekts das Repository als `owner/name` ein und speichere.
2. Klicke auf „Repository prüfen“. Wir fragen die öffentliche GitHub-API.
3. Gehört das Repository deinem persönlichen GitHub-Konto und ist kein Fork, erscheint das Zeichen.
4. Repository einer Organisation oder eines Teams: Kopiere das Token des Projekts aus „Repository einer Organisation oder eines Teams?“, lege im Stammverzeichnis des Standard-Branches eine Datei `.shipmark-verify` an, die nur dieses Token enthält, und klicke erneut auf „Repository prüfen“.

Konten und Repositories vergleichen wir über die numerischen IDs von GitHub, nicht über Namen: Umbenennen ändert nichts, und ein gelöschtes Repository, das unter demselben Namen neu angelegt wird, ist ein anderes Repository. Wir lesen nur öffentliche Daten.

**Was wir außerdem festhalten:** wann das Repository angelegt wurde, seinen ersten Commit, wie viele Commits von deinem Konto stammen und wann der erste und der letzte entstanden, und in wie vielen Wochen deine Commits Code geändert haben (Bots zählen nicht). Die Projektseite zeigt diese Fakten unter „Was geprüft wurde“. Commit-Daten schreibt, wer den Commit erstellt; sie beschreiben die Geschichte, beweisen sie aber nicht.

**Wie es erneut geprüft wird:** Jede Woche suchen wir das Repository erneut über seine ID.

## Domain verified {#live}

**Was es bedeutet:** Der Autor kontrolliert die Domain, auf der das Projekt läuft.

**So erhältst du es:**

1. Trage auf der Bearbeitungsseite des Projekts die Live-Adresse ein und speichere. Die Seite zeigt dann ein Token, das für dieses Projekt und diese Domain erstellt wurde.
2. Zeige das Token auf eine von zwei Arten:
   - als DNS-TXT-Eintrag der Domain (funktioniert für jede Website) oder
   - als Meta-Tag im `<head>` der Startseite. Sie muss öffentlich erreichbar sein (ohne Anmeldung), innerhalb von 5 Sekunden mit 200 OK antworten und kleiner als 512 KB sein.
3. Klicke auf „Jetzt verifizieren“. DNS-Änderungen können nach wenigen Minuten, manchmal erst nach einer Stunde sichtbar sein.
4. Lass den Eintrag oder das Tag danach stehen: Sie werden erneut geprüft.

`www.example.com` und `example.com` gelten als dieselbe Domain. Die Grundadresse eines Hosting-Dienstes, den viele Websites teilen (etwa `github.io` oder `vercel.app`), kann nicht verifiziert werden; deine eigene Adresse dort (`yourname.github.io`) schon.

**Wie es erneut geprüft wird:** Einmal am Tag prüfen wir jede Domain, die in den letzten 30 Tagen nicht bestätigt wurde. Das Zeichen gilt nur, solange die Domain in den letzten 35 Tagen bestätigt wurde.

## Steady {#steady}

**Was es bedeutet:** Das Projekt bleibt erreichbar, nicht nur am Starttag.

**So erhältst du es:** Du musst nichts tun. Solange ein Projekt Domain verified hat, rufen wir etwa alle 3 Stunden seine Live-Adresse auf. Eine Prüfung gelingt, wenn die Website innerhalb von 5 Sekunden mit einem HTTP-Status unter 400 antwortet, und zwar von der verifizierten Domain (eine Antwort erst nach einer Weiterleitung auf eine andere Domain zählt nicht). Das Zeichen gibt es, wenn in den letzten 30 Tagen:

- mindestens 40 Prüfungen stattfanden und
- mindestens 95 % davon gelungen sind.

Die Projektseite zeigt den Verfügbarkeitswert und einen 30-Tage-Streifen. Ergebnisse speichern wir 90 Tage.

## Wenn eine Prüfung scheitert {#when-checks-fail}

Ein Zeichen verschwindet, sobald seine Tatsache nicht mehr stimmt, und kommt zurück, wenn die Prüfung wieder besteht. Jedes Erhalten und Entfernen von Repo owner und Domain verified halten wir in unserem internen Protokoll fest.

- **Repo owner** wird entfernt, wenn das Repository gelöscht, auf privat gestellt oder an ein anderes Konto übertragen wird, zum Fork wird, die Prüfdatei fehlt oder der Autor ein anderes Repository verknüpft. Antwortet GitHub nicht, ändert sich nichts, und der nächste Lauf versucht es erneut.
- **Domain verified** wird sofort entfernt, wenn das Token aus dem DNS oder von der Startseite verschwunden ist. Antworten die Website oder ihr DNS nicht, versuchen wir es beim nächsten Lauf erneut; nach 35 Tagen ohne Bestätigung ist das Zeichen weg. Wechselt die Live-Adresse auf eine andere Domain, beginnt alles von vorn.
- **Steady** wird entfernt, wenn die Verfügbarkeit der letzten 30 Tage unter 95 % fällt oder das Projekt Domain verified verliert. Ein kurzer Ausfall nimmt es nicht weg.

Ein gescheitertes manuelles „Jetzt verifizieren“ entfernt nie ein Zeichen: Vielleicht probierst du nur die andere Methode aus.

## Wie wir Missbrauch verhindern {#anti-gaming}

- Eine Domain kann nur für ein Projekt gleichzeitig verifiziert und ein Repository nur mit einem Projekt verknüpft werden.
- Tokens sind zufällig, für ein Projekt und eine Domain erstellt und werden nie wiederverwendet.
- Forks zählen nie, auf keinem Weg zu Repo owner.
- Repo owner wartet in drei Fällen auf eine kurze manuelle Prüfung: Der erste Commit ist viel älter als das Repository, derselbe erste Commit gehört zu einem Repository, das hier mit einem anderen Projekt verknüpft ist, oder GitHub zeigt keine Commits von deinem Konto.
- Prüfungen sind begrenzt: bis zu 5 Domain-Prüfungen pro 10 Minuten, dasselbe Repository einmal alle 10 Minuten.
- Jede Person kann ein Projekt melden, das sie für kopiert oder irreführend hält. Moderatoren prüfen Meldungen und können Projekte ausblenden.

## Was selbst angegeben ist {#self-declared}

Diese Teile eines Projekts schreibt der Autor, und wir prüfen sie **nicht**. Die Seite kennzeichnet sie als „selbst angegeben“:

- „Gebaut mit“: die KI-Werkzeuge, die der Autor nach eigener Aussage verwendet hat;
- die Entwicklungszeit und die Geschichte, wie das Projekt entstand;
- Name, Slogan, Beschreibung, Screenshots, Tags und das Startdatum.

## Was wir nicht prüfen können {#limits}

{{ site_name }} prüft Tatsachen, die sich belegen lassen: wem das verknüpfte GitHub-Repository gehört, wer die Domain kontrolliert und ob die Website antwortet. Wer den Code geschrieben hat, wie viel KI verwendet wurde oder wie gut und sicher ein Produkt ist, prüfen wir nicht und können es nicht prüfen. Commit-Verlauf und -Daten kann der Eigentümer des Repositorys ändern. Wenn du glaubst, dass ein Projekt kopiert ist, melde es.

## Badges neben einem Namen {#badges}

Badges beschreiben die Rolle einer Person auf {{ site_name }}, nicht ihre Projekte. Sie werden von den Administratoren der Website vergeben und zeigen, wann sie vergeben wurden.

- **Offizielles Konto:** wird vom {{ site_name }}-Team betrieben, zum Beispiel das Konto, das Neuigkeiten veröffentlicht. Es hat keine besonderen Rechte auf der Website.
- **Moderator:** eine Person, die bei der Moderation von {{ site_name }} hilft. Moderatoren prüfen Meldungen und können Inhalte entfernen oder Konten in festen Grenzen einschränken, immer mit einem Grund, den die betroffene Person sieht.

Tippe oder klicke auf ein Badge, um zu sehen, was es bedeutet und seit wann die Person es hat. Badges können weder gekauft noch beantragt werden.
