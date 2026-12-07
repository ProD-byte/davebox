// Dave-Box-Flasher – neuestes Image von GitHub Releases finden und herunterladen (mit Fortsetzen).
using System;
using System.Collections;
using System.Collections.Generic;
using System.IO;
using System.Net;
using System.Text.RegularExpressions;
using System.Threading;
using System.Web.Script.Serialization;

namespace DaveBoxFlasher
{
    public sealed class ImageInfo
    {
        public string Version = "";       // z. B. "2026.12.07" oder Tag-Name
        public string Name = "";          // davebox-2026-12-07.img.xz
        public string Url = "";
        public long Groesse;
        public string ShaUrl;             // .sha256-Datei, falls vorhanden
        public string ShaDirekt;          // Pruefsumme der Download-Datei, schon bekannt
        public string EntpacktSha;        // Pruefsumme des entpackten Images (Pi-OS-Liste)
        public long EntpacktGroesse;
    }

    public sealed class Laden
    {
        public static string Quelle = "https://api.github.com/repos/ProD-byte/davebox/releases?per_page=30";
        static readonly Regex BildName = new Regex(@"^davebox-.*\.img\.xz$", RegexOptions.IgnoreCase);

        public static string Ordner
        {
            get
            {
                string eigen = Environment.GetEnvironmentVariable("DAVEBOX_FLASHER_ORDNER");   // fuer Tests
                if (!string.IsNullOrEmpty(eigen)) return eigen;
                string downloads = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), "Downloads");
                return Path.Combine(Directory.Exists(downloads) ? downloads : Path.GetTempPath(), "Dave Box");
            }
        }

        static Laden()
        {
            try { ServicePointManager.SecurityProtocol = (SecurityProtocolType)3072 | (SecurityProtocolType)12288; } // TLS 1.2 + 1.3
            catch (NotSupportedException) { ServicePointManager.SecurityProtocol = (SecurityProtocolType)3072; }
        }

        internal static HttpWebRequest Anfrage(string url)
        {
            var r = (HttpWebRequest)WebRequest.Create(url);
            r.UserAgent = "DaveBox-Flasher";
            r.Timeout = 30000; r.ReadWriteTimeout = 60000;
            r.AllowAutoRedirect = true;
            return r;
        }

        /// <summary>Neuestes Release mit einem davebox-*.img.xz (null = keins veroeffentlicht).</summary>
        public static ImageInfo Neuestes()
        {
            string json;
            var r = Anfrage(Quelle);
            r.Accept = "application/vnd.github+json";
            using (var a = r.GetResponse())
            using (var s = new StreamReader(a.GetResponseStream())) json = s.ReadToEnd();
            var js = new JavaScriptSerializer { MaxJsonLength = 64 << 20 };
            object wurzel = js.DeserializeObject(json);
            IEnumerable releases = wurzel as object[];
            if (releases == null) releases = new object[] { wurzel };   // auch /releases/latest
            foreach (var o in releases)
            {
                var rel = o as Dictionary<string, object>;
                if (rel == null) continue;
                if (rel.ContainsKey("draft") && rel["draft"] is bool && (bool)rel["draft"]) continue;
                if (rel.ContainsKey("prerelease") && rel["prerelease"] is bool && (bool)rel["prerelease"]) continue;
                var assets = rel.ContainsKey("assets") ? rel["assets"] as object[] : null;
                if (assets == null) continue;
                ImageInfo info = null;
                var shas = new Dictionary<string, string>(StringComparer.OrdinalIgnoreCase);
                foreach (var ao in assets)
                {
                    var a = ao as Dictionary<string, object>;
                    if (a == null) continue;
                    string name = a["name"] as string ?? "";
                    string url = a["browser_download_url"] as string ?? "";
                    if (name.EndsWith(".sha256", StringComparison.OrdinalIgnoreCase)) shas[name] = url;
                    else if (BildName.IsMatch(name) && info == null)
                        info = new ImageInfo { Name = name, Url = url, Groesse = Convert.ToInt64(a["size"]),
                                               Version = (rel["tag_name"] as string ?? "").TrimStart('v') };
                }
                if (info == null) continue;
                string sha;
                if (shas.TryGetValue(info.Name + ".sha256", out sha)) info.ShaUrl = sha;
                return info;
            }
            return null;
        }

        // ---------- Herunterladen ----------
        public ImageInfo Info;
        public long Geladen, Gesamt;
        public volatile string Fehler;
        public volatile bool Fertig, Abbrechen, Pruefen;
        public string Datei, ShaSoll;
        public double Tempo;                 // Bytes/s, geglaettet
        Thread t;

        public void Starten(ImageInfo info)
        {
            Info = info; Fehler = null; Fertig = false; Abbrechen = false; Pruefen = false;
            Gesamt = info.Groesse;
            t = new Thread(Lauf) { IsBackground = true, Name = "Laden" };
            t.Start();
        }

        public bool Laeuft { get { return t != null && t.IsAlive; } }

        void Lauf()
        {
            try
            {
                Directory.CreateDirectory(Ordner);
                Datei = Path.Combine(Ordner, Info.Name);
                string teil = Datei + ".teil";
                ShaSoll = Info.ShaDirekt;
                if (ShaSoll == null && Info.ShaUrl != null)
                {
                    try
                    {
                        using (var a = Anfrage(Info.ShaUrl).GetResponse())
                        using (var s = new StreamReader(a.GetResponseStream())) ShaSoll = ShaAusText(s.ReadToEnd());
                    }
                    catch (WebException) { ShaSoll = null; }   // ohne .sha256: Entpacken (CRC) und Zuruecklesen pruefen trotzdem
                }
                if (ShaSoll != null) File.WriteAllText(Datei + ".sha256", ShaSoll + "  " + Info.Name + "\n");
                // schon fertig geladen?
                if (File.Exists(Datei) && new FileInfo(Datei).Length == Info.Groesse)
                {
                    Geladen = Gesamt;
                    if (ShaPasst(Datei)) { Fertig = true; return; }
                    File.Delete(Datei);
                }
                int versuche = 0;
                while (true)
                {
                    try
                    {
                        Stueck(teil);
                        break;
                    }
                    catch (WebException e)
                    {
                        if (Abbrechen) throw new OperationCanceledException();
                        var antwort = e.Response as HttpWebResponse;
                        if (antwort != null && antwort.StatusCode == (HttpStatusCode)416) { File.Delete(teil); continue; }
                        if (++versuche > 8) throw;
                        Fehler = null;
                        for (int i = 0; i < 2 * versuche && !Abbrechen; i++) Thread.Sleep(1000);   // kurz warten, dann weiter
                    }
                    catch (IOException)
                    {
                        if (Abbrechen) throw new OperationCanceledException();
                        if (++versuche > 8) throw;
                        Thread.Sleep(2000);
                    }
                }
                if (new FileInfo(teil).Length != Info.Groesse) throw new IOException(Texte.T("download_unvollstaendig"));
                if (!ShaPasst(teil)) { File.Delete(teil); throw new IOException(Texte.T("pruefsumme_falsch")); }
                if (File.Exists(Datei)) File.Delete(Datei);
                File.Move(teil, Datei);
                Fertig = true;
            }
            catch (OperationCanceledException) { Fehler = Texte.T("download_pausiert"); }
            catch (Exception e) { Fehler = Abbrechen ? Texte.T("download_pausiert") : e.Message; }
        }

        void Stueck(string teil)
        {
            long schon = File.Exists(teil) ? new FileInfo(teil).Length : 0;
            if (schon > Info.Groesse) { File.Delete(teil); schon = 0; }
            if (schon == Info.Groesse) { Geladen = schon; return; }
            var r = Anfrage(Info.Url);
            if (schon > 0) r.AddRange(schon);
            using (var a = (HttpWebResponse)r.GetResponse())
            {
                bool weiter = a.StatusCode == HttpStatusCode.PartialContent;
                if (!weiter) schon = 0;
                using (var s = a.GetResponseStream())
                using (var f = new FileStream(teil, weiter ? FileMode.Append : FileMode.Create, FileAccess.Write, FileShare.Read, 1 << 20))
                {
                    var b = new byte[1 << 16];
                    Geladen = schon;
                    var uhr = System.Diagnostics.Stopwatch.StartNew();
                    long letzt = schon; double letztZeit = 0;
                    int n;
                    while ((n = s.Read(b, 0, b.Length)) > 0)
                    {
                        if (Abbrechen) throw new OperationCanceledException();
                        f.Write(b, 0, n);
                        Geladen += n;
                        double jetzt = uhr.Elapsed.TotalSeconds;
                        if (jetzt - letztZeit >= 0.5)
                        {
                            double v = (Geladen - letzt) / (jetzt - letztZeit);
                            Tempo = Tempo <= 0 ? v : Tempo * 0.7 + v * 0.3;
                            letzt = Geladen; letztZeit = jetzt;
                        }
                    }
                }
            }
        }

        bool ShaPasst(string pfad)
        {
            if (ShaSoll == null) return true;
            Pruefen = true;
            try { return string.Equals(DateiSha(pfad, ref Geladen), ShaSoll, StringComparison.OrdinalIgnoreCase); }
            finally { Pruefen = false; Geladen = Gesamt; }
        }

        public static string DateiSha(string pfad, ref long fortschritt)
        {
            using (var f = new FileStream(pfad, FileMode.Open, FileAccess.Read, FileShare.Read, 1 << 20))
            using (var sha = System.Security.Cryptography.SHA256.Create())
            {
                var b = new byte[1 << 20];
                int n; fortschritt = 0;
                while ((n = f.Read(b, 0, b.Length)) > 0) { sha.TransformBlock(b, 0, n, null, 0); fortschritt += n; }
                sha.TransformFinalBlock(b, 0, 0);
                return Schreiber.Hex(sha.Hash);
            }
        }

        /// <summary>"abc123...  datei.img.xz" -> "abc123..." (oder null)</summary>
        public static string ShaAusText(string text)
        {
            var m = Regex.Match(text ?? "", @"\b([0-9a-fA-F]{64})\b");
            return m.Success ? m.Groups[1].Value.ToLowerInvariant() : null;
        }

        /// <summary>Pruefsumme zu einer lokalen Datei: datei.sha256 oder datei.img.xz.sha256 daneben.</summary>
        public static string ShaNeben(string bild)
        {
            foreach (var p in new[] { bild + ".sha256", Path.ChangeExtension(bild, ".sha256") })
            {
                try { if (File.Exists(p)) return ShaAusText(File.ReadAllText(p)); } catch { }
            }
            return null;
        }
    }
}
