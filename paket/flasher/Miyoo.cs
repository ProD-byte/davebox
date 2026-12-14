// Dave-Box-Flasher – Dave OS fuer den Miyoo Mini Plus: kein Image, sondern
//   1) Karte neu partitionieren (MBR, eine Partition) und als FAT32 formatieren (eigener Formatierer:
//      Windows selbst formatiert nichts ueber 32 GB als FAT32),
//   2) das Dave-OS-Paket (DaveOS-Miyoo-*.zip, aus miyoo/system/paket_bauen.py) darauf auspacken,
//   3) Karte aushaengen (Cache leeren) und jede Datei zuruecklesen und vergleichen,
//   4) auf Wunsch WLAN eintragen (DaveOS/daten/wlan-vorab.conf, boot.sh uebernimmt es beim ersten Start).
// Grosse Karten: der Miyoo kommt sicher mit Karten bis 128 GB klar (Onion empfiehlt 64–128 GB, von 256 GB gibt es
// Fehlerberichte) – auf groesseren Karten wird die Partition deshalb nur 128 GB gross, der Rest bleibt frei.
using System;
using System.Collections;
using System.Collections.Generic;
using System.ComponentModel;
using System.IO;
using System.IO.Compression;
using System.Linq;
using System.Runtime.InteropServices;
using System.Security.Cryptography;
using System.Text;
using System.Threading;
using System.Web.Script.Serialization;
using Microsoft.Win32.SafeHandles;

namespace DaveBoxFlasher
{
    public static class MiyooQuelle
    {
        public static string Quelle = "https://api.github.com/repos/ProD-byte/davebox/releases/tags/miyoo";
        public const string Muster = "DaveOS-Miyoo*.zip";

        /// <summary>Neuestes Dave-OS-Paket aus dem Release "miyoo" (null = keins veroeffentlicht).</summary>
        public static ImageInfo Neuestes()
        {
            string json;
            var r = Laden.Anfrage(Quelle);
            r.Accept = "application/vnd.github+json";
            try
            {
                using (var a = r.GetResponse())
                using (var s = new StreamReader(a.GetResponseStream())) json = s.ReadToEnd();
            }
            catch (System.Net.WebException e)
            {
                var antwort = e.Response as System.Net.HttpWebResponse;
                if (antwort != null && antwort.StatusCode == System.Net.HttpStatusCode.NotFound) return null;   // noch kein Release
                throw;
            }
            var rel = new JavaScriptSerializer { MaxJsonLength = 64 << 20 }.DeserializeObject(json) as Dictionary<string, object>;
            var assets = rel != null && rel.ContainsKey("assets") ? rel["assets"] as object[] : null;
            if (assets == null) return null;
            ImageInfo info = null; string sha = null;
            foreach (var ao in assets)
            {
                var a = ao as Dictionary<string, object>;
                if (a == null) continue;
                string name = a["name"] as string ?? "", url = a["browser_download_url"] as string ?? "";
                if (name.StartsWith("DaveOS-Miyoo", StringComparison.OrdinalIgnoreCase) && name.EndsWith(".zip", StringComparison.OrdinalIgnoreCase))
                {
                    string datum = a.ContainsKey("updated_at") ? (a["updated_at"] as string ?? "") : "";
                    info = new ImageInfo { Name = name, Url = url, Groesse = Convert.ToInt64(a["size"]),
                                           Version = datum.Length >= 10 ? datum.Substring(0, 10).Replace('-', '.') : "" };
                }
                else if (name.EndsWith(".zip.sha256", StringComparison.OrdinalIgnoreCase)) sha = url;
            }
            if (info != null) info.ShaUrl = sha;
            return info;
        }

