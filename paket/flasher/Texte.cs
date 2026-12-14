// Dave-Box-Flasher – Texte Deutsch/Englisch.
using System;
using System.Collections.Generic;
using System.Globalization;

namespace DaveBoxFlasher
{
    public static class Texte
    {
        public static int Sprache = CultureInfo.CurrentUICulture.TwoLetterISOLanguageName == "de" ? 0 : 1;
        public static CultureInfo Kultur { get { return CultureInfo.GetCultureInfo(Sprache == 0 ? "de-DE" : "en-US"); } }

        static readonly Dictionary<string, string[]> t = new Dictionary<string, string[]>
        {
            { "titel", new[] { "SD-Karten-Schreiber", "SD card writer" } },
            { "fenstertitel", new[] { "Dave Box auf SD-Karte schreiben", "Write Dave Box to an SD card" } },
            { "schritt1", new[] { "Image", "Image" } },
            { "schritt2", new[] { "SD-Karte", "SD card" } },
            { "schritt3", new[] { "Schreiben", "Write" } },
            { "schritt4", new[] { "Fertig", "Done" } },

            // Seite 1
            { "s1_titel", new[] { "Schritt 1: Dave-Box-Image holen", "Step 1: Get the Dave Box image" } },
            { "s1_text", new[] { "Das Image ist das komplette System für den Raspberry Pi 5. Der Flasher lädt die neueste Version aus dem Internet – oder du wählst eine schon geladene Datei (.img.xz oder .img).",
                                 "The image is the complete system for the Raspberry Pi 5. The flasher downloads the latest version – or pick a file you already have (.img.xz or .img)." } },
            { "s1_suche", new[] { "Suche nach dem neuesten Image …", "Looking for the latest image …" } },
            { "s1_neu", new[] { "Neueste Version: {0}  ·  {1}", "Latest version: {0}  ·  {1}" } },
            { "s1_keins", new[] { "Im Internet ist noch kein Dave-Box-Image veröffentlicht. Bitte eine Datei wählen.", "No Dave Box image has been published yet. Please pick a file." } },
            { "s1_offline", new[] { "Keine Verbindung zum Internet ({0}). Du kannst eine schon geladene Datei wählen.", "No internet connection ({0}). You can pick a file you already downloaded." } },
            { "s1_laden", new[] { "Herunterladen", "Download" } },
            { "s1_datei", new[] { "Datei wählen …", "Choose file …" } },
            { "s1_pause", new[] { "Pause", "Pause" } },
            { "s1_weiterladen", new[] { "Weiter laden", "Resume" } },
            { "s1_fortschritt", new[] { "{0} von {1}  ·  {2}/s  ·  noch {3}", "{0} of {1}  ·  {2}/s  ·  {3} left" } },
            { "s1_pruefe", new[] { "Prüfe die Datei …", "Checking the file …" } },
            { "s1_bereit", new[] { "Image bereit: {0}", "Image ready: {0}" } },
            { "s1_geprueft", new[] { "Prüfsumme stimmt", "checksum OK" } },
            { "s1_ungeprueft", new[] { "ohne Prüfsummen-Datei – wird beim Schreiben geprüft", "no checksum file – will be checked while writing" } },
            { "s1_gefunden", new[] { "Schon geladen: {0}", "Already downloaded: {0}" } },
            { "s1_nehmen", new[] { "Diese nehmen", "Use this one" } },
            { "weiter", new[] { "Weiter", "Next" } },
            { "zurueck", new[] { "Zurück", "Back" } },
            { "dateifilter", new[] { "Dave-Box-Image (*.img.xz;*.img)|*.img.xz;*.img;*.xz|Alle Dateien|*.*", "Dave Box image (*.img.xz;*.img)|*.img.xz;*.img;*.xz|All files|*.*" } },

            // Seite 2
            { "s2_titel", new[] { "Schritt 2: SD-Karte wählen", "Step 2: Choose the SD card" } },
            { "s2_text", new[] { "Stecke die SD-Karte in den Kartenleser. Hier erscheinen nur SD-Karten, Kartenleser und USB-Sticks – nie die Festplatten deines PCs.",
                                 "Insert the SD card into the card reader. Only SD cards, card readers and USB sticks show up here – never your PC's hard drives." } },
            { "s2_leer", new[] { "Keine SD-Karte gefunden. Steck sie ein – sie erscheint hier von selbst.", "No SD card found. Insert it – it will show up here by itself." } },
            { "s2_wlan", new[] { "WLAN gleich mitgeben (sonst später am Bildschirm des Pi)", "Set up Wi-Fi now (otherwise later on the Pi's screen)" } },
            { "s2_wlanname", new[] { "WLAN-Name", "Wi-Fi name" } },
            { "s2_passwort", new[] { "Passwort", "Password" } },
            { "s2_land", new[] { "Land", "Country" } },
            { "s2_zeigen", new[] { "zeigen", "show" } },
            { "s2_pw_kurz", new[] { "Das WLAN-Passwort hat mindestens 8 Zeichen.", "The Wi-Fi password has at least 8 characters." } },
            { "s2_pw_lang", new[] { "Das WLAN-Passwort hat höchstens 63 Zeichen.", "The Wi-Fi password has at most 63 characters." } },
            { "s2_pw_leer", new[] { "Ohne Passwort: nur für offene WLANs.", "No password: only for open Wi-Fi networks." } },
            { "s2_schreiben", new[] { "Auf die Karte schreiben", "Write to the card" } },
            { "s2_zu_klein", new[] { "zu klein für das Image", "too small for the image" } },
            { "s2_sicher_titel", new[] { "Alles auf dieser Karte wird gelöscht!", "Everything on this card will be erased!" } },
            { "s2_sicher_kurz", new[] { "Achtung", "Warning" } },
            { "s2_sicher_text", new[] { "Bitte prüfe, ob das wirklich die SD-Karte für den Pi ist:", "Please check that this really is the SD card for the Pi:" } },
            { "s2_sicher_ja", new[] { "Ja, löschen und schreiben", "Yes, erase and write" } },
            { "abbrechen", new[] { "Abbrechen", "Cancel" } },

            // Seite 3
            { "s3_titel", new[] { "Schritt 3: Schreiben und prüfen", "Step 3: Writing and verifying" } },
            { "p_vorbereiten", new[] { "Karte vorbereiten", "Preparing the card" } },
            { "p_schreiben", new[] { "Image schreiben", "Writing the image" } },
            { "p_pruefen", new[] { "Zurücklesen und vergleichen", "Reading back and comparing" } },
            { "p_wlan", new[] { "WLAN eintragen", "Adding Wi-Fi" } },
            { "s3_hinweis", new[] { "Karte bitte nicht herausziehen. Falls Windows fragt, ob es die Karte formatieren soll: „Abbrechen“ klicken!",
                                    "Please don't remove the card. If Windows asks whether to format the card: click “Cancel”!" } },
            { "s3_fortschritt", new[] { "{0} von {1}  ·  {2}/s  ·  noch {3}", "{0} of {1}  ·  {2}/s  ·  {3} left" } },
            { "s3_abbrechen_frage", new[] { "Wirklich abbrechen? Die Karte startet dann nicht, bis sie neu geschrieben ist.", "Really cancel? The card won't boot until it is written again." } },

            // Seite 4
            { "s4_titel", new[] { "Fertig – Karte in den Pi stecken!", "Done – put the card into the Pi!" } },
            { "s4_text", new[] { "Die Karte ist geschrieben und geprüft. Zieh sie heraus und steck sie in den Raspberry Pi. Beim ersten Start richtet sich die Dave Box ein (Bildschirm, Sprache, Netz) – das dauert ein paar Minuten.",
                                 "The card has been written and verified. Remove it and put it into the Raspberry Pi. On first start the Dave Box sets itself up (screen, language, network) – that takes a few minutes." } },
            { "s4_wlan", new[] { "WLAN „{0}“ ist eingetragen – die Dave Box verbindet sich beim ersten Start von selbst.", "Wi-Fi “{0}” is set up – the Dave Box connects by itself on first start." } },
            { "s4_format", new[] { "Fragt Windows, ob die Karte formatiert werden soll: „Abbrechen“ – der Pi braucht genau dieses Format.", "If Windows offers to format the card: “Cancel” – the Pi needs exactly this format." } },
            { "s4_nochmal", new[] { "Noch eine Karte", "Another card" } },
            { "schliessen", new[] { "Schließen", "Close" } },
            { "s4_fehler_titel", new[] { "Das hat leider nicht geklappt", "Sorry, that didn't work" } },
            { "s4_fehler_tipp", new[] { "Tipp: Karte einmal herausziehen und wieder einstecken, anderen Kartenleser probieren oder eine andere Karte nehmen.",
                                        "Tip: remove and re-insert the card, try another card reader or another card." } },
            { "s4_wiederholen", new[] { "Nochmal versuchen", "Try again" } },

            // Fehlermeldungen
            { "abgebrochen", new[] { "Abgebrochen.", "Cancelled." } },
            { "bild_zu_klein", new[] { "Die Datei ist kein vollständiges Image.", "The file is not a complete image." } },
            { "karte_nicht_offen", new[] { "Die Karte lässt sich nicht öffnen (wird sie gerade benutzt?).", "Cannot open the card (is it in use?)." } },
            { "karte_zu_klein", new[] { "Die Karte ist zu klein: das Image braucht {0}, die Karte hat {1}.", "The card is too small: the image needs {0}, the card has {1}." } },
            { "pruefsumme_falsch", new[] { "Die Image-Datei ist beschädigt (Prüfsumme falsch). Bitte neu herunterladen.", "The image file is damaged (wrong checksum). Please download it again." } },
            { "vergleich_falsch", new[] { "Beim Zurücklesen stimmen die Daten nicht – die Karte oder der Kartenleser ist wahrscheinlich defekt.", "The data read back does not match – the card or card reader is probably faulty." } },
            { "schreibfehler", new[] { "Schreibfehler auf der Karte bei {0:N0} Bytes", "Write error on the card at byte {0:N0}" } },
            { "lesefehler", new[] { "Lesefehler auf der Karte bei {0:N0} Bytes", "Read error on the card at byte {0:N0}" } },
            { "wlan_nicht_geschrieben", new[] { "Die Karte ist fertig, aber die WLAN-Datei ließ sich nicht anlegen. Das WLAN kannst du beim ersten Start am Bildschirm einrichten.",
                                                "The card is done, but the Wi-Fi file could not be created. You can set up Wi-Fi on the screen at first start." } },
            { "download_unvollstaendig", new[] { "Download unvollständig.", "Download incomplete." } },
            { "download_pausiert", new[] { "Pausiert – „Weiter laden“ macht da weiter, wo es aufgehört hat.", "Paused – “Resume” continues where it stopped." } },
            { "beenden_frage", new[] { "Die Karte wird gerade geschrieben. Wirklich beenden? Die Karte startet dann nicht.", "The card is being written. Really quit? The card won't boot then." } },
            { "bau_nicht_geschrieben", new[] { "Das System ist auf der Karte, aber die Voreinstellungen (Benutzer, SSH, WLAN) ließen sich nicht auf „bootfs“ schreiben.",
                                               "The system is on the card, but the presets (user, SSH, Wi-Fi) could not be written to “bootfs”." } },
            { "bau_link", new[] { "Bau-Karte (für Entwickler) …", "Build card (for developers) …" } },
            { "bau_normal", new[] { "◀ Zurück zur Dave Box", "◀ Back to Dave Box" } },
            { "bau_s1_titel", new[] { "Bau-Karte: Raspberry Pi OS Lite (64 bit)", "Build card: Raspberry Pi OS Lite (64-bit)" } },
            { "bau_s1_text", new[] { "Für Entwickler: frisches Raspberry Pi OS Lite (Trixie) von raspberrypi.com, voreingestellt wie mit dem Raspberry Pi Imager – Benutzer dave, Hostname davebox, SSH nur mit Schlüssel, WLAN. Danach per SSH einrichten.sh starten.",
                                     "For developers: fresh Raspberry Pi OS Lite (Trixie) from raspberrypi.com, preset like with Raspberry Pi Imager – user dave, hostname davebox, SSH key only, Wi-Fi. Then run einrichten.sh via SSH." } },
            { "bau_suche", new[] { "Suche Raspberry Pi OS Lite …", "Looking for Raspberry Pi OS Lite …" } },
            { "bau_keins", new[] { "Raspberry Pi OS Lite (64 bit, cloud-init) nicht in der Liste gefunden.", "Raspberry Pi OS Lite (64-bit, cloud-init) not found in the list." } },
            { "bau_ssh", new[] { "Benutzer dave · Hostname davebox · SSH-Schlüssel: {0}", "User dave · hostname davebox · SSH key: {0}" } },
            { "bau_ssh_fehlt", new[] { "Kein öffentlicher SSH-Schlüssel gefunden – bitte wählen (.pub).", "No public SSH key found – please choose one (.pub)." } },
            { "bau_schluessel", new[] { "Schlüssel …", "Key …" } },
            { "bau_schluesselfilter", new[] { "Öffentlicher SSH-Schlüssel (*.pub)|*.pub", "Public SSH key (*.pub)|*.pub" } },
            { "bau_wlan", new[] { "WLAN einrichten (sonst LAN-Kabel)", "Set up Wi-Fi (otherwise LAN cable)" } },
            { "bau_s4_titel", new[] { "Bau-Karte fertig!", "Build card ready!" } },
            { "bau_s4_text", new[] { "Raspberry Pi OS Lite ist geschrieben und geprüft, Benutzer dave, Hostname davebox und SSH (nur Schlüssel) sind voreingestellt. Karte in den Pi, 1–2 Minuten warten, dann: ssh dave@davebox.local  und  sudo bash einrichten.sh",
                                     "Raspberry Pi OS Lite has been written and verified, user dave, hostname davebox and SSH (key only) are preset. Put the card into the Pi, wait 1–2 minutes, then: ssh dave@davebox.local  and  sudo bash einrichten.sh" } },
            { "bau_s4_hostkey", new[] { "Hinweis: Der Pi hat danach einen neuen SSH-Hostschlüssel – ssh warnt einmal (ssh-keygen -R <Adresse> löscht den alten).",
                                        "Note: the Pi gets a new SSH host key – ssh warns once (ssh-keygen -R <address> removes the old one)." } },
            { "bau_nur", new[] { "Nur Voreinstellungen", "Presets only" } },
            { "bau_nachholen", new[] { "Voreinstellungen nochmal schreiben", "Write presets again" } },
            { "p_bau", new[] { "Voreinstellungen", "Presets" } },
            { "lizenzen", new[] { "Lizenzen", "Licenses" } },

            // Miyoo Mini Plus (Dave OS): ersetzen die Pi-Texte, wenn oben „Miyoo Mini Plus“ gewaehlt ist
            { "geraet_pi", new[] { "Raspberry Pi", "Raspberry Pi" } },
            { "geraet_miyoo", new[] { "Miyoo Mini Plus", "Miyoo Mini Plus" } },
            { "fenstertitel_m", new[] { "Dave OS auf SD-Karte schreiben", "Write Dave OS to an SD card" } },
            { "schritt1_m", new[] { "Paket", "Package" } },
            { "s1_titel_m", new[] { "Schritt 1: Dave-OS-Paket holen", "Step 1: Get the Dave OS package" } },
            { "s1_text_m", new[] { "Dave OS ist die Dave Box für den Miyoo Mini Plus. Der Flasher lädt das neueste Paket aus dem Internet – oder du wählst eine schon geladene Datei (DaveOS-Miyoo….zip).",
                                   "Dave OS is the Dave Box for the Miyoo Mini Plus. The flasher downloads the latest package – or pick a file you already have (DaveOS-Miyoo….zip)." } },
            { "s1_suche_m", new[] { "Suche nach dem neuesten Dave-OS-Paket …", "Looking for the latest Dave OS package …" } },
            { "s1_keins_m", new[] { "Im Internet ist noch kein Dave-OS-Paket veröffentlicht. Bitte eine Datei wählen.", "No Dave OS package has been published yet. Please pick a file." } },
            { "s1_bereit_m", new[] { "Paket bereit: {0}", "Package ready: {0}" } },
            { "s1_ungeprueft_m", new[] { "ohne Prüfsummen-Datei – jede Datei wird beim Auspacken geprüft", "no checksum file – every file is checked while unpacking" } },
            { "dateifilter_m", new[] { "Dave-OS-Paket (*.zip)|*.zip|Alle Dateien|*.*", "Dave OS package (*.zip)|*.zip|All files|*.*" } },
            { "s2_wlan_m", new[] { "WLAN gleich mitgeben (sonst später in den Einstellungen am Miyoo)", "Set up Wi-Fi now (otherwise later in the settings on the Miyoo)" } },
            { "s2_zu_klein_m", new[] { "zu klein für Dave OS", "too small for Dave OS" } },
            { "s2_sicher_text_m", new[] { "Bitte prüfe, ob das wirklich die SD-Karte für den Miyoo ist:", "Please check that this really is the SD card for the Miyoo:" } },
            { "s2_sicher_ja_m", new[] { "Ja, löschen und Dave OS drauf", "Yes, erase and install Dave OS" } },
            { "s3_titel_m", new[] { "Schritt 3: Formatieren, kopieren, prüfen", "Step 3: Formatting, copying, verifying" } },
            { "p_vorbereiten_m", new[] { "Formatieren (FAT32)", "Formatting (FAT32)" } },
            { "p_schreiben_m", new[] { "Dateien kopieren", "Copying files" } },
            { "p_pruefen_m", new[] { "Prüfen", "Verifying" } },
            { "s3_hinweis_m", new[] { "Karte bitte nicht herausziehen, bis „Fertig“ erscheint.", "Please don't remove the card until “Done” appears." } },
            { "s3_abbrechen_frage_m", new[] { "Wirklich abbrechen? Dave OS startet dann nicht, bis die Karte neu geschrieben ist.", "Really cancel? Dave OS won't start until the card is written again." } },
            { "s4_titel_m", new[] { "Fertig – Karte in den Miyoo!", "Done – card into the Miyoo!" } },
            { "s4_text_m", new[] { "Dave OS ist auf der Karte und geprüft. Karte auswerfen, in den Miyoo Mini Plus stecken und einschalten – Dave OS startet von selbst. Spiele kommen später über die Dave Box auf dem PC oder den Ordner „Eingang“ auf der Karte dazu.",
                                   "Dave OS is on the card and verified. Eject the card, put it into the Miyoo Mini Plus and switch it on – Dave OS starts by itself. Games come later via the Dave Box on the PC or the “Eingang” folder on the card." } },
            { "s4_wlan_m", new[] { "WLAN „{0}“ ist eingetragen – der Miyoo verbindet sich beim ersten Start von selbst.", "Wi-Fi “{0}” is set up – the Miyoo connects by itself on first start." } },
            { "s4_format_m", new[] { "Tipp: Die Karte ist ganz normal FAT32 – du kannst sie am PC öffnen.", "Tip: the card is plain FAT32 – you can open it on the PC." } },
            { "miyoo_kein_paket", new[] { "Die Datei ist kein Dave-OS-Paket (es fehlt .tmp_update/updater).", "The file is not a Dave OS package (.tmp_update/updater is missing)." } },
            { "miyoo_zu_klein", new[] { "Die Karte ist zu klein für FAT32 (mindestens 1 GB).", "The card is too small for FAT32 (at least 1 GB)." } },
            { "miyoo_kein_laufwerk", new[] { "Die Karte ist formatiert, aber Windows bindet sie nicht ein. Karte einmal herausziehen, wieder einstecken und nochmal versuchen.",
                                             "The card is formatted, but Windows does not mount it. Remove and re-insert the card, then try again." } },
            { "miyoo_wlan_nicht", new[] { "Dave OS ist auf der Karte, aber die WLAN-Datei ließ sich nicht anlegen. Das WLAN kannst du am Miyoo in den Einstellungen einrichten.",
                                          "Dave OS is on the card, but the Wi-Fi file could not be created. You can set up Wi-Fi on the Miyoo in the settings." } },
        };

