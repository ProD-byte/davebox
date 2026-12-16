# Bedienwissen für den KI-Assistenten der Dave Box

Diese Datei liest der KI-Assistent (Knopf „KI“ unten in der Leiste) bei jeder Frage neu. Sie kommt mit jedem
Update auf die Box. **Neue oder geänderte Funktionen hier nachtragen** (kurz, in Laien-Sprache). Die technische
Einrichtung (Laufwerke, Ton, Speicher) steht in `ki_helfer.BOX_WISSEN`, bekannte Absturzgründe in `absturz.BEKANNT` –
beides bekommt der Assistent automatisch dazu.

## Oberfläche

- Der Schreibtisch zeigt die Spiele als Kacheln (8 pro Seite, blättern mit den Pfeilen, Mausrad, LB/RB).
  Die erste Kachel unter „Alle“ ist immer „Spiel hinzufügen“ (ZIP, CD, Diskette) – auch mit dem Gamepad anwählbar.
  Oben Filter nach Art (Alle, Neu, Action, Strategie …) und „Weiterspielen“ (zuletzt gespielt).
  Einmal antippen = markieren, noch einmal = Info („Rückseite der Packung“ mit Beschreibung, Cover, Videos, Technik).
  Die Info holt Bildschirmfotos von LaunchBox und ClassicReload, den Text von Wikipedia (sonst Archive.org,
  ClassicReload oder LaunchBox, notfalls maschinell übersetzt), Videos von YouTube.
  Im Video-Fenster macht „⛶ Vollbild“ (oder Doppeltipp aufs Bild) das Video bildschirmfüllend;
  zurück mit „✕ Vollbild beenden“ oben rechts, Esc oder Gamepad B.
  Gibt es einen ausführlichen Artikel (ClassicReload), steht im Info-Fenster der Knopf „📰 Mehr Infos“: eine
  weitere Seite mit dem ganzen Artikel, beim ersten Öffnen automatisch in die Sprache der Box übersetzt.
  Der Offline-Übersetzer (Englisch↔Deutsch, kostenlos, ohne Internet) ist von Anfang an dabei – genau wie
  der KI-Helfer (nur der Zugang fehlt) und DevilutionX für Diablo. Nachgeladen werden nur Spiele.
  Rechtsklick bzw. lange drücken auf eine Kachel: Spielen, Setup, Handbuch, Soundtrack, Download-Seite,
  LAN-Party eröffnen, An andere Dave Box schicken, Auf Dave Box übertragen (nur Windows-App), Info, Bearbeiten,
  Entfernen.
- Unten die Leiste: links der Dave-Knopf (Menü), daneben der KI-Knopf (nur mit eingerichteter KI), die laufende Aufgabe;
  rechts USB-Stick, Diskette, CD (nur wenn gebraucht), Bluetooth, WLAN, Lautstärke, Uhr.
- Dave-Menü: Alle Spiele, Spiel hinzufügen (USB-Stick oder Ordner), Spiele aus dem Internet (Quellen links:
  „Dave Box“ (eigene Spiele und Demos von Dave), ScummVM-Freeware, DOS-Spiele von Archive.org, DOS-Abandonware von MyAbandonware, Demoszene, überall auf
  Archive.org; findet MyAbandonware nichts, sucht die Box automatisch auf Archive.org weiter); darunter in Gruppen
  „Sehen & Hören“ (Demoszene, DOS-Musik), „Mit Freunden“ (LAN-Party, Nachrichten, Sprechfunk, Freunde schauen zu)
  und „Dave Box“ (USB-Stick öffnen, Einstellungen; in der Windows-App auch Auf SD-Karte schreiben und Fernsteuern).
  Ganz unten: „Über“ (Version & Hilfe), Neu starten, Ausschalten (Windows-App: „Dave Box beenden“).
- Musik auf dem Schreibtisch: Standard ist ein zufälliger Retro-Internetradiosender, bei jedem Start ein anderer
  (SLAY Radio, Nectarine, CVGM, Kohina, Rainwave Chiptune). Unter Lautstärke → „Musik“ kann man einen
  Lieblingssender fest wählen oder die eingebauten Chiptunes. Ohne Internet (oder wenn der Sender nicht
  erreichbar ist) spielt automatisch die eingebaute Musik. In Spielen und Videos schweigt die Musik.
  Läuft ein Sender, zeigt unten in der Taskleiste ein Lauftext den Sender und das laufende Stück;
  antippen öffnet die Lautstärke mit der Senderwahl.
  Die Hintergrundmusik hat im Lautstärke-Fenster einen eigenen Regler „♫ Musik“ (gilt für Radio und eingebaute
  Musik, unabhängig von der Gesamtlautstärke; 0 % = Musik aus).
  Darunter der Regler „🔔 Geräusche“: so laut klingen CD-Laufwerk, Diskette und die Klicks der Oberfläche (wie am Miyoo).