        /// <summary>Platz, den das Paket auf der Karte braucht (Summe der Dateien, je auf 32 KB aufgerundet).</summary>
        public static long Bedarf(string zip)
        {
            using (var z = ZipFile.OpenRead(zip))
            {
                if (z.GetEntry(".tmp_update/updater") == null) throw new InvalidDataException(Texte.T("miyoo_kein_paket"));
                long n = 0;
                foreach (var e in z.Entries) n += (e.Length + Fat32.Cluster - 1) / Fat32.Cluster * Fat32.Cluster + Fat32.Cluster;
                return n + (256L << 20);   // dazu: Auslagerungsdatei (128 MB, legt Dave OS beim ersten Start an) und Luft
            }
        }
    }

    /// <summary>Schreibt MBR + FAT32 direkt auf den Datentraeger (oder in eine Datei, fuer Tests).</summary>
    public static class Fat32
    {
        public const int Sektor = 512;
        public const int Cluster = 32 * 1024;                       // wie von Onion empfohlen
        public const long MaxPartition = 128L * 1000 * 1000 * 1000; // groessere Karten: nur so viel nutzen
        public const long Start = 4L << 20;                         // Partition ab 4 MiB (passt zu den Loeschbloecken)
        const int Reserviert = 32;

        /// <summary>Schreibt Partitionstabelle und leeres FAT32 ("DAVEOS"). groesse = ganze Karte in Bytes.</summary>
        public static long Formatieren(SafeFileHandle h, long groesse, Action<string> log, Func<bool> abbrechen)
        {
            long teil = Math.Min(groesse - Start, MaxPartition);
            teil -= teil % (4L << 20);                              // auf 4 MiB abrunden
            if (teil < (900L << 20)) throw new Exception(Texte.T("miyoo_zu_klein"));
            long sektoren = teil / Sektor;
            int spc = Cluster / Sektor;
            // FAT-Groesse nach der Formel aus der FAT-Spezifikation (Microsoft), dann Daten auf 4 MiB ausrichten
            long tmp1 = sektoren - Reserviert, tmp2 = (256L * spc + 2) / 2;
            long fat = (tmp1 + tmp2 - 1) / tmp2;
            long ausrichtung = (4L << 20) / Sektor;
            long reserviert = Reserviert + (ausrichtung - (Reserviert + 2 * fat) % ausrichtung) % ausrichtung;
            long cluster = (sektoren - reserviert - 2 * fat) / spc;
            if (cluster < 65525) throw new Exception(Texte.T("miyoo_zu_klein"));
            if (cluster + 2 > fat * (Sektor / 4)) throw new Exception("FAT zu klein (interner Fehler)");
            uint id = (uint)Environment.TickCount ^ (uint)DateTime.Now.Ticks;
            log("FAT32: Partition " + teil + " Bytes ab " + Start + ", " + cluster + " Cluster je " + Cluster + " Bytes, FAT " + fat + " Sektoren, reserviert " + reserviert);

            long startSektor = Start / Sektor;
            var puffer = new byte[4 << 20];

            // 1) Anfang der Karte (alte Partitionstabelle) und Ende (Reserve-GPT) loeschen
            Schreiben(h, 0, puffer, (int)Math.Min(puffer.Length, Start));
            long ende = groesse - (1L << 20); ende -= ende % Sektor;
            if (ende > Start) Schreiben(h, ende, puffer, (int)(groesse - ende) / Sektor * Sektor);

            // 2) Reservierte Sektoren + beide FATs + erster Datencluster (Wurzelverzeichnis) mit Nullen
            long nullBis = Start + (reserviert + 2 * fat + spc) * Sektor;
            for (long pos = Start; pos < nullBis; pos += puffer.Length)
            {
                if (abbrechen()) throw new OperationCanceledException();
                Schreiben(h, pos, puffer, (int)Math.Min(puffer.Length, nullBis - pos));
            }

            // 3) Bootsektor, FSInfo, Sicherungskopien
            var boot = new byte[Sektor];
            boot[0] = 0xEB; boot[1] = 0x58; boot[2] = 0x90;
            Encoding.ASCII.GetBytes("MSWIN4.1").CopyTo(boot, 3);
            W16(boot, 11, Sektor); boot[13] = (byte)spc; W16(boot, 14, (int)reserviert); boot[16] = 2;
            boot[21] = 0xF8; W16(boot, 24, 63); W16(boot, 26, 255);
            W32(boot, 28, (uint)startSektor); W32(boot, 32, (uint)sektoren);
            W32(boot, 36, (uint)fat); W32(boot, 44, 2); W16(boot, 48, 1); W16(boot, 50, 6);
            boot[64] = 0x80; boot[66] = 0x29; W32(boot, 67, id);
            Encoding.ASCII.GetBytes("DAVEOS     ").CopyTo(boot, 71);
            Encoding.ASCII.GetBytes("FAT32   ").CopyTo(boot, 82);
            boot[90] = 0xF4; boot[91] = 0xEB; boot[92] = 0xFD;       // kein Startcode: anhalten
            boot[510] = 0x55; boot[511] = 0xAA;
            var info = new byte[Sektor];
            W32(info, 0, 0x41615252); W32(info, 484, 0x61417272);
            W32(info, 488, (uint)(cluster - 1)); W32(info, 492, 3);  // frei (Wurzel belegt 1), naechster freier
            W32(info, 508, 0xAA550000);
            var drei = new byte[Sektor]; drei[510] = 0x55; drei[511] = 0xAA;
            foreach (long basis in new long[] { 0, 6 })
            {
                Schreiben(h, Start + basis * Sektor, boot, Sektor);
                Schreiben(h, Start + (basis + 1) * Sektor, info, Sektor);
                Schreiben(h, Start + (basis + 2) * Sektor, drei, Sektor);
            }

            // 4) FAT-Anfang (Medium, Ende-Markierung, Wurzelverzeichnis = Cluster 2) in beiden FATs
            var f0 = new byte[Sektor];
            W32(f0, 0, 0x0FFFFFF8); W32(f0, 4, 0x0FFFFFFF); W32(f0, 8, 0x0FFFFFFF);
            Schreiben(h, Start + reserviert * Sektor, f0, Sektor);
            Schreiben(h, Start + (reserviert + fat) * Sektor, f0, Sektor);

            // 5) Wurzelverzeichnis: nur der Datentraegername
            var wurzel = new byte[Sektor];
            Encoding.ASCII.GetBytes("DAVEOS     ").CopyTo(wurzel, 0);
            wurzel[11] = 0x08;
            Schreiben(h, Start + (reserviert + 2 * fat) * Sektor, wurzel, Sektor);

            // 6) MBR zuletzt: eine Partition Typ 0x0C (FAT32 LBA)
            var mbr = new byte[Sektor];
            W32(mbr, 440, id);
            int p = 446;
            mbr[p] = 0x00;
            Chs(mbr, p + 1, startSektor);
            mbr[p + 4] = 0x0C;
            Chs(mbr, p + 5, startSektor + sektoren - 1);
            W32(mbr, p + 8, (uint)startSektor); W32(mbr, p + 12, (uint)sektoren);
            mbr[510] = 0x55; mbr[511] = 0xAA;
            Schreiben(h, 0, mbr, Sektor);
            Win32.FlushFileBuffers(h);
            return teil;
        }