        /// <summary>Miyoo Mini Plus gewaehlt: Texte mit Endung "_m" ersetzen die fuer den Pi.</summary>
        public static bool Miyoo;

        public static string T(string schluessel)
        {
            string[] w;
            if (Miyoo && t.TryGetValue(schluessel + "_m", out w)) return w[Sprache];
            return t.TryGetValue(schluessel, out w) ? w[Sprache] : schluessel;
        }

        public static string F(string schluessel, params object[] a) { return string.Format(Kultur, T(schluessel), a); }

        /// <summary>Groesse wie auf der Kartenpackung (1 GB = 1000^3 Bytes).</summary>
        public static string Groesse(long bytes)
        {
            var k = Kultur;
            if (bytes >= 1000L * 1000 * 1000) return (bytes / 1e9).ToString(bytes >= 100e9 ? "0" : "0.0", k) + " GB";
            if (bytes >= 1000L * 1000) return (bytes / 1e6).ToString("0", k) + " MB";
            return (bytes / 1e3).ToString("0", k) + " KB";
        }

        public static string Dauer(double sekunden)
        {
            if (double.IsNaN(sekunden) || double.IsInfinity(sekunden) || sekunden < 0) return "…";
            if (sekunden < 60) return Sprache == 0 ? "< 1 Min." : "< 1 min";
            int m = (int)Math.Ceiling(sekunden / 60);
            if (m < 60) return m + (Sprache == 0 ? " Min." : " min");
            return (m / 60) + ":" + (m % 60).ToString("00") + " h";
        }

