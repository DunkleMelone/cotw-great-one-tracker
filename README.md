# 👑 Great One Tracker – theHunter: Call of the Wild

Kill-Tracker für Great-One-Grinds. Er liest den Spielstand mit und zählt jeden **aufgebrochenen** Abschuss automatisch, mit Punkten, Medaille und Diamant/Great-One-Erkennung.

## Start

1. [Python 3](https://www.python.org/downloads/) installieren. Zusatzpakete braucht es nicht.
2. `Tracker starten.bat` doppelklicken.
3. Die App öffnet sich als eigenes Fenster (Edge, Chrome oder Brave im App-Modus) unter `http://127.0.0.1:8765`.

Das Konsolenfenster muss offen bleiben, solange getrackt wird.

## Funktionen

- **Automatische Erkennung:** Das Spiel schreibt aufgebrochene Abschüsse in `hunting_log_adf` (Ordner `Dokumente\Avalanche Studios\COTW\Saves\<SteamID>`). Der Tracker liest die Datei alle 2 Sekunden. Er verändert nichts am Spielstand.
- **Diamant und Great One:** Erkennung über die Punktzahl (Diamant-Grenzen pro Art). Ein Great One startet den Zähler neu.
- **Manuelle Buttons und Tasten** für Kills, die nicht aufgebrochen werden: `M`/`1` Bulle, `F`/`2` Weibchen, `D`/`3` Diamant, `R`/`4` Rare, `G` Great One, `Z` Rückgängig.
- **Grinds** pro Art und Reservat, mehrere gleichzeitig. Dazu Statistik (Ø Kills pro Great One, bester Grind), Verlauf und JSON-Backup.
- **Unbekannte Arten** (z. B. aus neuen DLCs) und **Felle** kann man einmal benennen. Felle lassen sich als „Rare“ markieren und werden danach automatisch erkannt.

## Grenzen

- Nicht aufgebrochene Kills stehen nicht im Spielstand und müssen per Button gezählt werden.
- Das Geschlecht wird im Jagdlog nicht gespeichert.
- Felle speichert das Spiel nur als Hash-Code.

## Technik

- `app/tracker.py`: lokaler HTTP-Server (nur `127.0.0.1`) und Spielstand-Watcher. Enthält einen Parser für das Avalanche-Data-Format (ADF, zlib-komprimiert) und Jenkins-lookup3-Hashing für Art-Namen (`animal_<art>_name`).
- `app/ui.html`: Oberfläche.
- `app/species.json`: Arten mit Diamant-Punktgrenzen. Die Werte stammen aus dem Community-Tool [apc](https://github.com/cpypasta/apc).
- `index.html`: ältere, rein manuelle Browser-Version ohne Python.

Die Daten liegen lokal in `daten/tracker_data.json`. Der Ordner wird nicht ins Repository übernommen.

Fan-Projekt, nicht mit Expansive Worlds oder Avalanche Studios verbunden.
