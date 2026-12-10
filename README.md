# 👑 Great One Tracker – theHunter: Call of the Wild

Kill-Tracker für Great-One-Grinds. Er liest den Spielstand mit und zählt jeden **aufgebrochenen** Abschuss automatisch, mit Punkten, Medaille, Fell sowie Diamant- und Great-One-Erkennung.

## Start

`Great One Tracker.exe` doppelklicken. Die App öffnet sich in einem eigenen Fenster, ohne Browser und ohne Konsolenfenster. Sie nutzt dafür WebView2, das in Windows 10 und 11 enthalten ist. Größe und Position des Fensters merkt sie sich.

- Ein zweiter Doppelklick, während der Tracker läuft, holt das offene Fenster nach vorne.
- Fenster schließen beendet den Tracker komplett, auch das Overlay. Minimieren ist in Ordnung.
- Daten liegen im Ordner `daten` neben der exe, das Log in `daten/tracker.log`.

**Updates:** Der Tracker prüft beim Start und alle 6 Stunden, ob es auf GitHub ein neues Release gibt. Wenn ja, erscheint oben der Button **⬆ Update**. Ein Klick zeigt die Neuerungen. „Jetzt aktualisieren“ lädt die neue exe, prüft ihre Prüfsumme, tauscht sie aus und startet den Tracker neu. Die Daten bleiben erhalten. In den Einstellungen unter „Updates“ steht die installierte Version, dort kann man auch von Hand prüfen.

**Ohne exe:** Mit Python 3 geht auch `python app/tracker.py`. Für das eigene Fenster braucht es `pip install pywebview`. Ohne das Paket öffnet sich die Oberfläche im Browser (`--browser` erzwingt das).

**exe selbst bauen:** `python tools/build_exe.py`. Das Skript installiert PyInstaller und pywebview in eine eigene Umgebung (`.build-venv`) und legt die exe in den Projektordner.

## Funktionen

### Grinds und Kills
- **Automatische Erkennung:** Das Spiel schreibt aufgebrochene Abschüsse in `hunting_log_adf` (`Dokumente\Avalanche Studios\COTW\Saves\<SteamID>`). Der Tracker liest die Datei alle 2 Sekunden und verändert nichts am Spielstand.
- **Diamant und Great One:** Die Erkennung läuft über die Punktzahl (Diamant-Grenzen pro Art, in den Einstellungen anpassbar) und über das Fell. Ein Great One startet den Zähler neu.
- **Fellerkennung:** 214 Fellvarianten aus den Spieldaten, darunter 75 Great-One-Fabelfelle. Rare-Felle werden automatisch markiert.
- **Manuelle Buttons und Tasten** für Kills, die nicht aufgebrochen werden:

  | Taste | Kill |
  |---|---|
  | `M`/`1` | Bulle |
  | `F`/`2` | Weibchen |
  | `D`/`3` | Diamant |
  | `R`/`4` | Rare |
  | `G` | Great One |
  | `Z` | Rückgängig |
- **Grinds pro Art und Reservat:** Mehrere Grinds können gleichzeitig laufen. Beim Anlegen stehen alle Reservate zur Auswahl, in denen die Art vorkommt. Reservate, in denen du laut Spielstand schon warst, stehen oben unter „Schon gespielt“, die übrigen darunter unter „Weitere“. Beim Beenden gibt es eine Zusammenfassung, beendete Grinds lassen sich wieder aufnehmen.
- **Hintergrundzählung (Einstellung):** Der Tracker zählt alle Kills mit, auch ohne laufenden Grind, für jede Art und jedes Reservat. Ein neuer Grind übernimmt die Kills seiner Art aus seinem Reservat. Läuft schon ein Grind derselben Art in einem anderen Reservat, landen Kills von hier im Hintergrund und nicht in diesem Grind.
- **Statistik, Verlauf und JSON-Backup:** Der Import nimmt auch Backups der früheren Browser-Version an.
- **Unbekannte Arten** (z. B. aus neuen DLCs) kann man einmal benennen.
- **Neue Reservate und DLCs:** Lebensraum-Karten neuer Reservate sucht der Tracker beim Start selbst in den Spieldateien. Unterstützt ist auch **Goodnight Ranch (Texas)** mit dem Great One **Säbelantilope** und den neuen Arten Davidshirsch und Ankole-Watussi.

