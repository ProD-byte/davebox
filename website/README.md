# daveslab.de/software

WordPress-Seite id 121 (daveslab.de/software), ein HTML-Block.

- `software-inhalt.html` - Inhalt (Menue, Kopf, Dave-Box-Karte, Fuss)
- `software-extra.css` - Stil der Software-Seite (Grund-Stil kommt von der Kunst-Seite)
- `seite_bauen.py` - setzt alles zu `software-seite.html` zusammen (DE/EN-Woerterbuch steht im Skript)

Speichern: im Browser bei daveslab.de angemeldet, per WP-REST-API `/wp-json/wp/v2/pages/121` (Nonce ueber `/wp-admin/admin-ajax.php?action=rest-nonce`), Inhalt in `<!-- wp:html -->` einpacken.
Der Reiter *Software* steht auf allen Seiten (5, 49, 56, 121) direkt hinter *Basteln*.

Download-Knopf Windows: feste Adresse `releases/download/windows/DaveBox-Setup.exe` (Release-Tag `windows`, Vorabversion).
Neuer Installer: `python werkzeuge/windows_hochladen.py` – ersetzt die Datei dort, die Seite muss nicht geaendert werden.
