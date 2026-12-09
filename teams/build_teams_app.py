"""Erzeugt das Teams-App-Paket (läuft auch in Outlook und Microsoft 365, persönliche Tabs).

Aufruf: python teams/build_teams_app.py https://montage.example.com
Ergebnis: teams/minol-cockpit.zip → in Teams unter Apps → Apps verwalten → App hochladen.
Die URL muss per HTTPS erreichbar sein (z. B. Azure App Service oder ein Tunnel für Tests).
"""
import json, sys, uuid, zipfile, pathlib
from urllib.parse import urlparse

here = pathlib.Path(__file__).parent
url = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else sys.exit(__doc__)
tpl = (here / "manifest.template.json").read_text()
idf = here / ".app_id"
app_id = idf.read_text().strip() if idf.exists() else str(uuid.uuid4())
idf.write_text(app_id)
m = tpl.replace("{{APP_URL}}", url).replace("{{APP_HOST}}", urlparse(url).netloc).replace("{{APP_ID}}", app_id)
json.loads(m)
with zipfile.ZipFile(here / "minol-cockpit.zip", "w") as z:
    z.writestr("manifest.json", m)
    z.write(here / "color.png", "color.png")
    z.write(here / "outline.png", "outline.png")
print("Erstellt:", here / "minol-cockpit.zip")
