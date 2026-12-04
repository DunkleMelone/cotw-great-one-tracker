# 👑 Great One Tracker – theHunter: Call of the Wild

Kill-Tracker für Great-One-Grinds. Er liest den Spielstand mit und zählt jeden **aufgebrochenen** Abschuss automatisch, mit Punkten, Medaille und Diamant/Great-One-Erkennung.

## Start

**Als exe (empfohlen):** `Great One Tracker.exe` doppelklicken. Die App öffnet sich als eigenes Fenster (Edge, Chrome oder Brave im App-Modus). Es gibt kein Konsolenfenster. Wird das Tracker-Fenster geschlossen, beendet sich der Tracker nach ein paar Minuten von selbst. Ein zweiter Doppelklick, während er noch läuft, öffnet nur das Fenster wieder. Die Daten liegen im Ordner `daten` neben der exe, das Log in `daten/tracker.log`.

Die exe selbst bauen (Python 3 nötig, PyInstaller wird automatisch in `.build-venv` installiert):

    python tools/build_exe.py

**Mit Python:** `Tracker starten.bat` doppelklicken. Das Konsolenfenster muss dann offen bleiben, solange getrackt wird.

## Funktionen

- **Automatische Erkennung:** Das Spiel schreibt aufgebrochene Abschüsse in `hunting_log_adf` (Ordner `Dokumente\Avalanche Studios\COTW\Saves\<SteamID>`). Der Tracker liest die Datei alle 2 Sekunden. Er verändert nichts am Spielstand.
- **Diamant und Great One:** Erkennung über die Punktzahl (Diamant-Grenzen pro Art). Ein Great One startet den Zähler neu.
- **Manuelle Buttons und Tasten** für Kills, die nicht aufgebrochen werden: `M`/`1` Bulle, `F`/`2` Weibchen, `D`/`3` Diamant, `R`/`4` Rare, `G` Great One, `Z` Rückgängig.
- **Grinds** pro Art und Reservat, mehrere gleichzeitig. Dazu Statistik (Ø Kills pro Great One, bester Grind), Verlauf und JSON-Backup.
- **Fellerkennung:** 214 Fellvarianten aus den Spieldaten, darunter 75 Great-One-Fabelfelle. Ein Great One wird auch am Fabelfell erkannt. Rare-Felle werden automatisch markiert.
- **Great-One-Spawn-Benachrichtigung:** Der Tracker liest die Tierpopulationen (`animal_population_N`). Taucht dort ein Great One auf, gibt es eine Windows-Benachrichtigung mit Ton.
- **Karte & Reservate:** Übersicht der Great-One-Arten pro Reservat (Anzahl, lebende Diamanten, Top-Punkte, Great Ones). Dazu die echte Reservatskarte mit:
  - **Lebensraum pro Art** und den Bereichen zum Fressen, Trinken und Ruhen (aus den Spawn-Maps des Spiels, für alle 19 Reservate),
  - deinen **entdeckten Bedürfniszonen** mit Uhrzeiten und Uhrzeit-Filter,
  - Hervorhebung der Zonen einer Great-One-Herde,
  - **Trinkzeiten** (dazu Fress- und Ruhezeiten) aller Arten des Reservats. Die Zeiten sind pro Art im ganzen Spiel gleich, deshalb übernimmt der Tracker sie aus den entdeckten Zonen aller Reservate. Die Trinkzeit steht auch im Grind und in der Kompaktansicht.
  Kartenbild und Lebensräume liest der Tracker beim ersten Aufruf aus der lokalen Spielinstallation (`archives_win64`) und speichert sie unter `daten/maps`. Spieldateien werden nicht verändert und nicht ins Repository übernommen.
- **Unbekannte Arten** (z. B. aus neuen DLCs) kann man einmal benennen.

## Grenzen

- Nicht aufgebrochene Kills stehen nicht im Spielstand und müssen per Button gezählt werden.
- Das Geschlecht wird im Jagdlog nicht gespeichert.
- Die Population schreibt das Spiel nicht live, sondern z. B. beim Verlassen des Reservats, beim Schnellreisen oder beim Beenden. Ein Spawn wird erst dann gemeldet.
- Genaue Zonen mit Uhrzeiten gibt es nur für Zonen, die du im Spiel schon entdeckt hast. Für den Rest zeigt die Karte die Bereiche, in denen Zonen möglich sind.

## Technik

- `app/tracker.py`: lokaler HTTP-Server (nur `127.0.0.1`) und Spielstand-Watcher. Enthält einen Parser für das Avalanche-Data-Format (ADF, zlib-komprimiert) und Jenkins-lookup3-Hashing für Art-Namen (`animal_<art>_name`).
- `app/ui.html`: Oberfläche.
- `app/species.json`: Arten mit Diamant-Punktgrenzen. Die Werte stammen aus dem Community-Tool [apc](https://github.com/cpypasta/apc).
- `index.html`: ältere, rein manuelle Browser-Version ohne Python.

Die Daten liegen lokal in `daten/tracker_data.json`. Der Ordner wird nicht ins Repository übernommen.

Fan-Projekt, nicht mit Expansive Worlds oder Avalanche Studios verbunden.
