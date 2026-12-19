# Claude auf deinen Echo Dots einrichten

## Was du brauchst

- Einen Anthropic-API-Schlüssel (https://console.anthropic.com → API Keys)
- Ein Amazon-Entwicklerkonto (https://developer.amazon.com)
- Deine beiden Echo Dots im selben Amazon-Konto

## Schritt 1: Skill in der Alexa Developer Console anlegen

1. Öffne https://developer.amazon.com/alexa/console/ask
2. Klick auf **Skill erstellen**
3. Name: **Claude Assistent**
4. Sprache: **Deutsch (DE)**
5. Typ: **Custom** (Benutzerdefiniert)
6. Hosting: **Alexa-hosted (Python)**  
   → Amazon stellt dir eine kostenlose Lambda-Funktion bereit
7. Region: **EU (Irland)** für niedrigste Latenz

## Schritt 2: Interaction Model hochladen

1. Gehe zu **Build → Interaction Model → JSON Editor**
2. Ersetze den Inhalt mit dem Text aus  
   `skill-package/interactionModels/custom/de-DE.json`
3. Klick auf **Modell speichern** und dann **Modell erstellen**

## Schritt 3: Lambda-Code einfügen

1. Gehe zu **Code** (oben im Menü)
2. Ersetze den Inhalt von `lambda_function.py` mit dem Text aus  
   `lambda/lambda_function.py`
3. Ersetze `requirements.txt` mit dem Text aus  
   `lambda/requirements.txt`
4. Klick auf **Deploy** (Bereitstellen)

## Schritt 4: API-Schlüssel eintragen

Da Alexa-hosted Skills keine Umgebungsvariablen-Oberfläche haben,
speichere den Schlüssel als Datei:

1. Erstelle im Code-Editor eine neue Datei: `api_key.txt`
2. Schreib nur deinen API-Schlüssel hinein (keine Leerzeichen, kein Zeilenumbruch)
3. Ändere den Anfang von `lambda_function.py` – füge nach den Imports hinzu:

```python
import pathlib

_key_file = pathlib.Path(__file__).parent / "api_key.txt"
if _key_file.exists():
    os.environ.setdefault("ANTHROPIC_API_KEY", _key_file.read_text().strip())
```

4. Klick nochmal auf **Deploy**

**Alternative – eigene AWS Lambda:**  
Wenn du eine eigene Lambda-Funktion nutzt, trage `ANTHROPIC_API_KEY`
direkt als Umgebungsvariable in der Lambda-Konfiguration ein.

## Schritt 5: Testen

1. Gehe zu **Test** (oben im Menü)
2. Stelle den Schalter auf **Development** (Entwicklung)
3. Tippe: `öffne claude assistent`
4. Dann: `was ist Quantenphysik`

Sobald der Test funktioniert, ist der Skill automatisch auf allen
Echo-Geräten verfügbar, die mit deinem Amazon-Konto verbunden sind –
also auf beiden Dots (dem flachen und dem runden).

## Benutzung

Sage zu deinem Echo:

- **"Alexa, öffne claude assistent"** → startet den Skill
- Stelle dann einfach deine Frage
- Der Skill merkt sich den Gesprächsverlauf innerhalb einer Sitzung
- **"Alexa, stopp"** → beendet den Skill

## Modell ändern

Standardmäßig nutzt der Skill `claude-opus-5-5` (das stärkste Modell).
Für schnellere Antworten kannst du in `lambda_function.py` die Zeile ändern:

```python
CLAUDE_MODEL = os.environ.get("CLAUDE_MODEL", "claude-haiku-5-5")
```

`claude-haiku-5-5` ist deutlich schneller und günstiger, aber etwas weniger leistungsfähig.

## Kosten

- **Alexa-Hosting:** Kostenlos (AWS Free Tier für Alexa Skills)
- **Claude API:** Je nach Nutzung. Typische Frage-Antwort-Paare kosten
  ca. 0,01–0,05 USD. Siehe https://docs.anthropic.com/en/docs/about-claude/pricing

## Optional: Echo rooten (für Fortgeschrittene)

Dein **flacher Echo Dot** (vermutlich 3. oder 2. Generation) kann mit
dem Tool *firebreak* gerootet werden. Damit könntest du theoretisch eine
eigene Linux-Distribution aufspielen (z. B. techo5-dot).

Dein **runder Echo Dot** (4. oder 5. Generation):
- **5. Gen:** Seit Dezember 2026 gibt es einen End-to-End-Root.
- **4. Gen:** Nur teilweise gerootet, Bootloader noch gesperrt.

**Risiken beim Rooten:**
- Das Gerät kann unbrauchbar werden (Brick)
- Die Garantie erlischt
- Alexa-Dienste funktionieren danach nicht mehr

**Empfehlung:** Der Alexa-Skill-Weg funktioniert auf beiden Dots ohne
jeden Eingriff und ist die sicherste Lösung. Rooten lohnt sich nur,
wenn du den Dot komplett als eigenständigen Linux-Rechner nutzen willst.
