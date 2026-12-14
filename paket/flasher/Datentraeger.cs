// Dave-Box-Flasher – SD-Karten finden, Image schreiben, zuruecklesen und pruefen.
using System;
using System.Collections.Generic;
using System.ComponentModel;
using System.IO;
using System.Linq;
using System.Management;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using Microsoft.Win32.SafeHandles;

namespace DaveBoxFlasher
{
    public sealed class Datentraeger
    {
        public int Nummer;
        public string Name = "";
        public long Groesse;
        public string Bus = "";          // "SD", "USB", "MMC"
        public bool Wechselmedium;       // Win32_DiskDrive MediaType "Removable Media"
        public List<string> Laufwerke = new List<string>();   // "E: (bootfs)"

        public const long MaxGroesse = 256L * 1000 * 1000 * 1000;   // groessere Platten nie anbieten

        public string Beschreibung
        {
            get
            {
                string lw = Laufwerke.Count > 0 ? "  ·  " + string.Join(", ", Laufwerke) : "";
                return Name + "  ·  " + Texte.Groesse(Groesse) + lw;
            }
        }

        /// <summary>Nur Wechseldatenträger und Kartenleser: Bus USB/SD/MMC, nicht System/Boot, bis 256 GB,
        /// nicht der Datentraeger, auf dem das Image oder das Programm selbst liegt.</summary>
        public static List<Datentraeger> Suchen(IEnumerable<string> geschuetztePfade)
        {
            var liste = new List<Datentraeger>();
            var geschuetzt = new HashSet<int>();
            foreach (var p in geschuetztePfade)
            {
                if (string.IsNullOrEmpty(p)) continue;
                int n = DiskVonPfad(p);
                if (n >= 0) geschuetzt.Add(n);
            }
            var wechsel = new HashSet<int>();
            try
            {
                using (var s = new ManagementObjectSearcher("SELECT Index, MediaType FROM Win32_DiskDrive"))
                    foreach (ManagementObject m in s.Get())
                    {
                        var mt = m["MediaType"] as string ?? "";
                        if (mt.IndexOf("Removable", StringComparison.OrdinalIgnoreCase) >= 0) wechsel.Add(Convert.ToInt32(m["Index"]));
                    }
            }
            catch { }
            var scope = new ManagementScope(@"\\.\root\Microsoft\Windows\Storage");
            using (var s = new ManagementObjectSearcher(scope, new ObjectQuery("SELECT * FROM MSFT_Disk")))
            {
                foreach (ManagementObject m in s.Get())
                {
                    int nr = Convert.ToInt32(m["Number"]);
                    int bus = Convert.ToInt32(m["BusType"]);
                    string busName = bus == 7 ? "USB" : bus == 12 ? "SD" : bus == 13 ? "MMC" : null;
                    if (busName == null) continue;
                    if (Wahr(m["IsSystem"]) || Wahr(m["IsBoot"])) continue;
                    if (geschuetzt.Contains(nr)) continue;
                    long groesse = m["Size"] == null ? 0 : (long)Convert.ToUInt64(m["Size"]);
                    if (groesse <= 0 || groesse > MaxGroesse) continue;
                    if (DiskMitSystem(nr)) continue;
                    var d = new Datentraeger
                    {
                        Nummer = nr,
                        Name = ((m["FriendlyName"] as string) ?? ("Datenträger " + nr)).Trim(),
                        Groesse = groesse,
                        Bus = busName,
                        Wechselmedium = wechsel.Contains(nr) || bus != 7,
                    };
                    d.Laufwerke = LaufwerkeVon(nr);
                    liste.Add(d);
                }
            }
            return liste.OrderBy(d => d.Nummer).ToList();
        }

        static bool Wahr(object o) { return o is bool && (bool)o; }