        static void Chs(byte[] b, int o, long lba)
        {
            if (lba >= 1024L * 255 * 63) { b[o] = 0xFE; b[o + 1] = 0xFF; b[o + 2] = 0xFF; return; }
            long c = lba / (255 * 63), r = lba % (255 * 63), hd = r / 63, sk = r % 63 + 1;
            b[o] = (byte)hd; b[o + 1] = (byte)(sk | ((c >> 2) & 0xC0)); b[o + 2] = (byte)(c & 0xFF);
        }

        static void W16(byte[] b, int o, int v) { b[o] = (byte)v; b[o + 1] = (byte)(v >> 8); }
        static void W32(byte[] b, int o, uint v) { b[o] = (byte)v; b[o + 1] = (byte)(v >> 8); b[o + 2] = (byte)(v >> 16); b[o + 3] = (byte)(v >> 24); }

        static IntPtr ausgerichtet = IntPtr.Zero;
        const int AusgerichtetGroesse = 4 << 20;

        /// <summary>Schreiben mit FILE_FLAG_NO_BUFFERING braucht einen ausgerichteten Puffer.</summary>
        static void Schreiben(SafeFileHandle h, long pos, byte[] daten, int n)
        {
            if (ausgerichtet == IntPtr.Zero) ausgerichtet = Win32.VirtualAlloc(IntPtr.Zero, (UIntPtr)AusgerichtetGroesse, 0x3000, 0x04);
            if (ausgerichtet == IntPtr.Zero) throw new OutOfMemoryException();
            Marshal.Copy(daten, 0, ausgerichtet, n);
            Win32.SchreibenAn(h, pos, ausgerichtet, n);
        }
    }

