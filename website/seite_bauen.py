"""Baut den Inhalt der WordPress-Seite daveslab.de/software aus:
   - Grund-Stil der DavesLab-Seiten (aus der Kunst-Seite, Datei als Argument)
   - software-extra.css, software-inhalt.html und dem DE/EN-Woerterbuch unten.
Aufruf: python website/seite_bauen.py <kunst-seite.html> -> website/software-seite.html"""
import json
import sys
from pathlib import Path

HIER = Path(__file__).resolve().parent

EN = {
    "Spiele": "Games", "Kunst": "Art", "Basteln": "Making", "Software": "Software", "Über": "About",
    "SOFTWARE": "SOFTWARE", "Open Source · frei zum Mitmachen": "Open source · free to join in",
    "Programme, die": "Programs that are", "Spaß machen.": "fun.",
    "Eigene Software aus dem Lab – offen auf GitHub, zum Ausprobieren, Weiterbauen und Mitmachen.":
        "Home-made software from the lab – open on GitHub, to try out, build on and join in.",
    "In Entwicklung": "In development", "Open Source · GPL-3.0": "Open source · GPL-3.0",
    "Die Spielkiste für DOS-Klassiker.": "The game box for DOS classics.",
    "Eine eigene Spielkonsolen-Oberfläche für alte PC-Spiele: einschalten, Spiel aussuchen, losspielen – mit Maus, Gamepad oder Touch, im Röhrenmonitor-Look. Die Dave Box läuft als eigenes SD-Karten-Image auf dem Raspberry Pi 5 oder als Programm unter Windows und startet die Spiele in DOSBox Staging und ScummVM.":
        "A games-console interface of its own for old PC games: switch on, pick a game, play – with mouse, gamepad or touch, in a CRT-monitor look. Dave Box runs as its own SD card image on the Raspberry Pi 5 or as a program on Windows and starts the games in DOSBox Staging and ScummVM.",
    "Spiele hinzufügen ohne Gefummel – ZIP, CD-Abbild oder Diskette, die Box findet alles selbst":
        "Add games without fiddling – ZIP, CD image or floppy disk, the box figures it all out",
    "Echte Cover, Originalnamen und die „Rückseite der Packung“ zu jedem Spiel":
        "Real covers, original names and the “back of the box” for every game",
    "Pause mit Handbuch, Gamepad als Maus, LAN-Party mit Freunden":
        "Pause with the manual, gamepad as a mouse, LAN party with friends",
    "Deutsch und Englisch, Updates direkt aus GitHub": "German and English, updates straight from GitHub",
    "Die Dave Box enthält keine Spiele – bitte nur eigene Spiele, Shareware oder Freeware verwenden. Das fertige SD-Image folgt.":
        "Dave Box contains no games – please only use your own games, shareware or freeware. The finished SD image is coming.",
    "Quellcode auf GitHub →": "Source code on GitHub →",
    "⬇ Für Windows herunterladen": "⬇ Download for Windows",
    "Windows-Beta · aktualisiert sich danach von selbst · ohne Administratorrechte. Das Setup ist nicht signiert: Meldet Windows „Der Computer wurde durch Windows geschützt“, auf „Weitere Informationen“ und dann „Trotzdem ausführen“ klicken.":
        "Windows beta · updates itself afterwards · no administrator rights needed. The installer is not signed: if Windows says “Windows protected your PC”, click “More info” and then “Run anyway”.",
    "· Ideen werden spielbar. © 2026": "· Ideas become playable. © 2026",
    "Gebaut mit": "Built with",
}

SPRACHSKRIPT = """<script>
/* DavesLab: Sprachen DE / EN (Texte werden im Browser getauscht, Deutsch steht im HTML) */
(function(){
var root=document.getElementById('dl');if(!root||root.dataset.spr)return;root.dataset.spr='1';
var D=%s;
var IDX={en:0};
var links=root.querySelector('.dl-nav .dl-links');
if(links&&!root.querySelector('.dl-lang')){var r=document.createElement('div');r.className='dl-rechts';links.parentNode.insertBefore(r,links);r.appendChild(links);
  var g=document.createElement('div');g.className='dl-lang';g.innerHTML='<button type="button" data-l="de">DE</button><button type="button" data-l="en">EN</button>';r.appendChild(g);}
function knoten(f){var w=document.createTreeWalker(root,NodeFilter.SHOW_TEXT),n;while(n=w.nextNode()){if(n.parentNode.closest('script,style'))continue;f(n);}}
var sprache='de';
function setze(l){sprache=l;var i=IDX[l];
  knoten(function(n){if(n.deText===undefined){var k=n.nodeValue.replace(/\\s+/g,' ').trim();if(!D[k])return;n.deText=n.nodeValue;n.deKey=k;}
    n.nodeValue=(i===undefined)?n.deText:n.deText.replace(/\\S[\\s\\S]*\\S|\\S/,D[n.deKey][i]);});
  root.querySelectorAll('.dl-lang button').forEach(function(b){b.classList.toggle('on',b.dataset.l===l);});
  document.documentElement.lang=l;}
try{sprache=localStorage.getItem('dl-sprache')||'';}catch(e){}
if(!/^(de|en)$/.test(sprache)){var b=(navigator.language||'de').slice(0,2).toLowerCase();sprache=/^(de|en)$/.test(b)?b:'en';}
root.querySelectorAll('.dl-lang button').forEach(function(b){b.addEventListener('click',function(){setze(b.dataset.l);try{localStorage.setItem('dl-sprache',b.dataset.l);}catch(e){}});});
setze(sprache);
})();
</script>
"""


def main():
    kunst = Path(sys.argv[1]).read_text(encoding="utf-8")
    stil = kunst[: kunst.index("</style>")]           # Grund-Stil der DavesLab-Seiten
    extra = (HIER / "software-extra.css").read_text(encoding="utf-8")
    inhalt = (HIER / "software-inhalt.html").read_text(encoding="utf-8")
    woerter = "{" + ",\n".join(f"{json.dumps(k, ensure_ascii=False)}:[{json.dumps(v, ensure_ascii=False)}]"
                               for k, v in EN.items()) + "}"
    seite = (stil.rstrip() + "\n/* Software-Seite */\n" + extra.strip() + "\n</style>\n\n"
             + '<div class="dl" id="dl">\n' + inhalt + "\n" + SPRACHSKRIPT % woerter)
    ziel = HIER / "software-seite.html"
    ziel.write_text(seite, encoding="utf-8")
    print(ziel, len(seite), "Zeichen")


if __name__ == "__main__":
    main()
