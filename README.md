# Technic Hub Studio

Eine Windows-Desktop-App zum Verbinden, Steuern und Programmieren von LEGO Technic Hubs und Mould-King-MK6.0-Modulen über Bluetooth.

## Funktionen

- automatische Suche nach LEGO Technic Hubs
- manuelle Steuerung der Motoranschlüsse A bis F (MK6.0) beziehungsweise A bis D (Technic Hub)
- grafische Programmliste mit Motor-, Stopp-, Warte-, Sensor- und Wiederholschritten
- Ausführung von Sensorbedingungen mit Zeitlimit
- Live-Anzeige von Sensorwerten
- lokale Speicherung von Programmen
- integrierter Simulator für Tests ohne Hub
- animierter Start mit zusammengebautem THEO-Schriftzug

## Voraussetzungen

- Windows 10 oder 11 mit aktiviertem Bluetooth
- Python 3.11 oder neuer
- LEGO Technic Hub oder Mould-King-MK6.0-Modul mit geladenen Batterien

## Entwicklungsstart

```powershell
py -m venv .venv
.venv\Scripts\activate
python -m pip install --editable .[dev]
technic-hub-studio
```

Tests werden mit `pytest` ausgeführt.

## Windows-EXE erstellen

```powershell
pyinstaller --noconfirm --onefile --windowed --name TechnicHubStudio src\technic_hub\main.py
```

Die ausführbare Datei liegt anschließend unter `dist\TechnicHubStudio.exe`. Beim ersten Start kann Windows nach der Bluetooth-Berechtigung fragen.

## Hub verbinden

1. Den Technic Hub einschalten.
2. Den Hub über die mittlere Taste in den verbindbaren Zustand versetzen.
3. In der App **Hub suchen & verbinden** wählen.
4. Den gewünschten Hub auswählen.

Die Lampe des Hubs kann sich während einer erfolgreichen Verbindung farblich verändern.

Für ein Mould-King-MK6.0-Modul oben den Gerätetyp **Mould King MK6.0** wählen und den Geräteplatz
auswählen. Der Geräteplatz muss auch am Modul über dessen Taste eingestellt werden (LED: ein, zwei
oder drei Blinksignale). Danach **MK6.0 verbinden** wählen. Das MK6.0 wird über BLE-Werbung
gesteuert und benötigt keine GATT-Kopplung. Die App speichert ihre Steuerungs-ID; wenn das Modul
zuvor mit einer anderen App verbunden war, schalte es vor dem Verbinden einmal aus und wieder ein.
Es liefert keine Sensorwerte zurück; der Sensor-Tab ist deshalb für diesen Gerätetyp deaktiviert.

## Hinweise zur Hardware

Technic Hubs verwenden LEGO Wireless Protocol 3 über Bluetooth LE. Das MK6.0 wird über BLE-Werbung gesteuert. Sensorwerte werden nur bei Technic Hubs im Standardmodus des angeschlossenen Geräts ausgelesen; die Bedeutung der Werte hängt vom Sensor ab. An Technic-Hub-Anschlüssen sollten nur kompatible Powered-Up-/Technic-Motoren und -Sensoren betrieben werden.

Programme werden unter `%APPDATA%\TechnicHubStudio\programs.json` gespeichert.

LEGO und Technic sind Marken der LEGO Group. Dieses Projekt steht in keiner Verbindung zur LEGO Group.