    public sealed partial class Schreiber
    {
        public string MiyooPaket;          // DaveOS-Miyoo-*.zip
        public string MiyooOrdner;         // Test ohne Admin: statt auf die Karte in diesen Ordner auspacken
        public string MiyooWurzel;         // wohin ausgepackt wurde (Anzeige/Log)

        void MiyooLauf()
        {
            Phase = "vorbereiten";
            if (Sha256Soll != null)
            {
                long f = 0;
                if (!string.Equals(Laden.DateiSha(MiyooPaket, ref f), Sha256Soll, StringComparison.OrdinalIgnoreCase))
                    throw new Exception(Texte.T("pruefsumme_falsch"));
                Log("Pruefsumme des Pakets stimmt");
            }
            using (var z = ZipFile.OpenRead(MiyooPaket))
            {
                if (z.GetEntry(".tmp_update/updater") == null) throw new Exception(Texte.T("miyoo_kein_paket"));
                var dateien = z.Entries.Where(e => !e.FullName.EndsWith("/")).ToList();
                Gesamt = dateien.Sum(e => e.Length);
                Log("Dave-OS-Paket " + MiyooPaket + ": " + dateien.Count + " Dateien, " + Gesamt + " Bytes");

                string wurzel;
                if (MiyooOrdner != null)
                {
                    wurzel = Path.GetFullPath(MiyooOrdner).TrimEnd('\\') + "\\";
                    if (Directory.Exists(wurzel)) Directory.Delete(wurzel, true);
                    Directory.CreateDirectory(wurzel);
                }
                else
                {
                    if (ZielDatei != null) { FormatierenDatei(); return; }   // Test: nur das Formatieren in eine Datei
                    FormatierenKarte();
                    wurzel = WurzelSuchen();
                    if (wurzel == null) throw new Exception(Texte.T("miyoo_kein_laufwerk"));
                }
                MiyooWurzel = wurzel;

                // Auspacken, dabei Pruefsumme jeder Datei merken
                Phase = "schreiben";
                var soll = new Dictionary<string, byte[]>();
                var puffer = new byte[1 << 20];
                foreach (var e in z.Entries)
                {
                    if (Abbrechen) throw new OperationCanceledException();
                    string ziel = wurzel + e.FullName.Replace('/', '\\');
                    if (e.FullName.EndsWith("/")) { Directory.CreateDirectory(ziel); continue; }
                    Directory.CreateDirectory(Path.GetDirectoryName(ziel));
                    using (var sha = SHA256.Create())
                    {
                        using (var q = e.Open())
                        using (var f = new FileStream(ziel, FileMode.Create, FileAccess.Write, FileShare.None, 1 << 20))
                        {
                            int n;
                            while ((n = q.Read(puffer, 0, puffer.Length)) > 0)
                            {
                                if (Abbrechen) throw new OperationCanceledException();
                                f.Write(puffer, 0, n);
                                sha.TransformBlock(puffer, 0, n, null, 0);
                                Interlocked.Add(ref Geschrieben, n);
                            }
                        }
                        sha.TransformFinalBlock(puffer, 0, 0);
                        soll[ziel] = sha.Hash;
                    }
                    try { File.SetLastWriteTime(ziel, e.LastWriteTime.DateTime); } catch { }
                }
                if (!string.IsNullOrEmpty(WlanName)) MiyooWlanDatei(wurzel);
                Log("ausgepackt nach " + wurzel + " in " + Uhr.Elapsed);

                // Pruefen: erst aushaengen, damit wirklich von der Karte gelesen wird (nicht aus dem Windows-Cache)
                Phase = "pruefen";
                if (MiyooOrdner == null) wurzel = Neueinbinden(wurzel);
                foreach (var paar in soll)
                {
                    if (Abbrechen) throw new OperationCanceledException();
                    string pfad = wurzel + paar.Key.Substring(MiyooWurzel.Length);
                    using (var sha = SHA256.Create())
                    using (var f = new FileStream(pfad, FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 20))
                    {
                        int n;
                        while ((n = f.Read(puffer, 0, puffer.Length)) > 0)
                        {
                            sha.TransformBlock(puffer, 0, n, null, 0);
                            Interlocked.Add(ref Geprueft, n);
                        }
                        sha.TransformFinalBlock(puffer, 0, 0);
                        if (!sha.Hash.SequenceEqual(paar.Value))
                        {
                            Log("Unterschied: " + pfad);
                            throw new Exception(Texte.T("vergleich_falsch"));
                        }
                    }
                }
                MiyooWurzel = wurzel;
                Log("Pruefung ok: " + soll.Count + " Dateien");
                if (!string.IsNullOrEmpty(WlanName))
                {
                    Phase = "wlan";
                    string w = wurzel + @"DaveOS\daten\wlan-vorab.conf";
                    if (!File.Exists(w) || File.ReadAllText(w) != MiyooWlanText(WlanName, WlanPasswort)) throw new Exception(Texte.T("miyoo_wlan_nicht"));
                    WlanErgebnis = w;
                }
                if (MiyooOrdner == null) Leeren(wurzel);
            }
        }

