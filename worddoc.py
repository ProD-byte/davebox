"""Text aus alten Word-Dateien (.doc, Word 6 bis 2003) lesen – ohne Zusatzpakete.

Eine .doc ist ein "Compound File" (ein kleines Dateisystem in der Datei). Darin liegt der Strom
"WordDocument" mit dem Text; bei Word 97+ verraten die "Pieces" in der Tabelle ("0Table"/"1Table"),
wo welche Textstuecke stehen (8-Bit Windows-1252 oder UTF-16)."""
import re
import struct

ENDE = 0xFFFFFFFE
FREI = 0xFFFFFFFF


class _Cfb:
    def __init__(self, d):
        if d[:8] != bytes.fromhex("d0cf11e0a1b11ae1"):
            raise ValueError("keine Word-Datei")
        self.d = d
        self.gross = 1 << struct.unpack_from("<H", d, 0x1E)[0]
        self.klein = 1 << struct.unpack_from("<H", d, 0x20)[0]
        n_fat, erstes_dir = struct.unpack_from("<II", d, 0x2C)
        self.grenze, erste_mini, n_mini, erstes_difat, n_difat = struct.unpack_from("<IIIII", d, 0x38)
        difat = [x for x in struct.unpack_from("<109I", d, 0x4C) if x < 0xFFFFFFFA]
        s, pro = erstes_difat, self.gross // 4 - 1
        for _ in range(n_difat):
            if s >= 0xFFFFFFFA:
                break
            werte = struct.unpack_from(f"<{pro + 1}I", d, self._ab(s))
            difat += [x for x in werte[:pro] if x < 0xFFFFFFFA]
            s = werte[pro]
        self.fat = []
        for s in difat[:n_fat]:
            self.fat += struct.unpack_from(f"<{self.gross // 4}I", d, self._ab(s))
        self.eintraege = {}
        roh = self._kette(erstes_dir)
        for i in range(0, len(roh) - 127, 128):
            laenge = struct.unpack_from("<H", roh, i + 0x40)[0]
            name = roh[i:i + max(laenge - 2, 0)].decode("utf-16-le", "replace")
            art = roh[i + 0x42]
            start, groesse = struct.unpack_from("<II", roh, i + 0x74)
            if art == 5:
                self.wurzel = (start, groesse)
            elif art == 2:
                self.eintraege[name] = (start, groesse)
        self.minifat = []
        if n_mini:
            m = self._kette(erste_mini)
            self.minifat = list(struct.unpack_from(f"<{len(m) // 4}I", m))
        self.ministrom = self._kette(self.wurzel[0])[:self.wurzel[1]] if hasattr(self, "wurzel") else b""

    def _ab(self, s):
        return (s + 1) * self.gross

    def _kette(self, s, fat=None, groesse=None, quelle=None):
        fat = self.fat if fat is None else fat
        groesse = groesse or self.gross
        teile, gesehen = [], set()
        while s < len(fat) and s not in gesehen and s not in (ENDE, FREI):
            gesehen.add(s)
            ab = self._ab(s) if quelle is None else s * groesse
            teile.append((self.d if quelle is None else quelle)[ab:ab + groesse])
            s = fat[s]
        return b"".join(teile)

    def strom(self, name):
        if name not in self.eintraege:
            return None
        start, groesse = self.eintraege[name]
        if groesse < self.grenze:
            return self._kette(start, self.minifat, self.klein, self.ministrom)[:groesse]
        return self._kette(start)[:groesse]


def _aufraeumen(t):
    # Feldbefehle (\x13 Befehl \x14 Ergebnis \x15): nur das Ergebnis behalten
    for _ in range(5):
        neu = re.sub(r"\x13[^\x13\x14\x15]*\x14([^\x13\x15]*)\x15", r"\1", t)
        neu = re.sub(r"\x13[^\x13\x14\x15]*\x15", "", neu)
        if neu == t:
            break
        t = neu
    t = t.replace("\r\x07", "\n").replace("\x07", "\t").replace("\x0b", "\n").replace("\x0c", "\n\n").replace("\r", "\n")
    t = t.replace("\x1e", "-").replace("\x1f", "").replace("\xa0", " ")
    t = re.sub(r"[\x00-\x08\x0e-\x1f]", "", t)
    t = re.sub(r"[ \t]+\n", "\n", t)
    return re.sub(r"\n{3,}", "\n\n", t).strip()


def text(daten):
    """Bytes einer .doc -> reiner Text (Absaetze durch Zeilenumbrueche getrennt)."""
    cfb = _Cfb(daten)
    wd = cfb.strom("WordDocument")
    if not wd or struct.unpack_from("<H", wd, 0)[0] not in (0xA5EC, 0xA5DC):
        raise ValueError("kein Word-Text gefunden")
    nfib = struct.unpack_from("<H", wd, 2)[0]
    flags = struct.unpack_from("<H", wd, 0x0A)[0]
    if nfib >= 0xC1 and len(wd) > 0x01AA:                     # Word 97 und neuer: Piece-Tabelle
        fc_clx, lcb_clx = struct.unpack_from("<II", wd, 0x01A2)
        tab = cfb.strom("1Table" if flags & 0x0200 else "0Table") or b""
        clx = tab[fc_clx:fc_clx + lcb_clx]
        i = 0
        while i < len(clx) and clx[i] == 1:                   # Formatierungen ueberspringen
            i += 3 + struct.unpack_from("<H", clx, i + 1)[0]
        if i < len(clx) and clx[i] == 2:
            lcb = struct.unpack_from("<I", clx, i + 1)[0]
            plc = clx[i + 5:i + 5 + lcb]
            n = (len(plc) - 4) // 12
            cps = struct.unpack_from(f"<{n + 1}I", plc)
            stuecke = []
            for k in range(n):
                fc = struct.unpack_from("<I", plc, 4 * (n + 1) + 8 * k + 2)[0]
                anzahl = cps[k + 1] - cps[k]
                if fc & 0x40000000:
                    ab = (fc & 0x3FFFFFFF) // 2
                    stuecke.append(wd[ab:ab + anzahl].decode("cp1252", "replace"))
                else:
                    stuecke.append(wd[fc:fc + 2 * anzahl].decode("utf-16-le", "replace"))
            return _aufraeumen("".join(stuecke))
    fc_min, fc_mac = struct.unpack_from("<II", wd, 0x18)       # Word 6/95: Text am Stueck
    return _aufraeumen(wd[fc_min:fc_mac].decode("cp1252", "replace"))
