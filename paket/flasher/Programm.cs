// Dave-Box-Flasher – Einstieg. Ohne Argumente: Oberflaeche.
//   --log DATEI                  Ausgaben (Kommandozeile) in eine Datei
//   --quelle URL                 andere Release-Liste (GitHub-API-Format), fuer Tests
//   --laden                      neuestes Image herunterladen (Test)
//   --bau                        Bau-Karte: Raspberry Pi OS Lite + Voreinstellungen (Oberflaeche und --schreiben;
//                                dazu --ssh-schluessel DATEI.pub, --sha-entpackt HASH)
//   --ordner ORDNER              Downloads dorthin statt nach Downloads\Dave Box
//   --nur-voreinstellungen       (mit --bau) Image ist schon drauf, nur bootfs-Dateien schreiben
//   --liste                      gefundene SD-Karten ausgeben
//   --schreiben BILD --datei Z   Image in eine Datei schreiben und pruefen (Test ohne Admin)
//   --miyoo                      Oberflaeche mit "Miyoo Mini Plus" (Dave OS) vorgewaehlt
//   --miyoo-paket ZIP --ordner-ziel ORDNER   Dave-OS-Paket in einen Ordner auspacken und pruefen (Test ohne Admin)
//   --miyoo-paket ZIP --datei Z [--groesse BYTES]  nur FAT32 in eine Datei formatieren (Test ohne Admin)
//   --miyoo-paket ZIP --disk N --ja [--wlan NAME]  Karte N formatieren, Dave OS drauf, pruefen
//   --schreiben BILD --disk N --ja [--wlan NAME --wlan-land DE]   ohne Oberflaeche auf Karte N
//                                (nur Karten aus --liste; Passwort wird nicht als Argument genommen,
//                                 sondern aus der Umgebungsvariable DAVEBOX_WLAN_PASSWORT)
using System;
using System.Linq;
using System.Threading;
using System.Windows.Forms;

namespace DaveBoxFlasher
{
    static class Programm
    {
        [System.Runtime.InteropServices.DllImport("kernel32.dll")]
        static extern bool AttachConsole(int pid);

        [STAThread]
        static int Main(string[] args)
        {
            if (args.Length > 0) AttachConsole(-1);   // Ausgabe in die aufrufende Konsole
            string log = Wert(args, "--log");
            if (log != null)
            {
                var w = new System.IO.StreamWriter(log, true, new System.Text.UTF8Encoding(false)) { AutoFlush = true };
                Console.SetOut(w);
            }
            string quelle = Wert(args, "--quelle");
            if (quelle != null) Laden.Quelle = quelle;
            if (Wert(args, "--sprache") == "en") Texte.Sprache = 1;
            if (Wert(args, "--sprache") == "de") Texte.Sprache = 0;
            if (args.Contains("--liste"))
            {
                foreach (var d in Datentraeger.Suchen(new string[0]))
                    Console.WriteLine(d.Nummer + "\t" + d.Bus + "\t" + d.Groesse + "\t" + d.Beschreibung);
                return 0;
            }
            if (Wert(args, "--ordner") != null) Environment.SetEnvironmentVariable("DAVEBOX_FLASHER_ORDNER", Wert(args, "--ordner"));
            if (Wert(args, "--vorschau") != null) { Oberflaeche.Vorschau(Wert(args, "--vorschau")); return 0; }
            if (args.Contains("--bau")) { Oberflaeche.StartBau = true; }
            if (args.Contains("--miyoo")) { Oberflaeche.StartMiyoo = true; Texte.Miyoo = true; }
            if (args.Contains("--laden"))
            {
                var info = Oberflaeche.StartMiyoo ? MiyooQuelle.Neuestes() : Oberflaeche.StartBau ? BauQuelle.Neuestes() : Laden.Neuestes();
                if (info == null) { Console.WriteLine("kein Image veroeffentlicht"); return 1; }
                Console.WriteLine("lade " + info.Name + " (" + info.Groesse + ") nach " + Laden.Ordner);
                var l = new Laden();
                l.Starten(info);
                while (l.Laeuft) { Thread.Sleep(500); Console.WriteLine((l.Pruefen ? "pruefe " : "geladen ") + l.Geladen + " / " + l.Gesamt); }
                Console.WriteLine(l.Fertig ? "FERTIG " + l.Datei + " sha=" + l.ShaSoll : "FEHLER: " + l.Fehler);
                return l.Fertig ? 0 : 1;
            }
            string bild = Wert(args, "--schreiben");
            string paket = Wert(args, "--miyoo-paket");
            if (bild != null || paket != null) return Kommandozeile(args, bild ?? paket);

            Application.EnableVisualStyles();
            Application.SetCompatibleTextRenderingDefault(false);
            Application.Run(new Oberflaeche());
            return 0;
        }