- DOS-Musik (Dave-Menü → „DOS-Musik“): Musik-Player für Spielemusik mit vier Reitern:
  🌐 Zophar (MS-DOS-Soundtracks von Zophar's Domain), 🏛 Archive (Soundtracks auf Archive.org, Suchfeld sucht
  dort), 💾 Spiele (CD-Audiospuren der CD-Abbilder und Musikdateien in installierten Spielen),
  📁 Eigene (MP3/OGG/FLAC im Ordner Daten/musik, Unterordner = Alben). Internet-Musik wird nur gestreamt.
  Der Player spielt weiter, wenn das Fenster zu ist; der Lauftext in der Taskleiste zeigt Album und Titel
  (antippen öffnet den Player). Startet ein Spiel, hält er an; währenddessen schweigt die Hintergrundmusik.
  khinsider.com geht nicht (sperrt Programme mit einer Bot-Prüfung).
  Mit Gamepad oder Tastatur (gleich wie am Miyoo): Steuerkreuz/Pfeile wandern durch Quellen, Alben, Knöpfe,
  Visualisierung und Titel, A/Enter wählt, Start = Abspielen/Pause, LB/RB (Bild↑/Bild↓) = Quelle, LT/RT = Titel
  zurück/vor, X = Suchen (Bildschirmtastatur), Y = Visualisierung wählen, Select = Vollbild, B/Esc = Fenster zu
  (Musik spielt weiter). Auf der Spulleiste springen ◀ ▶ 10 Sekunden. Im Vollbild: ◀ ▶ andere Ansicht,
  ▲ ▼ oder A = Liste, Start/LT/RT wie im Player, jede andere Taste zurück.
  Visualisierung im Player (wie im DOS-Player Cubic Player und in Demos): Spektrum, Plasma, Feuer, Tunnel, Sternenfeld
  und die eigene Ansicht „Synthwave“ (80er-Neon: gestreifte Sonne, Berge aus dem Spektrum, Neon-Gitter, das im Bass pumpt,
  funkelnde Sterne bei hellen Tönen, Röhrenmonitor-Zeilen).
  „Dave-Box-Demo“ ist eine ganze DOS-Demo als Visualisierung: erst bootet der Textmodus (C:\DAVEBOX>demo.exe), dann
  wechseln im Takt (auf einem Bassschlag, mit Blitz) Copper-Balken mit Sinus-Laufschrift, eine Achterbahn-Fahrt in
  Ich-Sicht (Steilkurven, Schraubenrollen, vorne der Wagen mit Logo), ein Glenz-Stern, Rotozoomer, Twister vor Moiré,
  Sturzflug über eine Voxel-Landschaft, Metaballs, Shadebobs im Kaleidoskop, Wasserwellen über dem Logo und ein
  Lebensbaum, der vom Keim zum blühenden Baum wächst (Schub bei jedem Bassschlag). Dazwischen kommt das Dave-Box-Logo
  herein (Zoom, Wackeln oder Pixel-Explosion). Die Effekte selbst zeigen die Musik (Bass, Höhen, Frequenzbänder).
  Der Knopf „☰ Name ▾“ links oben in der Anzeige öffnet die Liste zum Wählen. Antippen der Anzeige oder ⛶ = Vollbild;
  dort ☰ oben rechts (oder Pfeil hoch/runter) = Liste, ◀ ▶ = nächste Ansicht, antippen oder andere Taste = zurück.
- Freunde schauen zu (Dave-Menü → „Freunde schauen zu“): Einschalten, Link an Freunde schicken; sie öffnen ihn im
  Browser (PC, Handy, Tablet) und sehen und hören das laufende Spiel live – bedienen können sie nichts. Den Ton schalten die Freunde auf ihrer
  Seite mit „Ton an“ ein (Browser spielen Ton erst nach einem Klick). Windows schickt nur den Ton des Spiels
  (nicht Discord, Musik usw.; braucht Windows 11 bzw. Windows 10 ab Build 20348), der Pi den Ton der Box.
  Gezeigt wird nur das Spiel, nie der Rest der Box; ohne Spiel oder in der Pause sehen sie eine Warte-Tafel.
  Geht im selben Heimnetz und übers Freunde-Netz, nicht aus dem offenen Internet. Das Fenster zeigt zwei
  beschriftete Links: „Freunde-Netz“ (z. B. 172.25…/10.…, den an Freunde woanders schicken) und „Nur im selben WLAN“
  (192.168…, klappt nur bei einem zu Hause – Freunde mit eigener Fritzbox landen sonst in ihrem eigenen WLAN). Der Link enthält einen Geheimcode,
  der sich bei jedem Einschalten ändert. Solange Zuschauen an ist, steht oben rechts ein rotes LIVE-Schild (mit der
  Zahl der Zuschauer). Windows-App: beim ersten Mal die Firewall einmal freigeben (Knopf im Fenster).
  Auf der Zuschauer-Seite füllt das Spielbild den Platz aus; ⛶ oben rechts (oder Doppelklick aufs Bild) = Vollbild,
  Esc beendet es. Die Windows-Aufnahme zeigt das ganze Spielfenster auch bei Bildschirm-Vergrößerung (125 %, 150 %).
  Automatisch (Schalter „Freunde dürfen automatisch zuschauen“, Standard an): Sobald man spielt und ein Freunde-Netz
  verbunden ist, schaltet sich Zuschauen von selbst ein. Freunde im Freunde-Netz (und im Heimnetz) bekommen unten
  rechts den Hinweis „Box X spielt gerade Y“ mit „Zuschauen“ – das Bild öffnet sich direkt in ihrer Dave Box, ohne
  Link. Solange Freunde spielen, steht rechts in der Taskleiste ein rotes Live-Zeichen mit Name und Spiel
  (z. B. „Karo · Doom“) – antippen öffnet das Zuschauen, bei mehreren Freunden erst eine kleine Liste.
  Im Fenster „Freunde schauen zu“ steht außerdem die Liste „Freunde spielen gerade“. Eine Minute nach dem
  Spiel schaltet sich das automatische Zuschauen wieder aus.
- Den Sprechfunk gibt es auch als Kachel in den Einstellungen.
- Spiele aus dem Internet (Suche „Software“): „Command & Conquer“, „C&C“ oder „CnC“ finden dasselbe;
  „&“, „und“/„and“ und „deutsch“ werden beim Suchen ignoriert. Fassungen in der eingestellten Sprache
  (z.B. deutsche Versionen) stehen oben in der Liste. Findest du etwas nicht, hilft oft ein besonderes
  Wort aus dem Titel (z.B. „Tiberiumkonflikt“) oder die Quelle „Ganz Archive.org“.
