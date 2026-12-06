"""Dave Box – Demoszene.

Die Demos selbst liegen auf archive.org (Sammlung "MS-DOS demoscene", dort
schon im Browser-Emulator lauffaehig gemacht). Die Dave Box bringt nur diese
Auswahl an Klassikern als Liste mit und bindet sie auf Wunsch mit einem Klick
ein. Wer die Demoszene nicht mag, loescht die Demos wie jedes Spiel.
"""

SAMMLUNG = "msdos_demoscene"

# (archive.org-Kennung, Titel, Gruppe, Jahr, kurzer Satz)
KLASSIKER = [
    ("demoscene_SecondReality-FutureCrew", "Second Reality", "Future Crew", 1993,
     "Die berühmteste PC-Demo überhaupt."),
    ("demoscene_Unreal-FutureCrew", "Unreal", "Future Crew", 1992,
     "Der erste große Wurf von Future Crew."),
    ("demoscene_Panic-FutureCrew", "Panic", "Future Crew", 1992,
     "Frühe Future-Crew-Demo voller Effekte."),
    ("demoscene_CrystalDream2-Triton", "Crystal Dream 2", "Triton", 1993,
     "Von Triton – den Machern von FastTracker."),
    ("demoscene_HeartQuake-iguana", "HeartQuake", "Iguana", 1994,
     "Der spanische Klassiker."),
    ("demoscene_Verses-ElectromotiveForce", "Verses", "Electromotive Force", 1994,
     "Stimmungsvolle Bilder und Musik."),
    ("demoscene_Ambience-Tran", "Ambience", "Tran", 1994,
     "Ruhige, schwebende Effekte."),
    ("demoscene_Tornado-Complex", "Tornado", "Complex", 1994,
     "Finnische Demo-Kunst."),
    ("demoscene_Flame-orange", "Flame", "Orange", 1994,
     "Schräg, bunt und künstlerisch."),
    ("demoscene_Juice-PsychicLink", "Juice", "Psychic Link", 1995,
     "Saftige Farben, treibende Musik."),
    ("demoscene_StarsWondersoftheWorld-nooon", "Stars: Wonders of the World", "NoooN", 1995,
     "Eine Reise zu den Sternen."),
    ("demoscene_Caero-Plant", "Caero", "Plant & EMF", 1995,
     "Flug durch eine 3D-Welt."),
    ("demoscene_Cyboman3-Plant", "Cyboman 3", "Plant", 1995,
     "Der Roboter ist zurück."),
    ("demoscene_LasseReinbng-CubicTeameeN", "Lasse Reinbøng", "Cubic Team & $eeN", 1995,
     "Völlig verrückt und lustig."),
    ("demoscene_Toasted-CubicTeameeN", "Toasted", "Cubic Team & $eeN", 1996,
     "Noch mehr Unsinn mit Stil."),
    ("demoscene_Megablast-orange", "Megablast", "Orange", 1996,
     "Wild zusammengeschnittene Kunst."),
    ("demoscene_Contrast-Oxygene", "Contrast", "Oxygene", 1996,
     "Elegante Effekte mit Gefühl."),
]

# Musikprogramme der Szene – damit kann man selbst Tracker-Musik machen
TRACKER = [
    ("demoscene_Fasttracker2-Triton", "FastTracker 2", "Triton", 1995,
     "Das Musikprogramm der Szene."),
    ("demoscene_ImpulseTracker214", "Impulse Tracker 2.14", "Jeffrey Lim", 1997,
     "Tracker für ausgefeilte Stücke."),
    ("demoscene_ScreamTracker321-FutureCrew", "Scream Tracker 3.21", "Future Crew", 1994,
     "Der Tracker von Future Crew."),
]


def als_liste():
    def eintrag(t, art):
        aid, titel, gruppe, jahr, satz = t
        return {"id": aid, "titel": titel, "gruppe": gruppe, "jahr": jahr, "satz": satz, "art": art,
                "bild": "/api/archiv/bild?gross=1&id=" + aid,
                "link": "https://archive.org/details/" + aid}
    return [eintrag(t, "demo") for t in KLASSIKER] + [eintrag(t, "tracker") for t in TRACKER]


def finde(aid):
    for t in KLASSIKER + TRACKER:
        if t[0] == aid:
            return t
    return None