        static string Wert(string[] a, string name)
        {
            int i = Array.IndexOf(a, name);
            return i >= 0 && i + 1 < a.Length ? a[i + 1] : null;
        }

        static int Kommandozeile(string[] args, string bild)
        {
            var sc = new Schreiber { Bild = bild, Sha256Soll = Laden.ShaNeben(bild), Log = m => Console.WriteLine("  " + m) };
            string datei = Wert(args, "--datei"), disk = Wert(args, "--disk");
            bool miyoo = Wert(args, "--miyoo-paket") != null;
            if (miyoo)
            {
                Texte.Miyoo = true;
                sc.MiyooPaket = bild; sc.Bild = null;
                sc.MiyooOrdner = Wert(args, "--ordner-ziel");
                if (Wert(args, "--groesse") != null) sc.DateiGroesse = long.Parse(Wert(args, "--groesse"));
                if (sc.Sha256Soll != null)
                {
                    long f = 0;
                    if (!string.Equals(Laden.DateiSha(bild, ref f), sc.Sha256Soll, StringComparison.OrdinalIgnoreCase)) { Console.WriteLine("Pruefsumme des Pakets falsch"); return 1; }
                    Console.WriteLine("Pruefsumme des Pakets stimmt");
                }
            }
            if (miyoo && sc.MiyooOrdner != null) { }
            else if (datei != null) sc.ZielDatei = datei;
            else if (disk != null)
            {
                int n = int.Parse(disk);
                var karte = Datentraeger.Suchen(new[] { bild, Application.ExecutablePath }).FirstOrDefault(d => d.Nummer == n);
                if (karte == null) { Console.WriteLine("Datentraeger " + n + " ist keine erlaubte SD-Karte (siehe --liste)."); return 2; }
                if (!args.Contains("--ja")) { Console.WriteLine("Ziel: " + karte.Beschreibung + " – zum Schreiben --ja angeben."); return 2; }
                sc.Disk = n;
                Console.WriteLine("Ziel: " + karte.Beschreibung);
            }
            else { Console.WriteLine("--datei oder --disk fehlt"); return 2; }
            if (miyoo)
            {
                sc.WlanName = Wert(args, "--wlan");
                sc.WlanPasswort = Environment.GetEnvironmentVariable("DAVEBOX_WLAN_PASSWORT") ?? "";
            }
            else if (args.Contains("--bau"))
            {
                var b = new BauEinstellungen { WlanName = Wert(args, "--wlan"), Land = Wert(args, "--wlan-land") ?? "DE",
                                               WlanPasswort = Environment.GetEnvironmentVariable("DAVEBOX_WLAN_PASSWORT") ?? "" };
                string k = Wert(args, "--ssh-schluessel") ?? BauEinstellungen.SchluesselFinden();
                if (k == null || !b.SchluesselLaden(k)) { Console.WriteLine("Kein oeffentlicher SSH-Schluessel (--ssh-schluessel DATEI.pub)"); return 2; }
                Console.WriteLine("Bau-Karte, SSH-Schluessel: " + b.SchluesselKurz + " (" + k + ")");
                sc.Bau = b;
                sc.EntpacktSha = Wert(args, "--sha-entpackt");
                sc.NurVoreinstellungen = args.Contains("--nur-voreinstellungen");
            }
            else
            {
                sc.WlanName = Wert(args, "--wlan");
                sc.WlanPasswort = Environment.GetEnvironmentVariable("DAVEBOX_WLAN_PASSWORT") ?? "";
                sc.WlanLand = Wert(args, "--wlan-land") ?? "DE";
            }
            var t = new Thread(sc.Ausfuehren);
            t.Start();
            string letzte = null;
            while (!t.Join(1000))
            {
                long f = sc.Phase == "pruefen" ? sc.Geprueft : sc.Geschrieben;
                string z = sc.Phase + " " + (sc.Gesamt > 0 ? (100 * f / sc.Gesamt) : 0) + "%";
                if (z != letzte) { Console.WriteLine(z + "  " + (int)sc.Uhr.Elapsed.TotalSeconds + "s"); letzte = z; }
            }
            Console.WriteLine(sc.Phase == "fertig" ? "FERTIG in " + sc.Uhr.Elapsed + (sc.WlanErgebnis != null ? " (WLAN: " + sc.WlanErgebnis + ")" : "") : "FEHLER: " + sc.Fehler);
            return sc.Phase == "fertig" ? 0 : 1;
        }
    }
}