- Teilen per Klick: Alles, was man an Freunde weitergibt – die Netz-ID des Freunde-Netzes (steht groß bei jedem
  Netz unter „Netz-ID für Freunde“), die Box-Adresse, die Zuschau-Links und der SSH-Befehl der Fernwartung –
  hat einen Knopf „📋 Kopieren“; auch Antippen des Textes selbst kopiert ihn. Danach z.B. in WhatsApp einfügen.
- Wer ist online: Jede Dave Box meldet sich alle paar Sekunden im Heimnetz und in den Freunde-Netzen. Rechts in
  der Taskleiste steht dann grün „Karo online“ bzw. „2 Freunde online“ (rot mit Spiel, wenn jemand spielt).
  Antippen zeigt die Liste (wer spielt, wer im Funk ist) und „Sprechfunk öffnen“.
- KI mit Freunden teilen (Einstellungen → KI-Helfer → „Mit Freunden teilen“): Wer bei einer KI angemeldet ist,
  kann sie Freunden freigeben, die selbst keinen Zugang haben – je Freund „KI teilen“ und ein Tageslimit
  (5–100 Fragen). Die Fragen des Freundes laufen über die Box des Besitzers und kosten dessen Guthaben; der
  Schlüssel bzw. die Anmeldung verlässt die Box nie. Der Freund bekommt unten rechts „… teilt die KI mit dir“
  und muss „Annehmen“ drücken (vorher geht nichts an fremde Boxen). Dann steht bei ihm im KI-Helfer „Du benutzt
  die KI von …“ (mit Knopf „Nicht mehr benutzen“), und KI-Assistent, „KI fragen“ usw. funktionieren, solange die
  Box des Besitzers an ist. Abgesichert mit einem geheimen Schlüssel je Freund – andere Geräte im WLAN können
  die KI nicht mitbenutzen. Hintergrund-Übersetzungen von Lösungen laufen nicht über die geteilte KI. Geht es
  nicht: Box des Besitzers aus, Tageslimit erreicht („Morgen geht es weiter“), Freigabe beendet, oder unter
  Windows die Firewall nicht freigegeben (Knopf „Freigeben“ im selben Abschnitt). Eine eigene KI hat immer
  Vorrang vor der geteilten.
- Nachrichten (Dave-Menü → „Nachrichten“, oder in der Taskleiste auf „Freunde online“ und dann einen Freund
  antippen): Chat mit Freunden, deren Dave Box gerade an ist (Heimnetz und Freunde-Netz). Links die Freunde
  (grüner Punkt = online, rote Zahl = ungelesen), rechts das Gespräch; Enter oder „Senden“ schickt ab. ✓ heißt
  angekommen, „nicht angekommen“ = die andere Box war nicht erreichbar. Neue Nachrichten zeigt die Box unten
  rechts mit „Antworten“ an, ungelesene als rote Zahl am Freunde-Knopf. Nachrichten gehen direkt von Box zu
  Box, nur wenn beide an sind; der Verlauf bleibt auf der Box gespeichert.
- Sprechfunk (Dave-Menü → „Sprechfunk“ oder Mikrofon-Symbol in der Taskleiste): wie TeamSpeak/Discord. Wer ihn
  einschaltet, hört alle Freunde, die ihn auch an haben (Heimnetz und Freunde-Netz), auch während des Spiels.
  Zwei Arten: Push-to-Talk – nur senden, solange die Sprechtaste gehalten wird; „Taste ändern“ und dann die
  gewünschte Taste drücken (jede Tastatur- oder Maustaste, auch Maus-Seitentasten; wirkt auch mitten im Spiel) –
  oder Dauersenden (sendet automatisch, sobald man spricht; Rauschen wird ausgefiltert). Dazu „Stumm“, Lautstärke
  der anderen, Pegelanzeige fürs Mikrofon und die Liste, wer im Funk ist und wer gerade spricht (blau).
  Taskleiste: Mikrofon grau = aus, grün = an, blau = jemand spricht, rot = du sendest. Headset empfohlen (sonst
  Echo). Windows nimmt das Standard-Kommunikationsmikrofon; beim ersten Mal die Firewall im Fenster freigeben.
  Der Sprechfunk bleibt nach einem Neustart an, wenn er vorher an war.
  Leise Mikrofone (z. B. Laptop) werden beim Senden automatisch lauter gemacht. Spricht man, steht in der Liste
  bei jedem „hört dich ✓“ – oder „hört dich nicht“: dann kommt dort nichts an; meist muss diese Box die Firewall
  im Funk-Fenster freigeben oder den Funk einschalten.
- Fernsteuern zum Helfen (über „Freunde schauen zu“): Im Zuschau-Fenster beim Freund auf „🎮 Fernsteuern anfragen“.
  Beim Spieler erscheint „X möchte deine Box fernsteuern – Erlauben?“. Nur nach „Erlauben“ kann der Helfer ins
  Bild klicken und Tasten im laufenden Spiel drücken (Tastatur, keine Maus). Windows: Tasten kommen nur an, wenn das
  Spielfenster vorn ist – andere Programme am PC bleiben unberührt. Pi: über wtype (kommt per Update). Oben steht
  die grüne Leiste „X steuert mit – Beenden“; nach 30 Minuten endet es von selbst.
  Eine Dave Box auf dem Pi lässt sich von der Windows-App aus auch ganz fernsteuern (Einstellungen → Fernsteuern,
  Bestätigung „Diesen PC zulassen?“ am Pi) – die Suche findet jetzt auch Boxen im Freunde-Netz.
