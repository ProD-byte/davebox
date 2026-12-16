"""Dave Box – sichere Verbindungen (HTTPS) auch auf frisch installiertem Windows.

Ein neues Windows hat anfangs nur wenige Stammzertifikate; die uebrigen holt es erst nach, wenn ein
Browser die Seite einmal besucht hat. Python nimmt nur, was schon im Windows-Speicher liegt – dann
scheitern Downloads und Updates von GitHub mit „CERTIFICATE_VERIFY_FAILED“.

Darum: Windows-Zertifikate PLUS die mitgelieferte certifi-Liste. Firmen-/Virenscanner-Zertifikate
aus Windows bleiben gueltig, und GitHub & Co. klappen auch ohne vorherigen Browser-Besuch.
Muss vor allen Netzzugriffen importiert werden (server.py macht das als Erstes).
"""
import ssl


def _kontext(*a, **k):
    ctx = _alt(*a, **k)
    if _CA:
        try:
            ctx.load_verify_locations(_CA)
        except (OSError, ssl.SSLError):
            pass
    return ctx


try:
    import certifi
    _CA = certifi.where()
except ImportError:                      # Pi: dort kommen die Zertifikate vom System (ca-certificates)
    _CA = None

_alt = ssl.create_default_context
if _CA:
    ssl._create_default_https_context = _kontext
