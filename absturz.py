"""Dave Box – Wenn ein Spiel gleich nach dem Start abbricht.

1. Nach jedem DOS-Spiel schreibt ein winziges DOS-Programm (SCHIRM.COM, 52 Byte, unten
   als Bytes) den Textbildschirm nach W:\\SCHIRM.BIN. Bricht das Spiel nach wenigen
   Sekunden ab, steht dort fast immer die Fehlermeldung ("Playback failed ... IRQ").
2. diagnose() uebersetzt bekannte Meldungen in verstaendliches Deutsch und schlaegt
   eine Loesung vor – wenn moeglich eine, die die Dave Box selbst ausprobieren kann.
3. Beim Hinzufuegen startet die Box das Spiel einmal unsichtbar (SDL "dummy": kein
   Fenster, kein Ton) und probiert bekannte Loesungen gleich selbst aus.
"""
import re
from pathlib import Path

# SCHIRM.COM (8086-Maschinencode):
#   mov ah,3Ch / xor cx,cx / mov dx,name / int 21h / jc ende    ; Datei anlegen
#   mov bx,ax / push ds / mov ax,0B800h / mov ds,ax / xor dx,dx
#   mov cx,4000 / mov ah,40h / int 21h / pop ds                   ; 80x25 Zeichen+Farbe schreiben
#   mov ah,3Eh / int 21h                                          ; schliessen
#   ende: mov ax,4C00h / int 21h
#   name db "W:\SCHIRM.BIN",0
SCHIRM_COM = bytes([
    0xB4, 0x3C, 0x31, 0xC9, 0xBA, 0x26, 0x01, 0xCD, 0x21, 0x72, 0x16, 0x89, 0xC3, 0x1E,
    0xB8, 0x00, 0xB8, 0x8E, 0xD8, 0x31, 0xD2, 0xB9, 0xA0, 0x0F, 0xB4, 0x40, 0xCD, 0x21, 0x1F,
    0xB4, 0x3E, 0xCD, 0x21, 0xB8, 0x00, 0x4C, 0xCD, 0x21]) + b"W:" + bytes([0x5C]) + b"SCHIRM.BIN\x00"
LAUFWERK = "w"

# Laeuft ein Spiel kuerzer, war es vermutlich ein Absturz (Spiele-Intros dauern laenger).
KURZ = 20


def schirm_ordner(ordner):
    """Ordner fuer Laufwerk W: mit SCHIRM.COM darin; alte SCHIRM.BIN wird geloescht."""
    ordner = Path(ordner)
    ordner.mkdir(parents=True, exist_ok=True)
    com = ordner / "SCHIRM.COM"
    if not com.exists() or com.read_bytes() != SCHIRM_COM:
        com.write_bytes(SCHIRM_COM)
    (ordner / "SCHIRM.BIN").unlink(missing_ok=True)
    return ordner


def schirm_lesen(ordner):
    """Textbildschirm -> Liste der Zeilen (ohne leere am Ende) oder [] (nichts da / Grafikmuell)."""
    try:
        roh = (Path(ordner) / "SCHIRM.BIN").read_bytes()
    except OSError:
        return []
    zeichen = bytes(roh[0::2]).decode("cp437", "replace")
    zeilen = [zeichen[i * 80:(i + 1) * 80].rstrip() for i in range(25)]
    text = "".join(zeilen)
    # Im Grafikmodus steht in B800 Muell: dann sind kaum Buchstaben dabei
    if not text.strip() or sum(c.isalnum() or c == " " for c in text) < 0.6 * len(text):
        return []
    while zeilen and not zeilen[-1]:
        zeilen.pop()
    while zeilen and not zeilen[0]:
        zeilen.pop(0)
    return zeilen