- Taskleiste wie bei Windows: Unten steht alles, was offen ist – jedes Fenster, „DOS-Musik“ (solange der Player offen
  ist oder Musik läuft) und das laufende/pausierte Spiel. Antippen holt es nach vorne, das ✕ daneben beendet es
  (Fenster schließen, Musik aus, Spiel beenden nach Rückfrage).
- Einstellungen: Lautstärke (auch „leise Musik im Menü“ und Musik-Auswahl), Bildschirm (Drehung, Touch kalibrieren), Röhren-Look
  (scharf / Röhre / kräftig, Monitor-Gehäuse), WLAN, Bluetooth (Gamepads, Kopfhörer), Freunde-Netz (übers
  Internet mit Freunden spielen), Fernwartung (SSH), Cover suchen (für alle Spiele), Sprache (Deutsch/Englisch),
  Updates, KI-Helfer (Claude, ChatGPT oder Gemini anmelden), Über Dave Box, Ersteinrichtung wiederholen.
  In der Windows-App fehlen Bildschirm, WLAN, Bluetooth, Fernwartung und Ersteinrichtung – das regelt Windows.
  (Updates gibt es dort über den Knopf „Updates“ unten im Dave-Menü.)
- Nur in der Windows-App: im Dave-Menü „Dave Box fernsteuern“ (Pi im Heimnetz einmal mit dem PC koppeln) und
  „Dave Box auf SD-Karte schreiben“ (eigener SD-Karten-Schreiber für den Raspberry Pi, siehe unten) und
  „Dave OS auf SD-Karte“ (derselbe Schreiber für den Miyoo Mini Plus).

## Bedienung

- Maus, Touch, Tastatur oder Gamepad (Xbox, PlayStation, 8BitDo).
  Gamepad auf dem Schreibtisch: Steuerkreuz wählen, A = Info/OK, B = zurück, Start = Spiel starten,
  Select = Dave-Menü, Y = Info, X = Bildschirmtastatur für das Textfeld, LB/RB = blättern.
  Tastatur: Pfeile, Enter, Esc, Bild auf/ab, F1 = Menü, i = Info.
- Bildschirmtastatur: geht von selbst auf, wenn man mit Gamepad oder Finger in ein Textfeld geht.
  A tippen, B löschen, X Leerzeichen, Y groß/klein, LB/RB Schreibmarke, Start fertig, Select schließen.
- Im Spiel: Pause & Handbuch mit Pause-Taste oder F11 (Gamepad Select + Y oder Home-Knopf); dort auch
  Weiterspielen und Beenden. Bildschirmtastatur fürs Spiel: Gamepad Select + X. Notausgang, wenn ein Spiel hängt:
  F12 zwei Sekunden halten (Gamepad Select + Start). In Maus-Spielen: linker Stick = Mauszeiger, A = Klick,
  B = Rechtsklick. ScummVM-Menü (Speichern, Laden): Strg + F5.
- Diablo und Hellfire (Windows-95-Spiele) laufen mit DevilutionX, nicht in DOSBox: einfach die Original-CD
  (Abbild) oder den Spielordner hinzufügen – die Box erkennt DIABDAT.MPQ bzw. hellfire.mpq + hf*.mpq, kopiert
  nur diese Dateien und spielt ohne Installation auf Deutsch. Diablo + Hellfire zusammen werden zwei Kacheln.
  Hellfire allein braucht ein schon vorhandenes Diablo. Ein Sprachpaket de.mpq (z. B. deutsche Sprachausgabe
  aus einem German Patch) wird mit übernommen. Menü im Spiel: Esc. Mehrspieler nur im Spiel selbst, nicht
  über die LAN-Party der Box. Unter Windows lädt die Box DevilutionX beim ersten Diablo von GitHub.
- CD/Diskette wechseln: Strg + F4 oder unten auf das CD-/Disketten-Symbol tippen und die Nummer wählen.

## Spiele hinzufügen

- Vom USB-Stick: Stick einstecken (die Box fragt „Öffnen?“), Datei oder Ordner wählen (ZIP, Ordner, ISO/CUE/BIN,
  Disketten-Abbilder). Die Box prüft alles und schlägt Name, Art, Start- und Setup-Programm vor; „🤖 KI fragen“
  erklärt, was zu tun ist. Muss installiert werden, startet das Installationsprogramm – danach sagt man in
  „Bearbeiten“, womit das Spiel startet. „KI installiert für mich“ bedient den Installer selbst.
- Aus dem Internet: Dave-Menü → Spiele aus dem Internet, links die Quelle wählen, suchen, „Laden & hinzufügen“.
  Downloads laufen im Hintergrund als Kachel mit Balken weiter, auch nach einem Neustart. Kopien von
  Originalspielen ohne eigene Lizenz zu laden ist illegal – Freeware/Shareware ist erlaubt.
- Reiter „Dave Box“ (ganz oben bei Spiele aus dem Internet): Spiele und Demos, die Dave selbst für die Dave Box
  gemacht hat, z. B. „Merles Winterflitzer“ (Wintermärchen-Spiel für Kinder). Zeigt gleich alle, völlig legal,
  lädt immer die neueste Fassung von GitHub. Die Liste holt die Box selbst aus dem Netz – neue Spiele erscheinen
  ohne App-Update. Diese Downloads bringen Front-Cover, Rückseite, Beschreibung, Bildschirmfotos, Anleitung und
  ggf. Lösung mit; die Box legt sie beim Hinzufügen automatisch ab (Kachel in der Gruppe „Dave Box“, Info-Fenster,
  Handbücher). Im Netz wird für diese Spiele kein Cover gesucht.
- Favoriten im Internet-Fenster: Suchwort eintippen und den Stern ☆ neben „Suchen“ drücken – die Suche
  (Wort + Quelle) steht dann links unter „★ Favoriten“ (unter Demoszene/Überall suchen). Anklicken sucht sofort
  wieder; ✖ rechts am Eintrag oder nochmal ★ drücken nimmt sie heraus. Bleibt auch nach einem Neustart.