### Anzeige
- **Kill-Zähler in der Kopfleiste:** Die Leiste bleibt beim Scrollen sichtbar.
- **Kompaktansicht für den zweiten Monitor:** Sie erscheint automatisch, wenn das Fenster schmaler als 620 px ist. Sie zeigt einen großen Zähler, die Kill-Buttons, den letzten Kill und die Trinkzeit.
- **Overlay im Spiel:** ein kleines Fenster über dem Spiel.
  - **Inhalt:** 🎯 Kills gesamt, ⏱️ Kills dieser Session (seit dem Start des Trackers), 💎 Diamanten und ✨ Rares des ausgewählten Grinds, jeweils als Symbol neben der Zahl. Darunter stehen die Kills seit dem letzten Great One und die Dauer der Session.
  - **Einstellungen:** Position (8 Bildschirmpositionen), Größe, Deckkraft und Randabstand.
  - **Bedienung:** Mausklicks gehen hindurch. Auf Wunsch erscheint es nur, wenn das Spiel im Vordergrund ist.
  - **Wichtig:** Im Spiel muss der Anzeigemodus *Randloses Fenster* eingestellt sein. Über exklusivem Vollbild kann Windows kein Fenster anzeigen.

### Karte und Benachrichtigungen
- **Benachrichtigung bei Great-One-Spawn:** Der Tracker liest die Tierpopulationen (`animal_population_N`). Taucht dort ein Great One auf, gibt es eine Windows-Benachrichtigung mit Ton.
- **Karte & Reservate:** Die Ansicht beginnt mit einer Übersicht der Great-One-Arten pro Reservat (Anzahl, lebende Diamanten, Top-Punkte, Great Ones). Darunter liegt die echte Reservatskarte mit:
  - **Lebensraum pro Art** und den Bereichen zum Fressen, Trinken und Ruhen (aus den Spawn-Maps des Spiels, für alle 19 Reservate),
  - deinen **entdeckten Bedürfniszonen** mit Uhrzeiten und Uhrzeit-Filter,
  - Hervorhebung der Zonen einer Great-One-Herde,
  - eigenen Farben und eigener Deckkraft.
- **Button „Karte & Zonen“:** Er öffnet die Karte direkt mit Reservat und Art des Grinds.
- **Trinkzeiten:** Die Zeiten zum Trinken, Fressen und Ruhen gelten pro Art im ganzen Spiel. Der Tracker übernimmt sie aus den entdeckten Zonen aller Reservate. Sie stehen im Grind, in der Kompaktansicht und auf der Karte.

Kartenbild und Lebensräume liest der Tracker beim ersten Aufruf aus der lokalen Spielinstallation (`archives_win64`) und speichert sie unter `daten/maps`. Spieldateien werden nicht verändert und nicht ins Repository übernommen.

## Grenzen

- Nicht aufgebrochene Kills stehen nicht im Spielstand und müssen per Button gezählt werden.
- Das Geschlecht wird im Jagdlog nicht gespeichert.
- Die Population schreibt das Spiel nicht live, sondern z. B. beim Verlassen des Reservats, beim Schnellreisen oder beim Beenden. Ein Spawn wird erst dann gemeldet.
- Genaue Zonen mit Uhrzeiten gibt es nur für Zonen, die du im Spiel schon entdeckt hast. Für den Rest zeigt die Karte die Bereiche, in denen Zonen möglich sind. Trinkzeiten einer Art sind bekannt, sobald irgendwo eine Trinkzone dieser Art entdeckt wurde.
- Goodnight Ranch (Texas): Diamant-Grenzen und Bedarfszeiten der drei neuen Arten stammen von der Community-Seite [gotemgood.com](https://gotemgood.com/glossary/reserves/goodnight-ranch) und sind im Spiel noch nicht geprüft. Die internen Namen der neuen Arten sind geschätzt. Erkennt der Tracker eine dieser Arten nicht, erscheint sie als unbekannte Art und lässt sich einmal zuordnen.
- Für einige neuere Great-One-Arten (z. B. Taruca, Tahr, Säbelantilope) ist das Diamant-Maximum unbekannt. Ihre Great Ones werden am Fabelfell erkannt. Das Maximum lässt sich in den Einstellungen eintragen.

## Aufbau

| Datei | Inhalt |
|---|---|
| `app/tracker.py` | Lokaler HTTP-Server (nur `127.0.0.1:8765`) und Spielstand-Watcher. Parser für das Avalanche-Data-Format (ADF) und Jenkins-lookup3-Hashing für Art-, Fell- und Dateinamen. |
| `app/mapimg.py` | Liest Reservatskarten (BC3-Texturen) und Spawn-Maps aus den Spielarchiven. |
| `app/window.py` | App-Fenster (pywebview/WebView2) und Windows-Benachrichtigungen. |
| `app/overlay.py` | Overlay-Fenster über dem Spiel (tkinter). |
| `app/ui.html` | Oberfläche. |
| `app/species.json` | Arten mit Diamant-Grenzen. Die Werte stammen aus dem Community-Tool [apc](https://github.com/cpypasta/apc). |
| `app/furs.json` | Fellvarianten. |
| `app/reserves.json` | Reservate. |
| `app/spawnmaps.json` | Spawn-Map-Dateien je Reservat und Art. |
| `tools/build_exe.py` | Baut die exe. |

Persönliche Daten (`daten/`), die exe und Build-Dateien werden nicht ins Repository übernommen.

Fan-Projekt, nicht mit Expansive Worlds oder Avalanche Studios verbunden.