# (Muster, Was ist los, Was hilft, Loesung, die die Dave Box selbst probieren kann)
BEKANNT = [
    (r"runtime error 200|divide (overflow|error|by zero)|division by zero",
     "Das Spiel ist zu alt für einen so schnellen Computer und rechnet sich beim Start kaputt.",
     "Mit gebremstem Tempo starten.", "langsamer"),
    (r"packed file (is )?corrupt",
     "Das Spiel kommt mit dem vielen freien Speicher nicht klar (ein bekannter Fehler alter Programme).",
     "Mit dem Speicher-Trick (LOADFIX) starten.", "loadfix"),
    (r"conflicting irq|playback failed|sound ?blaster.*(not|error|fail)|dsp (reset|version)|"
     r"(irq|dma).*(error|fail|wrong)|sound (card )?(init|error)",
     "Die Soundkarten-Einstellung des Spiels passt nicht zur Dave Box.",
     "Im Setup des Spiels „Sound Blaster 16“ wählen: Port 220, IRQ 5, DMA 1, High-DMA 5.", "setup"),
    (r"run setup|setup (first|before)|configure|not (been )?configured|no (setup|config)",
     "Das Spiel will zuerst eingerichtet werden.",
     "Einmal das Setup starten und die Einstellungen speichern.", "setup"),
    (r"not enough (memory|conventional)|insufficient memory|out of memory|memory allocation|"
     r"nicht genug (arbeits)?speicher",
     "Dem Spiel fehlt Arbeitsspeicher.",
     "Mit dem Speicher-Trick (LOADFIX) starten.", "loadfix"),
    (r"insert .*(cd|disc|disk)|cd-?rom (not|drive)|mscdex|please insert|cd (not found|required)|"
     r"legen sie .*(cd|diskette)",
     "Das Spiel sucht seine CD oder Diskette.",
     "Unter „Technik“ prüfen, ob die CD zum Spiel dazugehört (oder neu hinzufügen).", None),
    (r"vesa|vbe|video mode|svga|graphics (card|adapter)",
     "Der gewählte Grafikmodus passt nicht.",
     "Im Setup des Spiels einen einfacheren Grafikmodus wählen (z. B. 320×200 / VGA).", "setup"),
    (r"bad command or file name|befehl oder dateiname|file not found|cannot find|can'?t find|"
     r"unable to (open|find|load)|datei nicht gefunden|missing",
     "Dem Spiel fehlt eine Datei – oder es wurde die falsche Startdatei gewählt.",
     "Unter „Technik“ eine andere Startdatei wählen oder das Spiel neu hinzufügen.", None),
    (r"dos/?4gw.*(error|fatal)|dpmi|exception|general protection|page fault|abnormal program termination",
     "Das Spiel ist mit einem technischen Fehler abgestürzt.",
     "Mit gebremstem Tempo probieren – manche Spiele mögen keine schnellen Prozessoren.", "langsamer"),
]


def diagnose(zeilen):
    """Bildschirmzeilen -> {"grund", "rat", "loesung", "meldung"} oder None (nichts Bekanntes)."""
    text = "\n".join(zeilen)
    for muster, grund, rat, loesung in BEKANNT:
        m = re.search(muster, text, re.I)
        if m:
            zeile = next((z.strip() for z in zeilen if re.search(muster, z, re.I)), m.group(0))
            return {"grund": grund, "rat": rat, "loesung": loesung, "meldung": zeile}
    return None


def letzte_zeilen(zeilen, n=12):
    """Nur, was das Spiel geschrieben hat: ohne DOSBox-Begruessung, Mount-Meldungen und LOADFIX-Zeilen."""
    start = 0
    for i, z in enumerate(zeilen):
        if z.startswith("╚") or re.search(r"mounted as|^Drive [A-Z] is mounted|^Laufwerk [A-Z]", z):
            start = i + 1
    rest = [z for z in zeilen[start:] if not re.fullmatch(r"\s*\d+ kB (allocated|freed)\.?\s*", z)]
    while rest and not rest[0].strip():
        rest.pop(0)
    return rest[-n:]