- Ein Spiel mit „HALB FERTIG“ ist noch nicht fertig installiert: antippen → Bearbeiten → Startprogramm wählen
  oder „Nochmal installieren“.

- Name und Cover: Die Box berichtigt einen falsch geschriebenen Namen beim Hinzufügen selbst zum Originaltitel
  (deutscher Titel, wenn es einen gibt) und sucht das echte Front-Cover. Passt etwas nicht: Bearbeiten → Name
  ändern bzw. „Cover suchen“. Einen selbst geänderten Namen lässt die Box danach in Ruhe.
  Spiele ohne Cover sucht die Box nach einem Update, das die Cover-Suche verbessert, beim Start von selbst noch einmal.

- Komplettlösungen: Zu jedem Adventure (Art „Abenteuer“ oder ScummVM-Spiel) holt die Box nach dem Hinzufügen von
  selbst eine Komplettlösung – zuerst deutsch von adventures-kompakt.de oder bigell.de (alte Word-Lösungen, die Box wandelt sie in eine lesbare Seite um), sonst Lösungshefte/Hint Books von
  Archive.org (in der Sprache der Box, sonst englisch). Für schon vorhandene Adventures holt sie das beim Start im
  Hintergrund nach; findet sie nichts, sucht sie nach 30 Tagen noch einmal. Die Lösung steht beim Handbuch des
  Spiels als „Komplettlösung (Deutsch) – …“ – auch im Spiel über Pause & Handbuch (Pause-Taste oder F11).
  Gibt es nur eine englische Lösung (Text/HTML), übersetzt die Box sie selbst ins Deutsche – zuerst mit dem
  kostenlosen Offline-Übersetzer (den KI-Helfer nur, wenn der fehlt – der kostet Geld) – und legt sie als „Komplettlösung (Deutsch, übersetzt) – …“
  vor das englische Original. Ohne KI bleibt es erst englisch; die Box versucht es beim nächsten Start wieder.
  Gescannte PDF-Hefte kann sie nicht übersetzen.
  Nicht für jedes Spiel gibt es eine; dann ehrlich sagen und gern selbst mit Tipps helfen, ohne gleich alles zu
  verraten.

## Spiele weitergeben

- An eine andere Dave Box schicken (Pi oder Windows-App, in jede Richtung, im selben Heimnetz oder im Freunde-Netz):
  Rechtsklick auf das Spiel → „An andere Dave Box schicken“ → Box in der Liste wählen. Auf der anderen Box erscheint
  „… möchte dir … schicken“ mit Annehmen/Ablehnen. Erst beim Annehmen wird übertragen – alles 1:1 (Laufwerk C:,
  CDs, Disketten, Spielstände, Handbücher, Cover). Gibt es das Spiel dort schon, fragt die Box vorher, ob es ersetzt
  werden soll (Spielstände, die nur dort liegen, gehen dann verloren). Der Absender sieht „wartet auf Antwort“,
  „wird geholt … %“, „angekommen“ oder „abgelehnt“ und kann ein Angebot zurückziehen. Ein Angebot gilt eine Stunde.
  Windows-3.11-Spiele lassen sich noch nicht schicken.
- Findet sie keine Box: beide müssen an sein und im selben WLAN/Netz. In der Windows-App einmal die Firewall
  freigeben (Knopf im Schicken- bzw. LAN-Party-Fenster, Windows fragt nach Admin-Rechten – das bestätigt der Nutzer).
- Auf Dave Box übertragen (nur Windows-App): schickt ein Spiel direkt auf den gekoppelten Pi, ohne Rückfrage dort.
- LAN-Party: Fehlt einem Mitspieler das Spiel (oder hat er eine andere Fassung), holt seine Box es sich beim Gastgeber.
- Freunde-Netz (übers Internet, Einstellungen → Freunde-Netz): Technik ist ZeroTier. Der Pi installiert ZeroTier
  mit einem Update selbst (offizielle ZeroTier-Paketquelle); fehlt es noch, im Fenster „Freunde-Netz“ auf
  „Jetzt installieren“ klicken. In der Windows-App lädt „Jetzt installieren“ ZeroTier One und öffnet den Installer. Einer legt auf
  my.zerotier.com ein Netz an, alle tragen die 16-stellige Netz-ID in der Dave Box ein, der Ersteller setzt dort bei
  jeder Box den Haken „Auth“. Danach finden sich die Boxen in der LAN-Party wie zu Hause.
  Windows-App: Ist ZeroTier One installiert, darf die Box es aber noch nicht steuern (Meldung „Schlüssel fehlt“ / „darf ZeroTier noch
  nicht steuern“), einmal „Freischalten“ klicken und die Windows-Abfrage nach Administratorrechten bestätigen.

## Raspberry Pi einrichten (SD-Karte)

- In der Windows-App: Dave-Menü → „Dave Box auf SD-Karte schreiben“ (auch im Startmenü). Der Schreiber lädt das
  neueste Dave-Box-Image (oder nimmt eine Datei), zeigt nur SD-Karten und USB-Sticks (nie die Festplatte), schreibt,
  prüft und kann WLAN gleich mit eintragen. Windows fragt beim Start nach Admin-Rechten – das bestätigt der Nutzer.
  Danach die Karte in den Pi stecken; beim ersten Start führt der Einrichtungs-Assistent durch den Rest.

## Dave OS auf SD-Karte schreiben (Miyoo Mini Plus)

- In der Windows-App: Dave-Menü → „Dave OS auf SD-Karte“ (im Startmenü „Dave OS auf SD-Karte schreiben
  (Miyoo Mini Plus)“). Es ist derselbe SD-Karten-Schreiber wie für den Pi; oben steht dann „Miyoo Mini Plus“
  gewählt (umschaltbar zwischen „Raspberry Pi“ und „Miyoo Mini Plus“). Windows fragt nach Admin-Rechten.