        /// <summary>WLAN-Laender (Code, Name DE, Name EN)</summary>
        public static readonly string[][] Laender =
        {
            new[] { "DE", "Deutschland", "Germany" }, new[] { "AT", "Österreich", "Austria" }, new[] { "CH", "Schweiz", "Switzerland" },
            new[] { "LU", "Luxemburg", "Luxembourg" }, new[] { "NL", "Niederlande", "Netherlands" }, new[] { "BE", "Belgien", "Belgium" },
            new[] { "FR", "Frankreich", "France" }, new[] { "IT", "Italien", "Italy" }, new[] { "ES", "Spanien", "Spain" },
            new[] { "PL", "Polen", "Poland" }, new[] { "CZ", "Tschechien", "Czechia" }, new[] { "DK", "Dänemark", "Denmark" },
            new[] { "SE", "Schweden", "Sweden" }, new[] { "NO", "Norwegen", "Norway" }, new[] { "FI", "Finnland", "Finland" },
            new[] { "GB", "Großbritannien", "United Kingdom" }, new[] { "IE", "Irland", "Ireland" }, new[] { "US", "USA", "United States" },
            new[] { "CA", "Kanada", "Canada" }, new[] { "AU", "Australien", "Australia" }, new[] { "JP", "Japan", "Japan" },
        };
    }
}