        /// <summary>network-Block fuer wpa_supplicant: SSID als Hex (jedes Zeichen erlaubt), Schluessel schon berechnet.</summary>
        public static string MiyooWlanText(string name, string passwort)
        {
            var sb = new StringBuilder();
            sb.Append("network={\n");
            sb.Append("\tssid=").Append(Hex(Encoding.UTF8.GetBytes(name))).Append('\n');
            if (string.IsNullOrEmpty(passwort)) sb.Append("\tkey_mgmt=NONE\n");
            else sb.Append("\tpsk=").Append(BauEinstellungen.Psk(passwort, name)).Append('\n');
            sb.Append("}\n");
            return sb.ToString();
        }

        void MiyooWlanDatei(string wurzel)
        {
            string ordner = wurzel + @"DaveOS\daten\";
            Directory.CreateDirectory(ordner);
            File.WriteAllText(ordner + "wlan-vorab.conf", MiyooWlanText(WlanName, WlanPasswort), new UTF8Encoding(false));
            Log("WLAN-Datei geschrieben: " + ordner + "wlan-vorab.conf");
        }

        void FormatierenKarte()
        {
            var sperren = new List<SafeFileHandle>();
            try
            {
                foreach (var vol in Win32.VolumesVonDisk(Disk))
                {
                    var h = Win32.Oeffnen(vol, Win32.GENERIC_READ | Win32.GENERIC_WRITE);
                    if (h.IsInvalid) { Log("Volume nicht zu oeffnen: " + vol); continue; }
                    bool gesperrt = false;
                    for (int i = 0; i < 20 && !gesperrt; i++) { gesperrt = Win32.Ioctl(h, Win32.FSCTL_LOCK_VOLUME); if (!gesperrt) Thread.Sleep(250); }
                    Win32.Ioctl(h, Win32.FSCTL_DISMOUNT_VOLUME);
                    Log("Volume " + vol + (gesperrt ? " gesperrt" : " NICHT gesperrt") + " und ausgehaengt");
                    sperren.Add(h);
                }
                using (var ziel = Win32.Oeffnen(@"\\.\PhysicalDrive" + Disk, Win32.GENERIC_READ | Win32.GENERIC_WRITE,
                                                Win32.FILE_FLAG_NO_BUFFERING | Win32.FILE_FLAG_WRITE_THROUGH))
                {
                    if (ziel.IsInvalid) throw new Win32Exception(Marshal.GetLastWin32Error(), Texte.T("karte_nicht_offen"));
                    long groesse = Win32.Laenge(ziel);
                    Log("Karte " + Disk + ": " + groesse + " Bytes");
                    Fat32.Formatieren(ziel, groesse, Log, () => Abbrechen);
                    Win32.Ioctl(ziel, Win32.IOCTL_DISK_UPDATE_PROPERTIES);
                }
            }
            finally
            {
                foreach (var h in sperren) { Win32.Ioctl(h, Win32.FSCTL_UNLOCK_VOLUME); h.Dispose(); }
            }
            using (var h = Win32.Oeffnen(@"\\.\PhysicalDrive" + Disk, Win32.GENERIC_READ | Win32.GENERIC_WRITE))
                if (!h.IsInvalid) Win32.Ioctl(h, Win32.IOCTL_DISK_UPDATE_PROPERTIES);
        }