- Ablauf: neuestes Dave-OS-Paket (DaveOS-Miyoo.zip) laden oder eine Datei wählen → SD-Karte wählen (nur
  SD-Karten/USB-Sticks, nie die Festplatte) → auf Wunsch WLAN-Name und Passwort → Sicherheitsfrage → die Karte
  wird gelöscht, als FAT32 formatiert (Name DAVEOS, 32-KB-Cluster), Dave OS draufkopiert und jede Datei geprüft.
- Kartengröße: bis 128 GB wird die ganze Karte genutzt, auf größeren Karten nur eine 128-GB-Partition (der Rest
  bleibt frei), weil der Miyoo mit sehr großen Karten Probleme haben kann. Mindestens 1 GB.
- Das WLAN übernimmt Dave OS beim ersten Start (ins Gerät gespeichert); sonst später in den Einstellungen am Miyoo.
- Die frische Karte hat noch keine Spiele. Dann Karte in den Miyoo, einschalten – Dave OS startet von selbst.
- Klappt es nicht: Karte neu einstecken, anderen Kartenleser oder andere Karte probieren. Das Protokoll liegt in
  %TEMP%\davebox-flasher.log.

## Dave OS auf dem Miyoo Mini Plus (Handheld, in Arbeit)

- Die Dave Box gibt es auch als „Dave OS“ für den Handheld Miyoo Mini Plus. Noch im Aufbau und nicht
  veröffentlicht; derzeit läuft sie dort als App unter Onion (Apps → Dave Box).
- Bedienung mit den Tasten: Steuerkreuz wählen, A öffnen, B zurück, Select = Dave-Menü.
- DOS-Spiele laufen in DOSBox 0.74 (nicht Staging). Im Spiel sind die Tasten eine Tastatur:
  A = Leertaste, B = Strg, X = Umschalt, Y = Alt, Start = Enter, Menü = Esc, L/R = e/t, L2 = Tab, R2 = Rücktaste.
  Select + Start zusammen beendet das Spiel. Lautstärketasten gehen auch im Spiel.
- Hintergrundmusik: Auf dem Schreibtisch läuft das Retro-Internetradio (SLAY Radio, Nectarine, Rainwave
  Chiptune; die Sender CVGM und Kohina gehen dort nicht). Eingebaute Chiptune-Musik gibt es auf dem Miyoo noch nicht.
  Musik an/aus und Lautstärke wie in den Dave-Box-Einstellungen; im Spiel ist sie aus.
  Unten in der Leiste läuft wie am PC der Lauftext mit Sender und gerade gespieltem Stück.
- Maus-Spiele (z. B. Warcraft II, Dune II, Lemmings): Das Steuerkreuz bewegt den Mauszeiger (erst langsam, nach
  einer Sekunde schneller), A = linke, B = rechte Maustaste. Select + L schaltet zwischen Maus und Pfeiltasten um.
- CD-Spiele (auf allen Dave Boxen gleich: PC, Pi und Miyoo): Vor dem Start fährt ein beiges 90er-CD-Laufwerk die
  Schublade aus, die CD mit dem Cover wird hineingelegt, die Schublade fährt zu (mit echten Laufwerksgeräuschen);
  nach dem Spiel wird sie ausgeworfen. Auch beim CD-Wechsel im Spiel.
- Ersteinrichtung: Man meldet sich mit seinem eigenen Namen an (Schritt „Name“, nach der Sprache). So begrüßt einen
  die Box, und so sehen einen Freunde im Netz (LAN-Party, Nachrichten). Ändern: Einstellungen → Dein Name
  (Miyoo) bzw. Einstellungen → „Dein Name“ (PC, Pi, Windows-App).
- Miyoo-Ersteinrichtung: Sprache (Deutsch/English) → Name (Bildschirmtastatur: Steuerkreuz, A tippt, B löscht,
  X groß/klein, Y Leerzeichen, Start fertig) → WLAN (Netz suchen, Kennwort eintippen; „Ohne WLAN weiter“ geht auch)
  → Tastenübersicht. Dave-Menü → Einstellungen: Sprache, Dein Name, WLAN, Ersteinrichtung wiederholen.
  „Ausschalten“ fragt jetzt erst nach (Ja/Nein).
- Duke Nukem 3D läuft auf allen Dave Boxen mit EDuke32 (Nachbau der Build-Engine) statt in DOSBox – deutlich
  flüssiger, auch auf dem Miyoo. Egal, wie es installiert wurde: Liegt im Spiel eine DUKE3D.GRP, nimmt die Box
  EDuke32. Einstellungen und Spielstände liegen je Spiel unter spielstaende/<spiel>/eduke32. Miyoo-Tasten: Steuerkreuz
  laufen/drehen, Y schießen, B springen, A ducken, X öffnen, L/R seitwärts, R2 Tritt, L2 letzte Waffe,
  Select + links/rechts Waffe wechseln, Select + L Karte, Select + Start beenden. Setup (SETUP.EXE) läuft weiter in DOSBox.
- Diablo läuft auf dem Miyoo mit der offiziellen Miyoo-Mini-Fassung von DevilutionX (wie am PC/Pi). Tasten:
  Steuerkreuz laufen, A angreifen/sprechen/aufheben, B Zauber wählen bzw. zurück, X Gegenstände aufheben,
  Türen und Truhen öffnen, Y Zauber wirken, L Heiltrank, R Manatrank, L2 Charakter, R2 Inventar, Menü = Spielmenü.
  Beenden: im Spielmenü oder Select + Start. Shareware ist dabei; für die Vollversion DIABDAT.MPQ der Original-CD.