        /// <summary>Laufwerksbuchstaben (mit Bezeichnung) auf einem Datentraeger.</summary>
        public static List<string> LaufwerkeVon(int disk)
        {
            var l = new List<string>();
            foreach (var di in DriveInfo.GetDrives())
            {
                string root = di.Name.Substring(0, 2);
                if (DiskVonPfad(root) != disk) continue;
                string label = "";
                try { if (di.IsReady) label = di.VolumeLabel; } catch { }
                l.Add(string.IsNullOrEmpty(label) ? root : root + " (" + label + ")");
            }
            return l;
        }

        /// <summary>Liegt Windows, die Auslagerung oder das Programm auf diesem Datentraeger? (zusaetzliche Sicherung)</summary>
        static bool DiskMitSystem(int disk)
        {
            string win = Environment.GetFolderPath(Environment.SpecialFolder.Windows);
            if (!string.IsNullOrEmpty(win) && DiskVonPfad(win.Substring(0, 2)) == disk) return true;
            return false;
        }

        /// <summary>Nummer des physischen Datentraegers zu einem Pfad ("E:", "E:\x\y.img"); -1 wenn unbekannt.</summary>
        public static int DiskVonPfad(string pfad)
        {
            try
            {
                string root = Path.GetPathRoot(Path.GetFullPath(pfad));
                if (root == null || root.Length < 2 || root[1] != ':') return -1;
                using (var h = Win32.Oeffnen(@"\\.\" + root.Substring(0, 2), 0))
                {
                    if (h.IsInvalid) return -1;
                    var ext = Win32.Extents(h);
                    return ext.Count > 0 ? ext[0].Disk : -1;
                }
            }
            catch { return -1; }
        }
    }

    /// <summary>Schreibt ein Image (.img oder .img.xz) auf einen Datentraeger und prueft es durch Zuruecklesen.</summary>
    public sealed partial class Schreiber
    {
        public string Bild;              // Pfad .img oder .img.xz
        public string Sha256Soll;        // erwartete Pruefsumme der Bilddatei (aus .sha256), oder null
        public int Disk = -1;            // physischer Datentraeger
        public string ZielDatei;         // statt Disk: in eine Datei schreiben (Tests ohne Admin)
        public string WlanName, WlanPasswort, WlanLand;
        public BauEinstellungen Bau;     // Bau-Karte: Pi OS Lite + cloud-init statt davebox-wlan.txt
        public bool NurVoreinstellungen; // Image ist schon auf der Karte: nur bootfs-Dateien schreiben
        public string EntpacktSha;       // erwartete Pruefsumme des entpackten Images (Pi-OS-Liste)

        // Fortschritt (vom Oberflaechen-Thread gelesen)
        public volatile string Phase = "vorbereiten";   // vorbereiten, schreiben, pruefen, wlan, fertig, fehler
        public long Gesamt, Geschrieben, Geprueft;
        public volatile string Fehler;
        public volatile string WlanErgebnis;          // null = keins, sonst Laufwerk/Hinweis
        public volatile bool Abbrechen;
        public readonly System.Diagnostics.Stopwatch Uhr = new System.Diagnostics.Stopwatch();
        public Action<string> Log = delegate { };

        const int Block = 4 << 20;               // 4 MiB je Schreibvorgang
        const int Kopf = 1 << 20;                // die ersten 1 MiB (Partitionstabelle) kommen zuletzt

        public void Ausfuehren()
        {
            Uhr.Start();
            try
            {
                Lauf();
                Phase = "fertig";
            }
            catch (OperationCanceledException) { Fehler = Texte.T("abgebrochen"); Phase = "fehler"; }
            catch (InvalidDataException e) { Fehler = Texte.T("pruefsumme_falsch") + " (" + e.Message + ")"; Phase = "fehler"; Log("Fehler: " + e); }
            catch (EndOfStreamException e) { Fehler = Texte.T("pruefsumme_falsch") + " (" + e.Message + ")"; Phase = "fehler"; Log("Fehler: " + e); }
            catch (Exception e) { Fehler = e.Message; Phase = "fehler"; Log("Fehler: " + e); }
        }

        void Lauf()
        {
            if (MiyooPaket != null) { MiyooLauf(); return; }
            if (NurVoreinstellungen)
            {
                Phase = "wlan";
                Log("Nur Voreinstellungen auf Karte " + Disk);
                if (Bau != null) WlanErgebnis = BauSchreiben();
                else WlanErgebnis = WlanSchreiben();
                return;
            }
            bool xz = XzLeser.IstXz(Bild);
            Gesamt = xz ? XzLeser.EntpackteGroesse(Bild) : new FileInfo(Bild).Length;
            Log("Image " + Bild + " (" + Gesamt + " Bytes entpackt)");
            if (Gesamt <= Kopf) throw new Exception(Texte.T("bild_zu_klein"));

            var sperren = new List<SafeFileHandle>();
            SafeFileHandle ziel = null;
            IntPtr puffer = IntPtr.Zero;
            try
            {
                long platz;
                if (ZielDatei != null)
                {
                    ziel = Win32.DateiAnlegen(ZielDatei);
                    platz = long.MaxValue;
                }
                else
                {
                    // alle Partitionen der Karte sperren und aushaengen
                    foreach (var vol in Win32.VolumesVonDisk(Disk))
                    {
                        var h = Win32.Oeffnen(vol, Win32.GENERIC_READ | Win32.GENERIC_WRITE);
                        if (h.IsInvalid) { Log("Volume nicht zu oeffnen: " + vol); continue; }
                        bool gesperrt = false;
                        for (int i = 0; i < 20 && !gesperrt; i++)
                        {
                            gesperrt = Win32.Ioctl(h, Win32.FSCTL_LOCK_VOLUME);
                            if (!gesperrt) Thread.Sleep(250);
                        }
                        // aushaengen klappt auch, wenn noch ein Explorer-Fenster offen ist
                        Win32.Ioctl(h, Win32.FSCTL_DISMOUNT_VOLUME);
                        if (!gesperrt) gesperrt = Win32.Ioctl(h, Win32.FSCTL_LOCK_VOLUME);
                        Log("Volume " + vol + (gesperrt ? " gesperrt" : " NICHT gesperrt") + " und ausgehaengt");
                        sperren.Add(h);
                    }
                    ziel = Win32.Oeffnen(@"\\.\PhysicalDrive" + Disk, Win32.GENERIC_READ | Win32.GENERIC_WRITE,
                                         Win32.FILE_FLAG_NO_BUFFERING | Win32.FILE_FLAG_WRITE_THROUGH);
                    if (ziel.IsInvalid) throw new Win32Exception(Marshal.GetLastWin32Error(), Texte.T("karte_nicht_offen"));
                    platz = Win32.Laenge(ziel);
                    Log("Karte " + Disk + ": " + platz + " Bytes");
                }
                if (Gesamt > platz) throw new Exception(string.Format(Texte.T("karte_zu_klein"), Texte.Groesse(Gesamt), Texte.Groesse(platz)));

                puffer = Win32.VirtualAlloc(IntPtr.Zero, (UIntPtr)Block, 0x3000, 0x04);
                if (puffer == IntPtr.Zero) throw new OutOfMemoryException();

                // 1) Kopf loeschen: angefangene Karten werden von Windows dann nicht halb eingebunden
                var nullen = new byte[Kopf];
                Marshal.Copy(nullen, 0, puffer, Kopf);
                Win32.SchreibenAn(ziel, 0, puffer, Kopf);

                // 2) Image schreiben (Entpacken in eigenem Thread)
                Phase = "schreiben";
                byte[] kopfDaten = new byte[Kopf];
                var shaBild = SHA256.Create();
                string shaDatei;
                using (var leser = new Leser(Bild, xz, Block))
                {
                    leser.Starten();
                    long off = 0;
                    while (true)
                    {
                        if (Abbrechen) throw new OperationCanceledException();
                        byte[] b; int n;
                        if (!leser.Naechster(out b, out n)) break;
                        if (n == 0) continue;
                        shaBild.TransformBlock(b, 0, n, null, 0);
                        int start = 0;
                        if (off < Kopf)
                        {
                            int k = (int)Math.Min(Kopf - off, n);
                            Array.Copy(b, 0, kopfDaten, off, k);
                            start = k;
                        }
                        if (n > start)
                        {
                            int len = n - start;
                            int aufgerundet = (len + 511) & ~511;
                            Marshal.Copy(b, start, puffer, len);
                            if (aufgerundet > len) Win32.Fuellen(puffer, len, aufgerundet - len);
                            Win32.SchreibenAn(ziel, off + start, puffer, aufgerundet);
                        }
                        leser.Zurueck(b);
                        off += n;
                        Geschrieben = off;
                    }
                    if (leser.Fehler != null) throw leser.Fehler;
                    if (off != Gesamt) throw new Exception("Image kürzer als erwartet (" + off + " statt " + Gesamt + ")");
                    shaDatei = leser.DateiSha;
                }
                shaBild.TransformFinalBlock(new byte[0], 0, 0);
                if (!string.IsNullOrEmpty(EntpacktSha) && !string.Equals(EntpacktSha, Hex(shaBild.Hash), StringComparison.OrdinalIgnoreCase))
                    throw new Exception(Texte.T("pruefsumme_falsch"));
                if (Sha256Soll != null && !string.Equals(Sha256Soll, shaDatei, StringComparison.OrdinalIgnoreCase))
                    throw new Exception(Texte.T("pruefsumme_falsch"));
                // Kopf zuletzt
                Marshal.Copy(kopfDaten, 0, puffer, Kopf);
                Win32.SchreibenAn(ziel, 0, puffer, Kopf);
                Win32.FlushFileBuffers(ziel);
                Log("geschrieben: " + Gesamt + " Bytes in " + Uhr.Elapsed);

                // 3) Zuruecklesen und vergleichen
                Phase = "pruefen";
                var shaKarte = SHA256.Create();
                var lesePuffer = new byte[Block];
                long pos = 0;
                while (pos < Gesamt)
                {
                    if (Abbrechen) throw new OperationCanceledException();
                    int n = (int)Math.Min(Block, Gesamt - pos);
                    int aufgerundet = (n + 511) & ~511;
                    Win32.LesenAn(ziel, pos, puffer, aufgerundet);
                    Marshal.Copy(puffer, lesePuffer, 0, n);
                    shaKarte.TransformBlock(lesePuffer, 0, n, null, 0);
                    pos += n;
                    Geprueft = pos;
                }
                shaKarte.TransformFinalBlock(new byte[0], 0, 0);
                if (!shaKarte.Hash.SequenceEqual(shaBild.Hash))
                    throw new Exception(Texte.T("vergleich_falsch"));
                Log("Pruefung ok: " + Hex(shaBild.Hash));
                if (ZielDatei == null) Win32.Ioctl(ziel, Win32.IOCTL_DISK_UPDATE_PROPERTIES);
            }
            finally
            {
                if (ziel != null) ziel.Dispose();
                foreach (var h in sperren) { Win32.Ioctl(h, Win32.FSCTL_UNLOCK_VOLUME); h.Dispose(); }
                if (puffer != IntPtr.Zero) Win32.VirtualFree(puffer, UIntPtr.Zero, 0x8000);
            }
            // Windows die neue Partitionstabelle noch einmal einlesen lassen (jetzt ohne Sperren)
            if (ZielDatei == null && Phase != "fehler")
            {
                using (var h = Win32.Oeffnen(@"\\.\PhysicalDrive" + Disk, Win32.GENERIC_READ | Win32.GENERIC_WRITE))
                    if (!h.IsInvalid) Win32.Ioctl(h, Win32.IOCTL_DISK_UPDATE_PROPERTIES);
            }

            // 4) Bau-Karte: Voreinstellungen (cloud-init) bzw. WLAN-Datei auf die Bootpartition
            if (Bau != null)
            {
                Phase = "wlan";
                WlanErgebnis = BauSchreiben();
            }
            else if (!string.IsNullOrEmpty(WlanName))
            {
                Phase = "wlan";
                WlanErgebnis = WlanSchreiben();
            }
        }

        public static string Hex(byte[] b) { return BitConverter.ToString(b).Replace("-", "").ToLowerInvariant(); }

        /// <summary>Inhalt von davebox-wlan.txt (wie werkzeuge/pi/image/wlan-datei.sh sie liest).</summary>
        public static string WlanText(string name, string passwort, string land)
        {
            var sb = new StringBuilder();
            sb.Append("# Dave Box: WLAN fuer den ersten Start (vom Dave-Box-Flasher). Wird beim Start gelesen und sofort geloescht.\n");
            sb.Append("WLAN_NAME=").Append(name).Append('\n');
            sb.Append("WLAN_PASSWORT=").Append(passwort ?? "").Append('\n');
            if (!string.IsNullOrEmpty(land)) sb.Append("WLAN_LAND=").Append(land).Append('\n');
            return sb.ToString();
        }

        string BauSchreiben()
        {
            var dateien = Bau.Dateien();
            var utf8 = new UTF8Encoding(false);
            Func<string, string> schreiben = wurzel =>
            {
                foreach (var d in dateien)
                {
                    File.WriteAllText(wurzel + d.Key, d.Value, utf8);
                    if (File.ReadAllText(wurzel + d.Key, utf8) != d.Value) throw new IOException(d.Key + " nicht korrekt geschrieben");
                }
                string cmd = wurzel + "cmdline.txt";
                if (File.Exists(cmd)) File.WriteAllText(cmd, Bau.Cmdline(File.ReadAllText(cmd, utf8)), utf8);
                Log("Bau-Einstellungen geschrieben: " + string.Join(", ", dateien.Keys) + ", cmdline.txt");
                return wurzel;
            };
            if (ZielDatei != null)
            {
                string ordner = ZielDatei + ".bootfs\\";
                Directory.CreateDirectory(ordner);
                File.WriteAllText(ordner + "cmdline.txt", "console=serial0,115200 console=tty1 root=PARTUUID=1234-02 rootfstype=ext4 fsck.repair=yes rootwait\n");
                return schreiben(ordner);
            }
            string w = BootfsSuchen();
            if (w == null) throw new Exception(Texte.T("bau_nicht_geschrieben"));
            schreiben(w);
            Leeren(w);
            return w;
        }

        string WlanSchreiben()
        {
            string text = WlanText(WlanName, WlanPasswort, WlanLand);
            var utf8 = new UTF8Encoding(false);
            if (ZielDatei != null)
            {
                File.WriteAllText(ZielDatei + ".davebox-wlan.txt", text, utf8);
                return ZielDatei + ".davebox-wlan.txt";
            }
            string w = BootfsSuchen();
            if (w == null) throw new Exception(Texte.T("wlan_nicht_geschrieben"));
            File.WriteAllText(w + "davebox-wlan.txt", text, utf8);
            if (File.ReadAllText(w + "davebox-wlan.txt", utf8) != text) throw new IOException("WLAN-Datei nicht korrekt geschrieben");
            Leeren(w);
            Log("WLAN-Datei geschrieben: " + w);
            return w;
        }

        /// <summary>Wurzel der Bootpartition (mit cmdline.txt/config.txt) auf der Karte. Windows bindet sie nach dem
        /// Schreiben selbst wieder ein – das dauert manchmal ueber 30 s. Bis zu 2 Minuten warten, ueber Volume-Pfad
        /// und Laufwerksbuchstaben.</summary>
        string BootfsSuchen()
        {
            for (int i = 0; i < 240; i++)
            {
                if (Abbrechen) throw new OperationCanceledException();
                var wurzeln = new List<string>();
                try { foreach (var vol in Win32.VolumesVonDisk(Disk)) wurzeln.Add(vol + "\\"); } catch { }
                try { foreach (var di in DriveInfo.GetDrives()) if (Datentraeger.DiskVonPfad(di.Name.Substring(0, 2)) == Disk) wurzeln.Add(di.Name); } catch { }
                foreach (var wz in wurzeln)
                {
                    try
                    {
                        if (File.Exists(wz + "cmdline.txt") || File.Exists(wz + "config.txt")) { Log("bootfs gefunden: " + wz + " nach " + (i / 2) + " s"); return wz; }
                    }
                    catch { }
                }
                if (i % 20 == 0) Log("warte auf bootfs (" + (i / 2) + " s), sichtbar: " + (wurzeln.Count == 0 ? "nichts" : string.Join(", ", wurzeln)));
                Thread.Sleep(500);
            }
            return null;
        }

        void Leeren(string wurzel)
        {
            try
            {
                string vol = wurzel.TrimEnd('\\');
                if (vol.Length == 2) vol = @"\\.\" + vol;
                using (var h = Win32.Oeffnen(vol, Win32.GENERIC_READ | Win32.GENERIC_WRITE)) { if (!h.IsInvalid) Win32.FlushFileBuffers(h); }
            }
            catch { }
        }

        /// <summary>Liest das Image (entpackt) in einem eigenen Thread, Bloecke ueber eine kleine Warteschlange.</summary>
        sealed class Leser : IDisposable
        {
            readonly string pfad; readonly bool xz; readonly int groesse;
            readonly System.Collections.Concurrent.BlockingCollection<Tuple<byte[], int>> voll =
                new System.Collections.Concurrent.BlockingCollection<Tuple<byte[], int>>(4);
            readonly System.Collections.Concurrent.ConcurrentBag<byte[]> frei = new System.Collections.Concurrent.ConcurrentBag<byte[]>();
            Thread t; volatile bool stopp;
            public Exception Fehler;
            public string DateiSha;

            public Leser(string pfad, bool xz, int groesse) { this.pfad = pfad; this.xz = xz; this.groesse = groesse; }

            public void Starten()
            {
                t = new Thread(Lauf) { IsBackground = true, Name = "Entpacken" };
                t.Start();
            }

            void Lauf()
            {
                try
                {
                    using (var f = new FileStream(pfad, FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 20))
                    using (var h = new HashStream(f))
                    {
                        XzLeser x = xz ? new XzLeser(new BufferedStream(h, 1 << 20)) : null;
                        while (!stopp)
                        {
                            byte[] b;
                            if (!frei.TryTake(out b)) b = new byte[groesse];
                            int n = 0;
                            while (n < groesse)
                            {
                                int r = x != null ? x.Lesen(b, n, groesse - n) : h.Read(b, n, groesse - n);
                                if (r <= 0) break;
                                n += r;
                            }
                            if (n == 0) break;
                            voll.Add(Tuple.Create(b, n));
                        }
                        // Rest der Datei mitzaehlen (Pruefsumme ueber die ganze Datei)
                        var rest = new byte[1 << 20];
                        while (!stopp && h.Read(rest, 0, rest.Length) > 0) { }
                        DateiSha = h.Fertig();
                    }
                }
                catch (Exception e) { Fehler = e; }
                finally { voll.CompleteAdding(); }
            }

            public bool Naechster(out byte[] b, out int n)
            {
                Tuple<byte[], int> e;
                b = null; n = 0;
                if (!voll.TryTake(out e, Timeout.Infinite)) return false;
                b = e.Item1; n = e.Item2;
                return true;
            }

            public void Zurueck(byte[] b) { frei.Add(b); }

            public void Dispose()
            {
                stopp = true;
                Tuple<byte[], int> e;
                while (voll.TryTake(out e)) { }
                if (t != null) t.Join(2000);
            }
        }
    }

    /// <summary>Liest einen Strom durch und rechnet nebenbei SHA-256.</summary>
    sealed class HashStream : Stream
    {
        readonly Stream s; readonly SHA256 sha = SHA256.Create();
        public HashStream(Stream s) { this.s = s; }
        public override int Read(byte[] b, int o, int n)
        {
            int r = s.Read(b, o, n);
            if (r > 0) sha.TransformBlock(b, o, r, null, 0);
            return r;
        }
        public string Fertig() { sha.TransformFinalBlock(new byte[0], 0, 0); return Schreiber.Hex(sha.Hash); }
        public override bool CanRead { get { return true; } }
        public override bool CanSeek { get { return false; } }
        public override bool CanWrite { get { return false; } }
        public override long Length { get { return s.Length; } }
        public override long Position { get { return s.Position; } set { throw new NotSupportedException(); } }
        public override void Flush() { }
        public override long Seek(long o, SeekOrigin w) { throw new NotSupportedException(); }
        public override void SetLength(long v) { throw new NotSupportedException(); }
        public override void Write(byte[] b, int o, int n) { throw new NotSupportedException(); }
    }

    static class Win32
    {
        public const uint GENERIC_READ = 0x80000000, GENERIC_WRITE = 0x40000000;
        public const uint FILE_FLAG_NO_BUFFERING = 0x20000000, FILE_FLAG_WRITE_THROUGH = 0x80000000;
        public const uint FSCTL_LOCK_VOLUME = 0x00090018, FSCTL_UNLOCK_VOLUME = 0x0009001C, FSCTL_DISMOUNT_VOLUME = 0x00090020;
        public const uint IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS = 0x00560000;
        public const uint IOCTL_DISK_GET_LENGTH_INFO = 0x0007405C;
        public const uint IOCTL_DISK_UPDATE_PROPERTIES = 0x00070140;

        [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
        static extern SafeFileHandle CreateFile(string name, uint access, uint share, IntPtr sec, uint disp, uint flags, IntPtr tmpl);
        [DllImport("kernel32.dll", SetLastError = true)]
        static extern bool DeviceIoControl(SafeFileHandle h, uint code, IntPtr inBuf, int inSize, IntPtr outBuf, int outSize, out int ret, IntPtr ov);
        [DllImport("kernel32.dll", SetLastError = true)]
        static extern bool WriteFile(SafeFileHandle h, IntPtr buf, int n, out int geschrieben, IntPtr ov);
        [DllImport("kernel32.dll", SetLastError = true)]
        static extern bool ReadFile(SafeFileHandle h, IntPtr buf, int n, out int gelesen, IntPtr ov);
        [DllImport("kernel32.dll", SetLastError = true)]
        static extern bool SetFilePointerEx(SafeFileHandle h, long dist, out long neu, uint methode);
        [DllImport("kernel32.dll", SetLastError = true)]
        public static extern bool FlushFileBuffers(SafeFileHandle h);
        [DllImport("kernel32.dll", SetLastError = true)]
        public static extern IntPtr VirtualAlloc(IntPtr a, UIntPtr n, uint typ, uint schutz);
        [DllImport("kernel32.dll", SetLastError = true)]
        public static extern bool VirtualFree(IntPtr a, UIntPtr n, uint typ);
        [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
        static extern IntPtr FindFirstVolume(StringBuilder name, int laenge);
        [DllImport("kernel32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
        static extern bool FindNextVolume(IntPtr h, StringBuilder name, int laenge);
        [DllImport("kernel32.dll")]
        static extern bool FindVolumeClose(IntPtr h);
        [DllImport("kernel32.dll")]
        static extern void RtlZeroMemory(IntPtr p, UIntPtr n);

        public static SafeFileHandle Oeffnen(string pfad, uint zugriff, uint flags = 0)
        {
            return CreateFile(pfad, zugriff, 3 /* read|write share */, IntPtr.Zero, 3 /* OPEN_EXISTING */, flags, IntPtr.Zero);
        }

        public static SafeFileHandle DateiAnlegen(string pfad)
        {
            var h = CreateFile(pfad, GENERIC_READ | GENERIC_WRITE, 1, IntPtr.Zero, 2 /* CREATE_ALWAYS */, FILE_FLAG_NO_BUFFERING, IntPtr.Zero);
            if (h.IsInvalid) throw new Win32Exception(Marshal.GetLastWin32Error(), pfad);
            return h;
        }

        public static bool Ioctl(SafeFileHandle h, uint code)
        {
            int r;
            return DeviceIoControl(h, code, IntPtr.Zero, 0, IntPtr.Zero, 0, out r, IntPtr.Zero);
        }

        public static long Laenge(SafeFileHandle h)
        {
            IntPtr b = Marshal.AllocHGlobal(8);
            try
            {
                int r;
                if (!DeviceIoControl(h, IOCTL_DISK_GET_LENGTH_INFO, IntPtr.Zero, 0, b, 8, out r, IntPtr.Zero))
                    throw new Win32Exception(Marshal.GetLastWin32Error());
                return Marshal.ReadInt64(b);
            }
            finally { Marshal.FreeHGlobal(b); }
        }

        public struct Extent { public int Disk; public long Start, Laenge; }

        public static List<Extent> Extents(SafeFileHandle h)
        {
            var l = new List<Extent>();
            int groesse = 8 + 24 * 16;
            IntPtr b = Marshal.AllocHGlobal(groesse);
            try
            {
                int r;
                if (!DeviceIoControl(h, IOCTL_VOLUME_GET_VOLUME_DISK_EXTENTS, IntPtr.Zero, 0, b, groesse, out r, IntPtr.Zero)) return l;
                int n = Marshal.ReadInt32(b);
                for (int i = 0; i < n && i < 16; i++)
                {
                    IntPtr e = b + 8 + i * 24;
                    l.Add(new Extent { Disk = Marshal.ReadInt32(e), Start = Marshal.ReadInt64(e + 8), Laenge = Marshal.ReadInt64(e + 16) });
                }
            }
            finally { Marshal.FreeHGlobal(b); }
            return l;
        }

        /// <summary>Volume-Pfade (\\?\Volume{...} ohne Schraegstrich) aller Partitionen eines Datentraegers.</summary>
        public static List<string> VolumesVonDisk(int disk)
        {
            var l = new List<string>();
            var sb = new StringBuilder(260);
            IntPtr f = FindFirstVolume(sb, sb.Capacity);
            if (f == new IntPtr(-1)) return l;
            try
            {
                do
                {
                    string vol = sb.ToString().TrimEnd('\\');
                    using (var h = Oeffnen(vol, 0))
                    {
                        if (!h.IsInvalid && Extents(h).Any(e => e.Disk == disk)) l.Add(vol);
                    }
                    sb.Clear();
                } while (FindNextVolume(f, sb, sb.Capacity));
            }
            finally { FindVolumeClose(f); }
            return l;
        }

        public static void Fuellen(IntPtr p, int off, int n) { RtlZeroMemory(p + off, (UIntPtr)n); }

        public static void SchreibenAn(SafeFileHandle h, long pos, IntPtr buf, int n)
        {
            long neu;
            if (!SetFilePointerEx(h, pos, out neu, 0)) throw new Win32Exception(Marshal.GetLastWin32Error());
            int w;
            if (!WriteFile(h, buf, n, out w, IntPtr.Zero) || w != n)
                throw new Win32Exception(Marshal.GetLastWin32Error(), string.Format(Texte.T("schreibfehler"), pos));
        }

        public static void LesenAn(SafeFileHandle h, long pos, IntPtr buf, int n)
        {
            long neu;
            if (!SetFilePointerEx(h, pos, out neu, 0)) throw new Win32Exception(Marshal.GetLastWin32Error());
            int r;
            if (!ReadFile(h, buf, n, out r, IntPtr.Zero) || r != n)
                throw new Win32Exception(Marshal.GetLastWin32Error(), string.Format(Texte.T("lesefehler"), pos));
        }
    }
}