        /// <summary>Test ohne Admin: Karte als Datei (--groesse), nur formatieren.</summary>
        void FormatierenDatei()
        {
            using (var ziel = Win32.DateiAnlegen(ZielDatei))
            {
                long groesse = DateiGroesse > 0 ? DateiGroesse : 2L * 1000 * 1000 * 1000;
                Fat32.Formatieren(ziel, groesse, Log, () => Abbrechen);
                Log("formatiert in Datei " + ZielDatei + " (" + groesse + " Bytes)");
            }
            Geschrieben = Gesamt; Geprueft = Gesamt;
        }

        public long DateiGroesse;

        /// <summary>Wurzel der frisch formatierten Partition (Laufwerksbuchstabe, sonst Volume-Pfad). Bis 2 Minuten warten.</summary>
        string WurzelSuchen()
        {
            for (int i = 0; i < 240; i++)
            {
                if (Abbrechen) throw new OperationCanceledException();
                try
                {
                    foreach (var di in DriveInfo.GetDrives())
                        if (Datentraeger.DiskVonPfad(di.Name.Substring(0, 2)) == Disk && di.IsReady && di.DriveFormat == "FAT32")
                        { Log("Laufwerk " + di.Name + " nach " + (i / 2) + " s"); return di.Name; }
                    if (i >= 20)   // nach 10 s ohne Buchstaben: ueber den Volume-Pfad
                        foreach (var vol in Win32.VolumesVonDisk(Disk))
                            if (Directory.Exists(vol + "\\")) { Log("Volume " + vol + " nach " + (i / 2) + " s"); return vol + "\\"; }
                }
                catch { }
                Thread.Sleep(500);
            }
            return null;
        }

        /// <summary>Volume aushaengen (Windows schreibt alles weg und vergisst den Cache) und neu suchen.</summary>
        string Neueinbinden(string wurzel)
        {
            Leeren(wurzel);
            string vol = wurzel.TrimEnd('\\');
            if (vol.Length == 2) vol = @"\\.\" + vol;
            using (var h = Win32.Oeffnen(vol, Win32.GENERIC_READ | Win32.GENERIC_WRITE))
            {
                if (!h.IsInvalid)
                {
                    bool ok = Win32.Ioctl(h, Win32.FSCTL_LOCK_VOLUME);
                    Win32.Ioctl(h, Win32.FSCTL_DISMOUNT_VOLUME);
                    Log("zum Pruefen ausgehaengt" + (ok ? "" : " (ohne Sperre)"));
                    if (ok) Win32.Ioctl(h, Win32.FSCTL_UNLOCK_VOLUME);
                }
            }
            return WurzelSuchen() ?? wurzel;
        }
    }
}