- ScummVM-Spiele (z. B. Baphomets Fluch) laufen auf dem Miyoo mit der offiziellen Miyoo-Fassung von ScummVM 2.9:
  Steuerkreuz = Mauszeiger, A = linke, B = rechte Maustaste, Menü-Taste = ScummVM-Menü (dort „Beenden“).
- Bildschirmtastatur (Miyoo, in jedem DOS-Spiel): Select + R blendet sie ein/aus. Steuerkreuz wählt, A tippt,
  B löscht, X = Großbuchstaben, Start = Enter, „OK“ schließt. Deutsches Layout mit ä/ö/ü/ß – z. B. für
  Spielstand-Namen.
- Warcraft II: Das Intro kommt nur beim ersten Start (WAR2.INI intro=0); jederzeit über Hauptmenü
  „Einführung wiederholen“.
- Leistung: Während eines Spiels läuft der Miyoo übertaktet mit 1,6 GHz (sonst 1,2 GHz), danach wieder normal.
  SVGA-Spiele wie Warcraft II lassen jedes zweite Bild aus.
- Spiele mit dem DOS-Extender DOS/4GW (z. B. Warcraft II) startet Dave OS auf dem Miyoo über DOS/32A, einen freien
  Ersatz: Mit DOS/4GW war DOSBox dort nur ein Drittel so schnell. „This product uses DOS/32 Advanced DOS Extender technology.“
- Bekannt: Sound-Blaster-Geräusche kratzen leicht (der Prozessor ist knapp); die Musik ist sauber.
  Noch nicht auf dem Miyoo: KI installiert für mich, Röhren-Effekt, MIDI-Musik, Sprechfunk (kein Mikrofon), Zuschauen.
- LAN-Party auf dem Miyoo (Dave-Menü → LAN-Party): wie am PC über IPX im WLAN. Die Liste zeigt offene Spiele anderer
  Dave Boxen (A: mitspielen; fehlt das Spiel, holt der Miyoo es vom Gastgeber; bei anderer Fassung fragt er nach),
  „Selbst ein Spiel eröffnen …“ startet ein eigenes DOS-Spiel als Gastgeber. Im Spiel „Mehrspieler → IPX/Netzwerk“ wählen.
- Pause im DOS-Spiel (Miyoo): Select + Menü oder Select + Y. Darin: Weiterspielen, Handbuch (Seiten blättern mit L/R,
  A = Lupe), Bildschirmtastatur, Steuerkreuz als Maus oder Pfeiltasten, Nächste CD/Diskette, Spiel beenden.
- Spiel-Infofenster (Miyoo): ▶ Spielen, Handbuch, „Mehr …“ (Technik, Setup, Umbenennen, Neues Cover, Entfernen),
  Y = Technik. Oben steht, wann zuletzt gespielt und wie lange insgesamt.
- Spiel hinzufügen (Miyoo): Dave-Menü → Spiel hinzufügen oder die Kachel „+“. Quellen: Downloads, „Spiele aus dem
  Internet“ (Freeware, Shareware, Demos, Archive.org-Suche) und der Ordner „Eingang“ auf der SD-Karte (Dateien per
  Kartenleser dort hineinlegen). Danach schlägt die Box Name, Art und Startprogramm vor, wie am PC.
- DOS-Musik auf dem Miyoo ist derselbe Player wie am PC: links Quellen (Zophar, Archive, Spiele, Eigene), Suche und
  Alben, rechts Cover, Titel, ⏮ ▶/‖ ⏭, Spulleiste mit Zeit, Visualisierung und Titelliste. Tasten: Steuerkreuz
  bewegt, A wählt/spielt, Start = Abspielen/Pause, L/R = Quelle, L2/R2 = Titel zurück/vor, X = Suchen,
  Y = Visualisierung wählen, Select = Vollbild (dort ◀ ▶ andere Ansicht), Menü = Stopp, B = Fenster zu (die Musik
  läuft weiter, unten im Lauftext). Auf der Spulleiste springen ◀ ▶ 10 Sekunden. Alle Visualisierungen wie am PC.
  Eigene Musik: MP3- oder WAV-Dateien nach DaveOS/daten/musik (Unterordner = Alben; OGG/FLAC spielt der Miyoo
  nicht und überspringt sie). Startet ein Spiel, hört die Musik auf.
- Dave-Menü auf dem Miyoo: Demoszene (berühmte PC-Demos holen und ansehen), DOS-Musik (s. o.), Nachrichten an Freunde (wenn beide Boxen an sind),
  KI-Assistent (nur, wenn an der großen Box eine KI eingerichtet oder geteilt ist), Einstellungen (Ton & Musik mit
  Musik-Lautstärke, Sender und Geräusch-Lautstärke; Sprache; Dein Name; WLAN; Nach Updates suchen;
  Ersteinrichtung; Neu starten), Über (Version, Spiele, freier Platz, WLAN/IP).
- Hört ein Spiel auf dem Miyoo gleich nach dem Start auf, erklärt die Box wie am PC, was los war, und bietet
  „Setup starten“, „Langsamer starten“ oder „Mit Speicher-Trick starten“ an; dazu den letzten DOS-Bildschirm.

## Wo was liegt

- Jedes DOS-Spiel hat seine eigene Festplatte C: (Ordner auf der Box: Daten/laufwerke/<id>). Darin der
  Spielordner (z. B. C:\DOOM). Erweiterungen liegen im Ordner ihres Hauptspiels.
- CD-Abbilder liegen unter Daten/cd, Handbücher unter Daten/handbuecher/<id>, ScummVM-Spiele unter Daten/scummvm,
  Diablo-Spieldaten unter Daten/devilutionx (Spielstände: Daten/spielstaende/<id>).
- Spielstände liegen auf dem C: des Spiels und bleiben beim CD-Ersetzen erhalten. „Entfernen“ nimmt das Spiel
  nur aus der Liste – die Dateien (und Spielstände) bleiben, außer man hakt „auch alle Dateien löschen“ an.

## Bearbeiten eines Spiels

Name, Art, Jahr, Startprogramm, Setup-Programm, Tempo (Pentium … XT; langsamer für zu schnelle Spiele),
Speicher-Trick (LOADFIX), Gamepad-Belegung, CDs/Disketten, „💿 CD austauschen …“ (andere Fassung vom USB-Stick),
„Nochmal installieren“, Cover suchen. Änderungen erst mit „Speichern“ übernehmen.

## Wenn etwas nicht klappt

- Spiel bricht gleich ab: Die Box zeigt den letzten DOS-Bildschirm und einen Rat („Mit gebremstem Tempo starten“,
  „LOADFIX“, „Setup starten“). Meist hilft: im Setup des Spiels Sound Blaster 16 (Port 220, IRQ 5, DMA 1,
  High-DMA 5) und General MIDI/MPU-401 (330) wählen; Tempo in Bearbeiten senken.
- Spiel friert ein (Bild steht, z.B. Lemmings gleich nach der Auswahl am Anfang) und läuft nur kurz weiter,
  wenn man Alt+Esc/Alt+Tab drückt oder das Fenster wechselt: Das Spiel ist für den schnellen PC zu schnell
  eingestellt. Lösung: in „Bearbeiten“ das Tempo senken (Pentium → 486er → 386er) – oder den KI-Assistenten
  bitten, das Spiel langsamer zu stellen. Die Box kennt rund 80 DOS-Spiele, die bei voller Geschwindigkeit zu schnell
  laufen oder hängen (z.B. Lemmings, Wing Commander 1/2, Prince of Persia, Ultima IV–VII, Space Quest IV,
  Jazz Jackrabbit), und startet sie automatisch im passenden Tempo; Spiele von vor 1989 starten
  vorsichtshalber als 386er. Tempo-Stufen in Bearbeiten: Pentium (schnell), 486er, 386er, 286er,
  Sehr langsam, XT (ganz alt, für Alley Cat & Co.). Wer selbst ein Tempo wählt, behält es. Ob das Spiel
  „installiert“ oder nur kopiert wurde, spielt dafür keine Rolle.
- Spiel fragt nach der CD: CD-Symbol unten antippen bzw. Strg + F4; fehlt die CD ganz, unter Bearbeiten prüfen,
  ob sie dazugehört. Fehlen Musikspuren: bessere Fassung aus „Spiele aus dem Internet“ laden – die Box fragt
  „CD ersetzen?“.
- Kein Ton: Lautstärke unten prüfen; über HDMI kommt der Ton aus dem Fernseher/Monitor; Bluetooth-Kopfhörer
  unter Einstellungen → Bluetooth verbinden.
- Gamepad reagiert nicht: Kabel neu einstecken oder unter Einstellungen → Bluetooth koppeln (Gamepad in den
  Kopplungsmodus bringen).
- Kein Internet / Download hängt: Einstellungen → WLAN prüfen (Netz wählen, Kennwort tippt der Nutzer selbst).
  Downloads setzen nach Verbindungsabbruch selbst fort; bei einem Fehler zeigt die Download-Kachel, was los ist.
- Touch trifft daneben: Einstellungen → Bildschirm → Touch kalibrieren. Bild gedreht: dort die Drehung wählen.
- Spiel hängt: Notausgang F12 zwei Sekunden (Select + Start).
- Nach Updates suchen: Dave-Menü → Knopf „Updates“ (unten, neben „Über“; mit Punkt, wenn eins da ist). Das Fenster
  sieht sofort bei GitHub nach, „Nochmal nachsehen“ fragt erneut, „Jetzt aktualisieren“ spielt es gleich ein –
  auf dem Pi und in der Windows-App.
- Version und Updates: Dave-Menü → „Über“ (unten links) zeigt den installierten Stand (Datum und Kennung) und ob es die
  neueste Version ist – auf dem Pi und in der Windows-App. Auf dem Pi zeigt Einstellungen → Updates zusätzlich, was
  neu ist. Updates kommen von selbst, sobald kein Spiel und kein Download läuft; danach startet die Oberfläche neu.
  Die Box sucht nach jedem Start nach Updates (ist das Netz noch nicht da, alle 2 Minuten erneut), danach jede Stunde.
  Während ein Update installiert wird, steht groß „Neues Update wird installiert …“ (nicht ausschalten). Danach
  zeigt ein Fenster „Neues Update installiert!“ kurz, was neu ist; antippen oder eine Taste schließt es.
  Die Liste der Neuigkeiten steht in neuigkeiten.json (bei jedem Update neue Zeilen oben eintragen).
- Läuft nicht: Windows-95/98/XP-Spiele und alles mit DirectX – das ehrlich sagen.

## Die KI selbst

- KI-Helfer werden in Einstellungen → KI-Helfer angemeldet (Claude per Konto oder API-Schlüssel, ChatGPT/Gemini per
  API-Schlüssel). Schlüssel und Kennwörter tippt immer der Nutzer selbst ein; jede Frage kostet beim Anbieter ein
  wenig Guthaben.
- Der KI-Assistent hilft nur bei der Dave Box, erklärt und bedient die Box über die festen Aktionen, baut aber
  nichts an der Box um.
- Downloads/Updates auf frisch installiertem Windows: Die App bringt eigene Zertifikate mit (certifi zusätzlich
  zu Windows). Früher kam dort „CERTIFICATE_VERIFY_FAILED“; ab jetzt klappt es ohne vorherigen Browser-Besuch.
