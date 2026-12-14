// Dave-Box-Flasher – Oberflaeche im Stil der Dave Box (web/style.css): Nachtblau mit Raster,
// gelbes Logo, graue 3D-Fenster mit rot-orangem Titel, orange Hauptknoepfe.
using System;
using System.Collections.Generic;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Drawing.Text;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;
using System.Threading;
using System.Windows.Forms;

namespace DaveBoxFlasher
{
    public sealed class Oberflaeche : Form
    {
        // Farben aus web/style.css
        static readonly Color Nacht = Hex("0b1626"), Tief = Hex("10263d"), Petrol = Hex("14506a"), Orange = Hex("ff8a1f"),
            Rot = Hex("e2462b"), Gelb = Hex("ffd23f"), Grau = Hex("d8d2c4"), GrauHell = Hex("f4f0e6"), GrauDunkel = Hex("8b8475"),
            Schwarz = Hex("1b1a17"), Gruen = Hex("2f9e44"), Hellblau = Hex("bfe3f2");
        static Color Hex(string h) { return Color.FromArgb(Convert.ToInt32(h.Substring(0, 2), 16), Convert.ToInt32(h.Substring(2, 2), 16), Convert.ToInt32(h.Substring(4, 2), 16)); }

        const int B = 960, H = 680;   // logische Groesse
        float s = 1f;                 // Skalierung (DPI)
        int seite = 1;                // 1 Image, 2 Karte, 3 Schreiben, 4 Fertig
        readonly FontFamily marker;
        readonly PrivateFontCollection fonts = new PrivateFontCollection();

        // Zustand Seite 1
        volatile string suchStatus;           // Text der Suche
        ImageInfo neuestes;
        Laden laden = new Laden();
        // Bau-Karte (Entwickler): Raspberry Pi OS Lite + Voreinstellungen wie beim Imager
        public static bool StartBau;
        bool bauModus;
        // Geraet: Raspberry Pi (Image) oder Miyoo Mini Plus (FAT32 + Dave-OS-Paket)
        public static bool StartMiyoo;
        bool miyoo;
        readonly BauEinstellungen bau = new BauEinstellungen();
        string bild, bildSha;                 // gewaehlte Datei
        bool bildGeprueft;
        string gefunden;                      // schon geladene Datei im Download-Ordner

        // Seite 2
        List<Datentraeger> karten = new List<Datentraeger>();
        int gewaehlt = -1;                    // Disk-Nummer
        bool wlanAn, sicherheitsfrage;
        readonly ComboBox wlanName = new ComboBox(), wlanLand = new ComboBox();
        readonly TextBox wlanPasswort = new TextBox();
        bool pwZeigen;
        long bildGroesse = -1;
        volatile bool sucheKarten;

        // Seite 3/4
        Schreiber schreiber;
        Thread schreibThread;
        bool abbrechenFrage;

        readonly System.Windows.Forms.Timer takt = new System.Windows.Forms.Timer();
        readonly List<Bereich> bereiche = new List<Bereich>();
        Point maus = new Point(-1, -1);
        int kartenTakt;

        sealed class Bereich { public RectangleF R; public Action Klick; public bool Aktiv = true; }

        public Oberflaeche()
        {
            Text = "Dave Box – " + Texte.T("titel");
            FormBorderStyle = FormBorderStyle.FixedSingle;
            MaximizeBox = false;
            StartPosition = FormStartPosition.CenterScreen;
            SetStyle(ControlStyles.AllPaintingInWmPaint | ControlStyles.OptimizedDoubleBuffer | ControlStyles.UserPaint | ControlStyles.ResizeRedraw, true);
            BackColor = Nacht;
            KeyPreview = true;
            try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }

            marker = SchriftLaden("DaveBoxFlasher.PermanentMarker.ttf");

            using (var g = CreateGraphics())
            {
                float dpi = g.DpiX / 96f;
                var bereich = Screen.PrimaryScreen.WorkingArea;
                s = Math.Min(dpi, Math.Min((bereich.Height - 50) / (float)H, (bereich.Width - 20) / (float)B));
            }
            ClientSize = new Size((int)(B * s), (int)(H * s));

            var feldSchrift = new Font("Segoe UI", 17f * s, FontStyle.Regular, GraphicsUnit.Pixel);
            foreach (Control c in new Control[] { wlanName, wlanPasswort, wlanLand })
            {
                c.Font = feldSchrift;
                c.Visible = false;
                Controls.Add(c);
            }
            wlanName.DropDownStyle = ComboBoxStyle.DropDown;
            wlanName.MaxLength = 32;
            wlanPasswort.UseSystemPasswordChar = true;
            wlanPasswort.MaxLength = 64;
            wlanLand.DropDownStyle = ComboBoxStyle.DropDownList;
            LaenderFuellen("DE");
            try
            {
                string region = new System.Globalization.RegionInfo(System.Globalization.CultureInfo.CurrentCulture.Name).TwoLetterISORegionName;
                LaenderFuellen(region);
            }
            catch { }
            wlanName.TextChanged += delegate { Invalidate(); };
            wlanPasswort.TextChanged += delegate { Invalidate(); };

            takt.Interval = 150;
            takt.Tick += delegate { Takt(); };
            takt.Start();

            string schluessel = BauEinstellungen.SchluesselFinden();
            if (schluessel != null) bau.SchluesselLaden(schluessel);
            bauModus = StartBau;
            if (bauModus) wlanAn = true;
            miyoo = StartMiyoo && !bauModus;
            Texte.Miyoo = miyoo;
            // Suchen erst, wenn das Fenster da ist (OnHandleCreated) – sonst kann die Antwort zu frueh kommen
        }

        protected override void OnHandleCreated(EventArgs e)
        {
            base.OnHandleCreated(e);
            ImageSuchen();
            KartenSuchen();
        }

        /// <summary>Ergebnis eines Hintergrund-Threads in der Oberflaeche ausfuehren (nie, wenn das Fenster schon zu ist).</summary>
        void Spaeter(Action a)
        {
            try { if (IsHandleCreated && !IsDisposed) BeginInvoke(a); }
            catch (InvalidOperationException) { }
        }

        FontFamily SchriftLaden(string res)
        {
            try
            {
                using (var st = typeof(Oberflaeche).Assembly.GetManifestResourceStream(res))
                {
                    if (st == null) return FontFamily.GenericSansSerif;
                    var daten = new byte[st.Length];
                    st.Read(daten, 0, daten.Length);
                    IntPtr p = Marshal.AllocCoTaskMem(daten.Length);   // bleibt bis Programmende
                    Marshal.Copy(daten, 0, p, daten.Length);
                    fonts.AddMemoryFont(p, daten.Length);
                    return fonts.Families[0];
                }
            }
            catch { return FontFamily.GenericSansSerif; }
        }

        void LaenderFuellen(string wahl)
        {
            wlanLand.Items.Clear();
            int idx = 0;
            for (int i = 0; i < Texte.Laender.Length; i++)
            {
                wlanLand.Items.Add(Texte.Laender[i][0] + " – " + Texte.Laender[i][1 + Texte.Sprache]);
                if (Texte.Laender[i][0] == wahl) idx = i;
            }
            wlanLand.SelectedIndex = idx;
        }

        string LandCode { get { return wlanLand.SelectedIndex >= 0 ? Texte.Laender[wlanLand.SelectedIndex][0] : "DE"; } }

        // ================= Ablauf =================

        void ImageSuchen()
        {
            bool b = bauModus, m = miyoo;
            suchStatus = Texte.T(b ? "bau_suche" : "s1_suche");
            neuestes = null;
            gefunden = SchonGeladen(b, m);
            ThreadPool.QueueUserWorkItem(delegate
            {
                try
                {
                    var n = m ? MiyooQuelle.Neuestes() : b ? BauQuelle.Neuestes() : Laden.Neuestes();
                    Spaeter(delegate
                    {
                        if (b != bauModus || m != miyoo) return;   // inzwischen umgeschaltet
                        neuestes = n;
                        suchStatus = n == null ? Texte.T(b ? "bau_keins" : "s1_keins") : null;
                        if (n != null && gefunden != null && Path.GetFileName(gefunden) == n.Name) gefunden = null; // "Herunterladen" erkennt es selbst
                        Invalidate();
                    });
                }
                catch (Exception e)
                {
                    string fehler = e.Message;
                    Spaeter(delegate { if (b == bauModus && m == miyoo) { suchStatus = Texte.F("s1_offline", fehler); Invalidate(); } });
                }
            });
        }

        void BauUmschalten()
        {
            if (laden.Laeuft) return;
            bauModus = !bauModus;
            laden = new Laden();
            bild = null; bildSha = null; bildGroesse = -1; gewaehlt = -1;
            wlanAn = bauModus;
            FelderZeigen();
            ImageSuchen();
        }

        /// <summary>Oben umschalten: Raspberry Pi (Dave-Box-Image) oder Miyoo Mini Plus (Dave OS).</summary>
        void GeraetSetzen(bool m)
        {
            if (laden.Laeuft || m == miyoo) return;
            miyoo = m; Texte.Miyoo = m;
            bauModus = false;
            laden = new Laden();
            bild = null; bildSha = null; bildGroesse = -1; gewaehlt = -1;
            wlanAn = false;
            FelderZeigen();
            ImageSuchen();
        }

        void SchluesselWaehlen()
        {
            using (var d = new OpenFileDialog())
            {
                d.Filter = Texte.T("bau_schluesselfilter");
                d.InitialDirectory = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), ".ssh");
                if (d.ShowDialog(this) != DialogResult.OK) return;
                if (!bau.SchluesselLaden(d.FileName)) MessageBox.Show(this, Texte.T("bau_ssh_fehlt"), Text, MessageBoxButtons.OK, MessageBoxIcon.Warning);
            }
        }

        static string SchonGeladen(bool bauModus, bool miyoo)
        {
            if (miyoo)
            {
                try
                {
                    if (!Directory.Exists(Laden.Ordner)) return null;
                    return Directory.GetFiles(Laden.Ordner, MiyooQuelle.Muster).OrderByDescending(f => File.GetLastWriteTimeUtc(f)).FirstOrDefault();
                }
                catch { return null; }
            }
            if (bauModus)
            {
                try
                {
                    if (!Directory.Exists(Laden.Ordner)) return null;
                    return Directory.GetFiles(Laden.Ordner, "*-raspios-*-arm64-lite.img.xz").OrderByDescending(f => f).FirstOrDefault();
                }
                catch { return null; }
            }
            try
            {
                if (!Directory.Exists(Laden.Ordner)) return null;
                return Directory.GetFiles(Laden.Ordner, "davebox-*.img.xz").OrderByDescending(f => f).FirstOrDefault();
            }
            catch { return null; }
        }

        void LadenStarten()
        {
            if (neuestes == null || laden.Laeuft) return;
            laden.Starten(neuestes);
        }

        void DateiWaehlen()
        {
            using (var d = new OpenFileDialog())
            {
                d.Filter = Texte.T("dateifilter");
                d.InitialDirectory = Directory.Exists(Laden.Ordner) ? Laden.Ordner : Environment.GetFolderPath(Environment.SpecialFolder.UserProfile);
                if (d.ShowDialog(this) != DialogResult.OK) return;
                BildSetzen(d.FileName, Laden.ShaNeben(d.FileName), false);
            }
        }

        void BildSetzen(string pfad, string sha, bool geprueft)
        {
            bild = pfad; bildSha = sha; bildGeprueft = geprueft;
            bildGroesse = -1;
            try { bildGroesse = miyoo ? MiyooQuelle.Bedarf(pfad) : XzLeser.IstXz(pfad) ? XzLeser.EntpackteGroesse(pfad) : new FileInfo(pfad).Length; }
            catch (Exception e) { bild = null; MessageBox.Show(this, e.Message, Text, MessageBoxButtons.OK, MessageBoxIcon.Warning); }
            Invalidate();
        }

        void KartenSuchen()
        {
            if (sucheKarten) return;
            sucheKarten = true;
            string b = bild;
            ThreadPool.QueueUserWorkItem(delegate
            {
                List<Datentraeger> l;
                try { l = Datentraeger.Suchen(new[] { b, Application.ExecutablePath, laden.Datei }); }
                catch { l = new List<Datentraeger>(); }
                try
                {
                    Spaeter(delegate
                    {
                        sucheKarten = false;
                        karten = l;
                        if (!karten.Any(k => k.Nummer == gewaehlt)) { gewaehlt = -1; sicherheitsfrage = false; }
                        if (gewaehlt < 0)
                        {
                            var passend = karten.Where(k => bildGroesse <= 0 || k.Groesse >= bildGroesse).ToList();
                            if (passend.Count == 1) gewaehlt = passend[0].Nummer;
                        }
                        Invalidate();
                    });
                }
                catch { sucheKarten = false; }
            });
        }

        void WlanNetzeSuchen()
        {
            ThreadPool.QueueUserWorkItem(delegate
            {
                var netze = new List<string>();
                string aktuell = null;
                try
                {
                    foreach (var z in Netsh("wlan show interfaces").Split('\n'))
                    {
                        var m = System.Text.RegularExpressions.Regex.Match(z, @"^\s*SSID\s*:\s*(.+?)\s*$");
                        if (m.Success) { aktuell = m.Groups[1].Value; break; }
                    }
                    foreach (var z in Netsh("wlan show networks").Split('\n'))
                    {
                        var m = System.Text.RegularExpressions.Regex.Match(z, @"^SSID \d+\s*:\s*(.+?)\s*$");
                        if (m.Success && m.Groups[1].Value.Length > 0 && !netze.Contains(m.Groups[1].Value)) netze.Add(m.Groups[1].Value);
                    }
                }
                catch { }
                if (aktuell != null && !netze.Contains(aktuell)) netze.Insert(0, aktuell);
                try
                {
                    Spaeter(delegate
                    {
                        string text = wlanName.Text;
                        wlanName.Items.Clear();
                        foreach (var n in netze) wlanName.Items.Add(n);
                        if (string.IsNullOrEmpty(text) && aktuell != null) wlanName.Text = aktuell;
                    });
                }
                catch { }
            });
        }

        static string Netsh(string args)
        {
            var p = new System.Diagnostics.ProcessStartInfo("netsh", args)
            { UseShellExecute = false, RedirectStandardOutput = true, CreateNoWindow = true,
              StandardOutputEncoding = System.Text.Encoding.GetEncoding(System.Globalization.CultureInfo.CurrentCulture.TextInfo.OEMCodePage) };
            using (var pr = System.Diagnostics.Process.Start(p))
            {
                string o = pr.StandardOutput.ReadToEnd();
                pr.WaitForExit(5000);
                return o.Replace("\r", "");
            }
        }

        string WlanFehler()
        {
            if (!wlanAn) return null;
            if (wlanName.Text.Trim().Length == 0) return "";
            int n = wlanPasswort.Text.Length;
            if (n > 0 && n < 8) return Texte.T("s2_pw_kurz");
            if (n > 63 && !(n == 64 && wlanPasswort.Text.All(Uri.IsHexDigit))) return Texte.T("s2_pw_lang");
            return null;
        }

        void SchreibenStarten() { SchreibenStarten(false); }

        /// <summary>nur = true: Image ist schon auf der Karte, nur Voreinstellungen/WLAN auf bootfs schreiben.</summary>
        void SchreibenStarten(bool nur)
        {
            var karte = karten.FirstOrDefault(k => k.Nummer == gewaehlt);
            if (karte == null) return;
            sicherheitsfrage = false;
            schreiber = new Schreiber { Bild = bild, Sha256Soll = bildSha, Disk = karte.Nummer, NurVoreinstellungen = nur };
            if (miyoo)
            {
                schreiber.Bild = null; schreiber.MiyooPaket = bild;
                if (bildGeprueft) schreiber.Sha256Soll = null;   // schon beim Laden geprueft
                if (wlanAn) { schreiber.WlanName = wlanName.Text.Trim(); schreiber.WlanPasswort = wlanPasswort.Text; }
            }
            else if (bauModus)
            {
                bau.WlanName = wlanAn ? wlanName.Text.Trim() : null;
                bau.WlanPasswort = wlanAn ? wlanPasswort.Text : null;
                bau.Land = LandCode;
                schreiber.Bau = bau;
                if (neuestes != null && Path.GetFileName(bild) == neuestes.Name) schreiber.EntpacktSha = neuestes.EntpacktSha;
            }
            else if (wlanAn)
            {
                schreiber.WlanName = wlanName.Text.Trim();
                schreiber.WlanPasswort = wlanPasswort.Text;
                schreiber.WlanLand = LandCode;
            }
            string log = Path.Combine(Path.GetTempPath(), "davebox-flasher.log");
            try { File.WriteAllText(log, "Dave-Box-Flasher " + DateTime.Now + "\r\n"); } catch { }
            schreiber.Log = m => { try { File.AppendAllText(log, DateTime.Now.ToString("HH:mm:ss ") + m + "\r\n"); } catch { } };
            schreiber.Log("Karte: " + karte.Beschreibung + " (Disk " + karte.Nummer + ", " + karte.Groesse + " Bytes, Bus " + karte.Bus + ")");
            schreibThread = new Thread(schreiber.Ausfuehren) { IsBackground = true, Name = "Schreiben" };
            seite = 3;
            FelderZeigen();
            schreibThread.Start();
        }

        void Takt()
        {
            if (seite == 1 && laden.Fertig && bild == null)
            {
                BildSetzen(laden.Datei, laden.ShaSoll, laden.ShaSoll != null);
            }
            if (seite == 2 && ++kartenTakt % 14 == 0) KartenSuchen();   // ca. alle 2 s
            if (seite == 3 && schreiber != null && (schreiber.Phase == "fertig" || schreiber.Phase == "fehler"))
            {
                seite = 4;
                abbrechenFrage = false;
                System.Media.SystemSounds.Asterisk.Play();
            }
            Invalidate();
        }

        protected override void WndProc(ref Message m)
        {
            base.WndProc(ref m);
            if (m.Msg == 0x0219 && seite == 2) KartenSuchen();   // WM_DEVICECHANGE: Karte rein/raus
        }

        protected override void OnFormClosing(FormClosingEventArgs e)
        {
            if (seite == 3 && schreibThread != null && schreibThread.IsAlive)
            {
                if (MessageBox.Show(this, Texte.T("beenden_frage"), Text, MessageBoxButtons.YesNo, MessageBoxIcon.Warning, MessageBoxDefaultButton.Button2) != DialogResult.Yes)
                {
                    e.Cancel = true; return;
                }
                schreiber.Abbrechen = true;
                schreibThread.Join(5000);
            }
            laden.Abbrechen = true;
            base.OnFormClosing(e);
        }

        protected override void OnKeyDown(KeyEventArgs e)
        {
            base.OnKeyDown(e);
            if (e.KeyCode == Keys.Escape && sicherheitsfrage) { sicherheitsfrage = false; Invalidate(); }
        }

        // ================= Zeichnen =================

        Font Schrift(float px, FontStyle st = FontStyle.Regular, string fam = "Segoe UI")
        {
            return new Font(fam, px * s, st, GraphicsUnit.Pixel);
        }

        RectangleF R(float x, float y, float w, float h) { return new RectangleF(x * s, y * s, w * s, h * s); }

        protected override void OnPaint(PaintEventArgs e)
        {
            var g = e.Graphics;
            g.SmoothingMode = SmoothingMode.AntiAlias;
            g.TextRenderingHint = TextRenderingHint.AntiAliasGridFit;
            bereiche.Clear();
            Hintergrund(g);
            Logo(g);
            Schritte(g);
            var f = R(40, 168, 880, 480);
            Fenster(g, f, Texte.T("fenstertitel"));
            var innen = new RectangleF(f.X + 24 * s, f.Y + 74 * s, f.Width - 48 * s, f.Height - 96 * s);
            if (seite == 1) Seite1(g, innen);
            else if (seite == 2) Seite2(g, innen);
            else if (seite == 3) Seite3(g, innen);
            else Seite4(g, innen);
            // Lizenzen (unten rechts)
            if (!sicherheitsfrage)
            {
                var lz = new RectangleF(ClientSize.Width - 110 * s, ClientSize.Height - 26 * s, 100 * s, 20 * s);
                using (var fl = Schrift(13)) using (var b = new SolidBrush(Hellblau)) g.DrawString(Texte.T("lizenzen"), fl, b, lz);
                bereiche.Add(new Bereich { R = lz, Klick = Lizenzen });
            }
            // Bildroehren-Zeilen ganz leicht
            using (var p = new Pen(Color.FromArgb(14, 0, 0, 0)))
                for (float y = 0; y < ClientSize.Height; y += 3 * s) g.DrawLine(p, 0, y, ClientSize.Width, y);
        }

        void Hintergrund(Graphics g)
        {
            var r = ClientRectangle;
            using (var br = new LinearGradientBrush(r, Tief, Nacht, 70f)) g.FillRectangle(br, r);
            using (var pfad = new GraphicsPath())
            {
                pfad.AddEllipse(-r.Width * 0.2f, -r.Height * 0.4f, r.Width * 0.9f, r.Height * 0.9f);
                using (var br = new PathGradientBrush(pfad) { CenterColor = Color.FromArgb(80, 40, 140, 170), SurroundColors = new[] { Color.FromArgb(0, 40, 140, 170) } })
                    g.FillPath(br, pfad);
            }
            using (var pfad = new GraphicsPath())
            {
                pfad.AddEllipse(r.Width * 0.5f, r.Height * 0.55f, r.Width * 0.7f, r.Height * 0.8f);
                using (var br = new PathGradientBrush(pfad) { CenterColor = Color.FromArgb(30, 255, 138, 31), SurroundColors = new[] { Color.FromArgb(0, 255, 138, 31) } })
                    g.FillPath(br, pfad);
            }
            using (var p = new Pen(Color.FromArgb(9, 255, 255, 255)))
            {
                for (float x = 0; x < r.Width; x += 40 * s) g.DrawLine(p, x, 0, x, r.Height);
                for (float y = 0; y < r.Height; y += 40 * s) g.DrawLine(p, 0, y, r.Width, y);
            }
        }

        void Logo(Graphics g)
        {
            using (var f = Schrift(56, FontStyle.Bold, "Segoe UI Black"))
            {
                float x = 40 * s, y = 26 * s;
                // DAVE: gelb mit roten Schatten
                using (var b1 = new SolidBrush(Hex("6b1a10"))) g.DrawString("DAVE", f, b1, x + 6 * s, y + 6 * s);
                using (var b2 = new SolidBrush(Rot)) g.DrawString("DAVE", f, b2, x + 3 * s, y + 3 * s);
                using (var b3 = new SolidBrush(Gelb)) g.DrawString("DAVE", f, b3, x, y);
                float w = g.MeasureString("DAVE", f).Width;
                // BOX: Kasten, leicht gedreht
                var groesse = g.MeasureString("BOX", f);
                var zustand = g.Save();
                g.TranslateTransform(x + w + 14 * s + groesse.Width / 2, y + groesse.Height / 2 + 2 * s);
                g.RotateTransform(-3);
                var k = new RectangleF(-groesse.Width / 2 - 4 * s, -groesse.Height / 2 + 6 * s, groesse.Width + 8 * s, groesse.Height - 10 * s);
                using (var b = new SolidBrush(Rot)) g.FillRectangle(b, k.X + 6 * s, k.Y + 6 * s, k.Width, k.Height);
                using (var b = new SolidBrush(Gelb)) g.FillRectangle(b, k);
                using (var b = new SolidBrush(Nacht)) g.DrawString("BOX", f, b, -groesse.Width / 2, -groesse.Height / 2);
                g.Restore(zustand);
                // Untertitel in Filzstift-Schrift
                using (var fm = new Font(marker, 30 * s, FontStyle.Regular, GraphicsUnit.Pixel))
                using (var b = new SolidBrush(Orange))
                {
                    var z = g.Save();
                    g.TranslateTransform(x + w + groesse.Width + 50 * s, y + 22 * s);
                    g.RotateTransform(-4);
                    g.DrawString(Texte.T("titel"), fm, b, 0, 0);
                    g.Restore(z);
                }
            }
            // Sprache
            float sx = B - 40 - 2 * 62 - 8;
            Knopf(g, R(sx, 34, 62, 40), "DE", Texte.Sprache == 0, true, delegate { SpracheSetzen(0); }, 18);
            Knopf(g, R(sx + 70, 34, 62, 40), "EN", Texte.Sprache == 1, true, delegate { SpracheSetzen(1); }, 18);
        }

        void SpracheSetzen(int sp)
        {
            Texte.Sprache = sp;
            string land = LandCode;
            LaenderFuellen(land);
            Text = "Dave Box – " + Texte.T("titel");
            if (neuestes == null && suchStatus != null && suchStatus != Texte.T("s1_suche")) ImageSuchen();
            Invalidate();
        }

        void Schritte(Graphics g)
        {
            string[] namen = { Texte.T("schritt1"), Texte.T("schritt2"), Texte.T("schritt3"), Texte.T("schritt4") };
            float x0 = 40, breite = 880 / 4f;
            using (var f = Schrift(19, FontStyle.Bold))
            using (var fz = Schrift(20, FontStyle.Bold))
            {
                for (int i = 0; i < 4; i++)
                {
                    int nr = i + 1;
                    bool fertig = nr < seite || (seite == 4 && schreiber != null && schreiber.Phase == "fertig");
                    bool aktiv = nr == seite && !fertig;
                    var kreis = R(x0 + i * breite, 118, 34, 34);
                    Color fuell = aktiv ? Gelb : fertig ? Orange : Color.FromArgb(60, 255, 255, 255);
                    using (var b = new SolidBrush(fuell)) g.FillEllipse(b, kreis);
                    string z = fertig && !aktiv ? "✓" : nr.ToString();
                    using (var b = new SolidBrush(aktiv ? Nacht : fertig ? Color.White : Hellblau))
                    using (var sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
                        g.DrawString(z, fz, b, kreis, sf);
                    using (var b = new SolidBrush(aktiv ? Gelb : fertig ? Color.FromArgb(255, 200, 150) : Hellblau))
                        g.DrawString(namen[i], f, b, kreis.Right + 8 * s, kreis.Y + 5 * s);
                    if (i < 3)
                    {
                        float tw = g.MeasureString(namen[i], f).Width;
                        using (var p = new Pen(Color.FromArgb(70, 255, 255, 255), 2 * s) { DashStyle = DashStyle.Dot })
                            g.DrawLine(p, kreis.Right + 16 * s + tw, kreis.Y + kreis.Height / 2, (x0 + (i + 1) * breite - 10) * s, kreis.Y + kreis.Height / 2);
                    }
                }
            }
        }

        void Fenster(Graphics g, RectangleF r, string titel)
        {
            using (var b = new SolidBrush(Color.FromArgb(115, 0, 0, 0))) g.FillRectangle(b, r.X + 8 * s, r.Y + 8 * s, r.Width, r.Height);
            using (var b = new SolidBrush(Grau)) g.FillRectangle(b, r);
            Rahmen(g, r, GrauHell, Schwarz, 3 * s);
            var t = new RectangleF(r.X + 3 * s, r.Y + 3 * s, r.Width - 6 * s, 50 * s);
            using (var br = new LinearGradientBrush(t, Rot, Orange, 0f)) g.FillRectangle(br, t);
            using (var f = Schrift(24, FontStyle.Bold))
            {
                using (var b = new SolidBrush(Color.FromArgb(100, 0, 0, 0))) g.DrawString(titel, f, b, t.X + 15 * s, t.Y + 10 * s);
                using (var b = new SolidBrush(Color.White)) g.DrawString(titel, f, b, t.X + 14 * s, t.Y + 9 * s);
            }
            // kleines SD-Karten-Symbol rechts im Titel
            SdSymbol(g, new RectangleF(t.Right - 46 * s, t.Y + 9 * s, 26 * s, 32 * s), Color.White, Rot);
        }

        void SdSymbol(Graphics g, RectangleF r, Color c, Color kerbe)
        {
            using (var pfad = new GraphicsPath())
            {
                float k = r.Width * 0.32f;
                pfad.AddLines(new[] { new PointF(r.X + k, r.Y), new PointF(r.Right, r.Y), new PointF(r.Right, r.Bottom), new PointF(r.X, r.Bottom), new PointF(r.X, r.Y + k) });
                pfad.CloseFigure();
                using (var b = new SolidBrush(c)) g.FillPath(b, pfad);
            }
            using (var b = new SolidBrush(kerbe))
                for (int i = 0; i < 4; i++) g.FillRectangle(b, r.X + r.Width * (0.38f + i * 0.15f), r.Y + r.Height * 0.08f, r.Width * 0.09f, r.Height * 0.22f);
        }

        static void Rahmen(Graphics g, RectangleF r, Color hell, Color dunkel, float d)
        {
            using (var bh = new SolidBrush(hell))
            using (var bd = new SolidBrush(dunkel))
            {
                g.FillRectangle(bh, r.X, r.Y, r.Width, d);
                g.FillRectangle(bh, r.X, r.Y, d, r.Height);
                g.FillRectangle(bd, r.X, r.Bottom - d, r.Width, d);
                g.FillRectangle(bd, r.Right - d, r.Y, d, r.Height);
            }
        }

        bool Hover(RectangleF r) { return r.Contains(maus); }

        void Knopf(Graphics g, RectangleF r, string text, bool haupt, bool aktiv, Action klick, float px = 21, bool gefahr = false)
        {
            bereiche.Add(new Bereich { R = r, Klick = klick, Aktiv = aktiv });
            bool hover = aktiv && Hover(r);
            bool gedrueckt = hover && (MouseButtons & MouseButtons.Left) != 0;
            var rr = gedrueckt ? new RectangleF(r.X + 2 * s, r.Y + 2 * s, r.Width, r.Height) : r;
            if (!gedrueckt) using (var b = new SolidBrush(Schwarz)) g.FillRectangle(b, r.X + 2 * s, r.Y + 2 * s, r.Width, r.Height);
            Color grund = gefahr ? (hover ? Hex("f05a3c") : Rot) : haupt ? (hover ? Hex("ff9d40") : Orange) : (hover ? Hex("e6e0d2") : Grau);
            if (!aktiv) grund = haupt || gefahr ? Hex("c9b49c") : Hex("cfc9bb");
            using (var b = new SolidBrush(grund)) g.FillRectangle(b, rr);
            Color hell = gefahr ? Hex("ff9a85") : haupt ? Hex("ffc07d") : GrauHell, dunkel = gefahr ? Hex("8c2414") : haupt ? Hex("b05a10") : GrauDunkel;
            if (gedrueckt) { var x = hell; hell = dunkel; dunkel = x; }
            Rahmen(g, rr, hell, dunkel, 3 * s);
            using (var f = Schrift(px, FontStyle.Bold))
            using (var sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center, Trimming = StringTrimming.EllipsisCharacter, FormatFlags = StringFormatFlags.NoWrap })
            {
                Color tf = !aktiv ? Color.FromArgb(130, 60, 55, 50) : (haupt || gefahr) ? Color.White : Schwarz;
                if ((haupt || gefahr) && aktiv) using (var b = new SolidBrush(Color.FromArgb(100, 0, 0, 0))) g.DrawString(text, f, b, new RectangleF(rr.X + 1 * s, rr.Y + 1 * s, rr.Width, rr.Height), sf);
                using (var b = new SolidBrush(tf)) g.DrawString(text, f, b, rr, sf);
            }
        }

        float TextBlock(Graphics g, string text, RectangleF r, float px, Color farbe, FontStyle st = FontStyle.Regular)
        {
            using (var f = Schrift(px, st))
            using (var b = new SolidBrush(farbe))
            {
                var gr = g.MeasureString(text, f, (int)r.Width);
                g.DrawString(text, f, b, new RectangleF(r.X, r.Y, r.Width, Math.Max(r.Height, gr.Height + 2)));
                return gr.Height;
            }
        }

        void Balken(Graphics g, RectangleF r, double anteil, bool laeuft)
        {
            using (var b = new SolidBrush(Nacht)) g.FillRectangle(b, r);
            using (var p = new Pen(Gelb, 3 * s)) g.DrawRectangle(p, r.X, r.Y, r.Width, r.Height);
            var innen = new RectangleF(r.X + 6 * s, r.Y + 6 * s, r.Width - 12 * s, r.Height - 12 * s);
            float w = (float)(innen.Width * Math.Max(0, Math.Min(1, anteil)));
            float streifen = 18 * s, luecke = 6 * s;
            float verschub = laeuft ? (float)((Environment.TickCount / 40) % 24) * s : 0;
            var clip = g.Clip;
            g.SetClip(new RectangleF(innen.X, innen.Y, w, innen.Height));
            using (var b = new SolidBrush(Orange))
                for (float x = innen.X - 24 * s + verschub; x < innen.X + w; x += streifen + luecke) g.FillRectangle(b, x, innen.Y, streifen, innen.Height);
            g.Clip = clip;
        }

        // ---------- Seite 1: Image ----------
        void Seite1(Graphics g, RectangleF r)
        {
            FelderZeigen();
            float y = r.Y;
            bool umschalter = !bauModus;
            y += TextBlock(g, Texte.T(bauModus ? "bau_s1_titel" : "s1_titel"), new RectangleF(r.X, y, r.Width - (umschalter ? 420 * s : 0), 30 * s), 24, bauModus ? Petrol : Schwarz, FontStyle.Bold) + 8 * s;
            if (umschalter)
            {
                // Geraet waehlen: Raspberry Pi | Miyoo Mini Plus (gewaehlt = orange)
                bool frei = !laden.Laeuft;
                Knopf(g, new RectangleF(r.Right - 410 * s, r.Y - 8 * s, 190 * s, 42 * s), Texte.T("geraet_pi"), !miyoo, frei || !miyoo, delegate { GeraetSetzen(false); }, 17);
                Knopf(g, new RectangleF(r.Right - 210 * s, r.Y - 8 * s, 210 * s, 42 * s), Texte.T("geraet_miyoo"), miyoo, frei || miyoo, delegate { GeraetSetzen(true); }, 17);
                y += 6 * s;
            }
            y += TextBlock(g, Texte.T(bauModus ? "bau_s1_text" : "s1_text"), new RectangleF(r.X, y, r.Width, 50 * s), bauModus ? 16 : 18, Hex("3d382f")) + 18 * s;
            if (!laden.Laeuft && !miyoo)
            {
                // kleiner Link: Bau-Karte (Entwickler) <-> Dave Box
                var link = new RectangleF(r.X + r.Width / 2 - 150 * s, r.Bottom - 38 * s, 300 * s, 24 * s);
                using (var f = Schrift(15, FontStyle.Underline))
                using (var b = new SolidBrush(Hover(link) ? Rot : Petrol))
                using (var sf = new StringFormat { Alignment = StringAlignment.Center })
                    g.DrawString(Texte.T(bauModus ? "bau_normal" : "bau_link"), f, b, link, sf);
                bereiche.Add(new Bereich { R = link, Klick = BauUmschalten });
            }

            if (bild != null)
            {
                // fertig
                string zusatz = bildGeprueft ? Texte.T("s1_geprueft") : Texte.T("s1_ungeprueft");
                Haken(g, new RectangleF(r.X, y + 4 * s, 30 * s, 30 * s));
                y += TextBlock(g, Texte.F("s1_bereit", Path.GetFileName(bild)), new RectangleF(r.X + 42 * s, y, r.Width - 42 * s, 30 * s), 21, Schwarz, FontStyle.Bold);
                TextBlock(g, (bildGroesse > 0 ? Texte.Groesse(bildGroesse) + "  ·  " : "") + zusatz, new RectangleF(r.X + 42 * s, y + 4 * s, r.Width - 42 * s, 26 * s), 17, Hex("5d574b"));
                Knopf(g, new RectangleF(r.X, r.Bottom - 56 * s, 230 * s, 54 * s), Texte.T("s1_datei"), false, true, DateiWaehlen);
                Knopf(g, new RectangleF(r.Right - 240 * s, r.Bottom - 56 * s, 240 * s, 54 * s), Texte.T("weiter") + "  ▶", true, true, delegate { seite = 2; KartenSuchen(); if (wlanName.Items.Count == 0) WlanNetzeSuchen(); });
                return;
            }

            bool laeuft = laden.Laeuft;
            if (laeuft || (laden.Info != null && laden.Fehler != null))
            {
                double anteil = laden.Gesamt > 0 ? (double)laden.Geladen / laden.Gesamt : 0;
                Balken(g, new RectangleF(r.X, y, r.Width, 44 * s), anteil, laeuft);
                y += 56 * s;
                string zeile;
                if (laden.Pruefen) zeile = Texte.T("s1_pruefe") + "  " + (int)(anteil * 100) + " %";
                else if (laeuft)
                {
                    double rest = laden.Tempo > 0 ? (laden.Gesamt - laden.Geladen) / laden.Tempo : double.NaN;
                    zeile = Texte.F("s1_fortschritt", Texte.Groesse(laden.Geladen), Texte.Groesse(laden.Gesamt), Texte.Groesse((long)laden.Tempo), Texte.Dauer(rest));
                }
                else zeile = laden.Fehler;
                TextBlock(g, zeile, new RectangleF(r.X, y, r.Width, 30 * s), 19, Schwarz);
                if (laeuft) Knopf(g, new RectangleF(r.Right - 200 * s, r.Bottom - 56 * s, 200 * s, 54 * s), Texte.T("s1_pause"), false, !laden.Pruefen, delegate { laden.Abbrechen = true; });
                else
                {
                    Knopf(g, new RectangleF(r.X, r.Bottom - 56 * s, 230 * s, 54 * s), Texte.T("s1_datei"), false, true, DateiWaehlen);
                    Knopf(g, new RectangleF(r.Right - 240 * s, r.Bottom - 56 * s, 240 * s, 54 * s), Texte.T("s1_weiterladen"), true, true, LadenStarten);
                }
                return;
            }

            // Auswahl
            string status = suchStatus ?? (neuestes != null ? Texte.F("s1_neu", neuestes.Version, Texte.Groesse(neuestes.Groesse)) : "");
            y += TextBlock(g, status, new RectangleF(r.X, y, r.Width, 30 * s), 20, neuestes != null ? Petrol : Hex("5d574b"), neuestes != null ? FontStyle.Bold : FontStyle.Regular) + 14 * s;
            if (gefunden != null)
            {
                TextBlock(g, Texte.F("s1_gefunden", Path.GetFileName(gefunden)), new RectangleF(r.X, y + 12 * s, r.Width - 260 * s, 30 * s), 18, Schwarz);
                string gf = gefunden;
                Knopf(g, new RectangleF(r.Right - 240 * s, y, 240 * s, 48 * s), Texte.T("s1_nehmen"), false, true, delegate { BildSetzen(gf, Laden.ShaNeben(gf), Laden.ShaNeben(gf) != null); });
            }
            Knopf(g, new RectangleF(r.X, r.Bottom - 56 * s, 230 * s, 54 * s), Texte.T("s1_datei"), false, true, DateiWaehlen);
            Knopf(g, new RectangleF(r.Right - 300 * s, r.Bottom - 56 * s, 300 * s, 54 * s), "⬇  " + Texte.T("s1_laden"), true, neuestes != null, LadenStarten);
        }

        void Haken(Graphics g, RectangleF r)
        {
            using (var b = new SolidBrush(Gruen)) g.FillEllipse(b, r);
            using (var p = new Pen(Color.White, 4 * s) { StartCap = LineCap.Round, EndCap = LineCap.Round, LineJoin = LineJoin.Round })
                g.DrawLines(p, new[] { new PointF(r.X + r.Width * .25f, r.Y + r.Height * .52f), new PointF(r.X + r.Width * .43f, r.Y + r.Height * .7f), new PointF(r.X + r.Width * .76f, r.Y + r.Height * .32f) });
        }

        // ---------- Seite 2: Karte ----------
        void Seite2(Graphics g, RectangleF r)
        {
            float y = r.Y;
            y += TextBlock(g, Texte.T("s2_titel"), new RectangleF(r.X, y, r.Width, 30 * s), 24, Schwarz, FontStyle.Bold) + 6 * s;
            if (bauModus)
            {
                bool da = bau.SshSchluessel != null;
                TextBlock(g, da ? Texte.F("bau_ssh", bau.SchluesselKurz) : Texte.T("bau_ssh_fehlt"), new RectangleF(r.X, y + 8 * s, r.Width - 150 * s, 24 * s), 15, da ? Petrol : Rot, FontStyle.Bold);
                Knopf(g, new RectangleF(r.Right - 140 * s, y, 140 * s, 38 * s), Texte.T("bau_schluessel"), false, true, SchluesselWaehlen, 16);
                y += 46 * s;
            }
            else if (!wlanAn) y += TextBlock(g, Texte.T("s2_text"), new RectangleF(r.X, y, r.Width, 46 * s), 17, Hex("3d382f")) + 10 * s;
            else y += 4 * s;

            // Kartenliste
            float listeH = wlanAn ? 112 * s : 224 * s;
            var liste = new RectangleF(r.X, y, r.Width, listeH);
            using (var b = new SolidBrush(GrauHell)) g.FillRectangle(b, liste);
            Rahmen(g, liste, GrauDunkel, GrauHell, 2 * s);
            if (karten.Count == 0)
            {
                using (var f = Schrift(19))
                using (var b = new SolidBrush(Hex("5d574b")))
                using (var sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
                    g.DrawString(Texte.T("s2_leer") + Punkte(), f, b, liste, sf);
            }
            else
            {
                float zh = 54 * s, zy = liste.Y + 4 * s;
                foreach (var k in karten)
                {
                    if (zy + zh > liste.Bottom) break;
                    var zeile = new RectangleF(liste.X + 4 * s, zy, liste.Width - 8 * s, zh - 4 * s);
                    bool passt = bildGroesse <= 0 || k.Groesse >= bildGroesse;
                    bool wahl = k.Nummer == gewaehlt;
                    if (wahl) { using (var b = new SolidBrush(Hex("fff1b8"))) g.FillRectangle(b, zeile); using (var p = new Pen(Orange, 3 * s)) g.DrawRectangle(p, zeile.X, zeile.Y, zeile.Width, zeile.Height); }
                    else if (passt && Hover(zeile)) using (var b = new SolidBrush(Hex("ebe5d6"))) g.FillRectangle(b, zeile);
                    SdSymbol(g, new RectangleF(zeile.X + 12 * s, zeile.Y + 8 * s, 26 * s, 32 * s), passt ? Petrol : GrauDunkel, passt ? Gelb : Grau);
                    using (var f = Schrift(19, FontStyle.Bold))
                    using (var b = new SolidBrush(passt ? Schwarz : GrauDunkel))
                        g.DrawString(k.Name + "  ·  " + Texte.Groesse(k.Groesse), f, b, zeile.X + 52 * s, zeile.Y + 3 * s);
                    string unten = k.Bus + (k.Laufwerke.Count > 0 ? "  ·  " + string.Join(", ", k.Laufwerke) : "") + (passt ? "" : "  ·  " + Texte.T("s2_zu_klein"));
                    using (var f = Schrift(15))
                    using (var b = new SolidBrush(passt ? Hex("5d574b") : Rot))
                        g.DrawString(unten, f, b, zeile.X + 52 * s, zeile.Y + 27 * s);
                    int nr = k.Nummer;
                    if (passt) bereiche.Add(new Bereich { R = zeile, Klick = delegate { gewaehlt = nr; } });
                    zy += zh;
                }
            }
            y += listeH + 12 * s;

            // WLAN
            var box = new RectangleF(r.X, y, 28 * s, 28 * s);
            using (var b = new SolidBrush(Color.White)) g.FillRectangle(b, box);
            Rahmen(g, box, GrauDunkel, GrauHell, 2 * s);
            if (wlanAn)
                using (var p = new Pen(Schwarz, 4 * s) { StartCap = LineCap.Round, EndCap = LineCap.Round })
                    g.DrawLines(p, new[] { new PointF(box.X + 6 * s, box.Y + 15 * s), new PointF(box.X + 12 * s, box.Y + 21 * s), new PointF(box.X + 22 * s, box.Y + 7 * s) });
            var wlanZeile = new RectangleF(r.X, y, r.Width * 0.9f, 30 * s);
            TextBlock(g, Texte.T(bauModus ? "bau_wlan" : "s2_wlan"), new RectangleF(r.X + 40 * s, y + 1 * s, r.Width - 40 * s, 28 * s), 18, Schwarz, FontStyle.Bold);
            bereiche.Add(new Bereich { R = wlanZeile, Klick = delegate { wlanAn = !wlanAn; FelderZeigen(); if (wlanAn) { if (wlanName.Items.Count == 0) WlanNetzeSuchen(); wlanName.Focus(); } } });
            y += 40 * s;
            felderY = y;
            string wf = WlanFehler();
            if (wlanAn)
            {
                using (var f = Schrift(15, FontStyle.Bold))
                using (var b = new SolidBrush(Hex("3d382f")))
                {
                    g.DrawString(Texte.T("s2_wlanname"), f, b, r.X, y);
                    g.DrawString(Texte.T("s2_passwort"), f, b, r.X + 330 * s, y);
                    if (!miyoo) g.DrawString(Texte.T("s2_land"), f, b, r.X + 620 * s, y);
                }
                Knopf(g, new RectangleF(r.X + 540 * s, y + 21 * s, 70 * s, 34 * s), Texte.T("s2_zeigen"), pwZeigen, true, delegate { pwZeigen = !pwZeigen; wlanPasswort.UseSystemPasswordChar = !pwZeigen; }, 14);
                string hinweis = wf ?? (wlanPasswort.Text.Length == 0 && wlanName.Text.Trim().Length > 0 ? Texte.T("s2_pw_leer") : null);
                if (!string.IsNullOrEmpty(hinweis)) TextBlock(g, hinweis, new RectangleF(r.X, y + 60 * s, r.Width, 22 * s), 15, wf != null ? Rot : Hex("5d574b"));
            }
            FelderZeigen();

            var karte = karten.FirstOrDefault(k => k.Nummer == gewaehlt);
            Knopf(g, new RectangleF(r.X, r.Bottom - 56 * s, 200 * s, 54 * s), "◀  " + Texte.T("zurueck"), false, true, delegate { seite = 1; FelderZeigen(); });
            Knopf(g, new RectangleF(r.Right - 330 * s, r.Bottom - 56 * s, 330 * s, 54 * s), Texte.T("s2_schreiben") + "  ▶", true,
                  karte != null && wf == null && (!bauModus || bau.SshSchluessel != null), delegate { sicherheitsfrage = true; FelderZeigen(); });
            if (bauModus)
            {
                // Pi OS ist schon drauf (z. B. WLAN aendern): nur user-data/network-config/... neu schreiben
                bool bootfs = karte != null && karte.Laufwerke.Any(l => l.Contains("bootfs"));
                Knopf(g, new RectangleF(r.Right - 330 * s - 250 * s, r.Bottom - 56 * s, 236 * s, 54 * s), Texte.T("bau_nur"), false,
                      bootfs && wf == null && bau.SshSchluessel != null, delegate { SchreibenStarten(true); }, 17);
            }

            if (sicherheitsfrage && karte != null) Sicherheitsfrage(g, karte);
        }

        float felderY;

        void FelderZeigen()
        {
            bool zeigen = seite == 2 && wlanAn && !sicherheitsfrage;
            if (zeigen)
            {
                float x0 = 64 * s, y = felderY + 21 * s;
                wlanName.SetBounds((int)x0, (int)y, (int)(310 * s), 0);
                wlanPasswort.SetBounds((int)(x0 + 330 * s), (int)y, (int)(200 * s), wlanName.Height);
                wlanLand.SetBounds((int)(x0 + 620 * s), (int)y, (int)(212 * s), 0);
            }
            foreach (Control c in new Control[] { wlanName, wlanPasswort, wlanLand })
            {
                bool z = zeigen && !(c == wlanLand && miyoo);
                if (c.Visible != z) c.Visible = z;
            }
        }

        string Punkte() { return new string('.', (Environment.TickCount / 500) % 4); }

        void Sicherheitsfrage(Graphics g, Datentraeger k)
        {
            using (var b = new SolidBrush(Color.FromArgb(150, 5, 10, 20))) g.FillRectangle(b, ClientRectangle);
            bereiche.Clear();   // nur noch die Knoepfe der Frage
            var f = R(130, 180, 700, 370);
            Fenster(g, f, "⚠  " + Texte.T("s2_sicher_kurz"));
            float y = f.Y + 70 * s, x = f.X + 26 * s, w = f.Width - 52 * s;
            y += TextBlock(g, Texte.T("s2_sicher_titel"), new RectangleF(x, y, w, 30 * s), 22, Rot, FontStyle.Bold) + 6 * s;
            y += TextBlock(g, Texte.T("s2_sicher_text"), new RectangleF(x, y, w, 30 * s), 18, Schwarz) + 12 * s;
            var kasten = new RectangleF(x, y, w, 96 * s);
            using (var b = new SolidBrush(GrauHell)) g.FillRectangle(b, kasten);
            Rahmen(g, kasten, GrauDunkel, GrauHell, 2 * s);
            SdSymbol(g, new RectangleF(kasten.X + 16 * s, kasten.Y + 22 * s, 40 * s, 50 * s), Petrol, Gelb);
            TextBlock(g, k.Name, new RectangleF(kasten.X + 74 * s, kasten.Y + 10 * s, kasten.Width - 84 * s, 30 * s), 22, Schwarz, FontStyle.Bold);
            TextBlock(g, Texte.Groesse(k.Groesse) + "  ·  " + k.Bus + (k.Laufwerke.Count > 0 ? "  ·  " + string.Join(", ", k.Laufwerke) : ""),
                      new RectangleF(kasten.X + 74 * s, kasten.Y + 44 * s, kasten.Width - 84 * s, 40 * s), 18, Hex("3d382f"));
            Knopf(g, new RectangleF(x, f.Bottom - 74 * s, 200 * s, 54 * s), Texte.T("abbrechen"), false, true, delegate { sicherheitsfrage = false; FelderZeigen(); });
            Knopf(g, new RectangleF(f.Right - 26 * s - 330 * s, f.Bottom - 74 * s, 330 * s, 54 * s), Texte.T("s2_sicher_ja"), false, true, SchreibenStarten, 21, true);
        }

        // ---------- Seite 3: Schreiben ----------
        void Seite3(Graphics g, RectangleF r)
        {
            var sc = schreiber;
            float y = r.Y;
            y += TextBlock(g, Texte.T("s3_titel"), new RectangleF(r.X, y, r.Width, 30 * s), 24, Schwarz, FontStyle.Bold) + 12 * s;
            string[] phasen = { "vorbereiten", "schreiben", "pruefen", "wlan" };
            string[] namen = { Texte.T("p_vorbereiten"), Texte.T("p_schreiben"), Texte.T("p_pruefen"), Texte.T(sc.Bau != null ? "p_bau" : "p_wlan") };
            int jetzt = Array.IndexOf(phasen, sc.Phase);
            int anzahl = string.IsNullOrEmpty(sc.WlanName) && sc.Bau == null ? 3 : 4;
            float px = r.X;
            for (int i = 0; i < anzahl; i++)
            {
                var kreis = new RectangleF(px, y, 26 * s, 26 * s);
                if (i < jetzt) Haken(g, kreis);
                else
                {
                    using (var b = new SolidBrush(i == jetzt ? Orange : GrauDunkel)) g.FillEllipse(b, kreis);
                    using (var f = Schrift(15, FontStyle.Bold))
                    using (var b = new SolidBrush(Color.White))
                    using (var sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
                        g.DrawString((i + 1).ToString(), f, b, kreis, sf);
                }
                using (var f = Schrift(17, i == jetzt ? FontStyle.Bold : FontStyle.Regular))
                using (var b = new SolidBrush(i <= jetzt ? Schwarz : GrauDunkel))
                {
                    g.DrawString(namen[i], f, b, px + 32 * s, y + 2 * s);
                    px += 32 * s + g.MeasureString(namen[i], f).Width + 22 * s;
                }
            }
            y += 48 * s;

            double anteil = 0; long fertig = 0;
            if (sc.Phase == "schreiben") { fertig = Interlocked.Read(ref sc.Geschrieben); }
            else if (sc.Phase == "pruefen") { fertig = Interlocked.Read(ref sc.Geprueft); }
            else if (sc.Phase == "wlan") { fertig = sc.Gesamt; }
            if (sc.Gesamt > 0) anteil = (double)fertig / sc.Gesamt;
            Balken(g, new RectangleF(r.X, y, r.Width, 52 * s), anteil, true);
            using (var f = Schrift(22, FontStyle.Bold))
            using (var b = new SolidBrush(Color.White))
            using (var sf = new StringFormat { Alignment = StringAlignment.Center, LineAlignment = StringAlignment.Center })
            {
                var br = new RectangleF(r.X, y, r.Width, 52 * s);
                using (var sb = new SolidBrush(Color.FromArgb(160, 0, 0, 0))) g.DrawString((int)(anteil * 100) + " %", f, sb, new RectangleF(br.X + 2 * s, br.Y + 2 * s, br.Width, br.Height), sf);
                g.DrawString((int)(anteil * 100) + " %", f, b, br, sf);
            }
            y += 64 * s;
            if (sc.Phase == "schreiben" || sc.Phase == "pruefen")
            {
                Tempo(sc, fertig);
                double rest = tempo > 0 ? (sc.Gesamt - fertig) / tempo : double.NaN;
                if (sc.Phase == "schreiben") rest += sc.Gesamt / Math.Max(tempo * 1.5, 1);   // Pruefen kommt noch
                TextBlock(g, Texte.F("s3_fortschritt", Texte.Groesse(fertig), Texte.Groesse(sc.Gesamt), Texte.Groesse((long)tempo), Texte.Dauer(rest)),
                          new RectangleF(r.X, y, r.Width, 28 * s), 19, Schwarz);
            }
            y += 42 * s;
            var hinweis = new RectangleF(r.X, y, r.Width, 58 * s);
            using (var b = new SolidBrush(Hex("fff1b8"))) g.FillRectangle(b, hinweis);
            using (var p = new Pen(Orange, 2 * s)) g.DrawRectangle(p, hinweis.X, hinweis.Y, hinweis.Width, hinweis.Height);
            TextBlock(g, "⚠  " + Texte.T("s3_hinweis"), new RectangleF(hinweis.X + 12 * s, hinweis.Y + 7 * s, hinweis.Width - 24 * s, 46 * s), 16, Schwarz);

            if (abbrechenFrage)
            {
                TextBlock(g, Texte.T("s3_abbrechen_frage"), new RectangleF(r.X, r.Bottom - 50 * s, r.Width - 440 * s, 50 * s), 15, Rot, FontStyle.Bold);
                Knopf(g, new RectangleF(r.Right - 420 * s, r.Bottom - 56 * s, 200 * s, 54 * s), Texte.T("zurueck"), false, true, delegate { abbrechenFrage = false; });
                Knopf(g, new RectangleF(r.Right - 200 * s, r.Bottom - 56 * s, 200 * s, 54 * s), Texte.T("abbrechen"), false, true, delegate { sc.Abbrechen = true; abbrechenFrage = false; }, 21, true);
            }
            else Knopf(g, new RectangleF(r.Right - 200 * s, r.Bottom - 56 * s, 200 * s, 54 * s), Texte.T("abbrechen"), false, sc.Phase != "wlan", delegate { abbrechenFrage = true; });
        }

        double tempo; long tempoLetzt; double tempoZeit; string tempoPhase;
        void Tempo(Schreiber sc, long fertig)
        {
            double t = sc.Uhr.Elapsed.TotalSeconds;
            if (tempoPhase != sc.Phase) { tempoPhase = sc.Phase; tempoLetzt = fertig; tempoZeit = t; if (sc.Phase == "schreiben") tempo = 0; return; }
            if (t - tempoZeit >= 1)
            {
                double v = (fertig - tempoLetzt) / (t - tempoZeit);
                tempo = tempo <= 0 ? v : tempo * 0.8 + v * 0.2;
                tempoLetzt = fertig; tempoZeit = t;
            }
        }

        // ---------- Seite 4: Fertig / Fehler ----------
        void Seite4(Graphics g, RectangleF r)
        {
            var sc = schreiber;
            float y = r.Y;
            if (sc.Phase == "fertig")
            {
                Haken(g, new RectangleF(r.X, y, 54 * s, 54 * s));
                using (var f = new Font(marker, 38 * s, FontStyle.Regular, GraphicsUnit.Pixel))
                using (var b = new SolidBrush(Rot))
                    g.DrawString(Texte.T(sc.Bau != null ? "bau_s4_titel" : "s4_titel"), f, b, r.X + 70 * s, y - 6 * s);
                y += 74 * s;
                y += TextBlock(g, Texte.T(sc.Bau != null ? "bau_s4_text" : "s4_text"), new RectangleF(r.X, y, r.Width, 80 * s), sc.Bau != null ? 17 : 19, Schwarz) + 14 * s;
                if (sc.Bau != null) y += TextBlock(g, Texte.T("bau_s4_hostkey"), new RectangleF(r.X, y, r.Width, 40 * s), 15, Hex("5d574b")) + 8 * s;
                string wn = sc.Bau != null ? sc.Bau.WlanName : sc.WlanName;
                if (!string.IsNullOrEmpty(wn) && sc.WlanErgebnis != null)
                    y += TextBlock(g, Texte.F("s4_wlan", wn), new RectangleF(r.X, y, r.Width, 28 * s), 18, Petrol, FontStyle.Bold) + 10 * s;
                TextBlock(g, Texte.T("s4_format"), new RectangleF(r.X, y, r.Width, 44 * s), 16, Hex("5d574b"));
                Knopf(g, new RectangleF(r.X, r.Bottom - 56 * s, 240 * s, 54 * s), Texte.T("s4_nochmal"), false, true, delegate { seite = 2; gewaehlt = -1; KartenSuchen(); });
                Knopf(g, new RectangleF(r.Right - 220 * s, r.Bottom - 56 * s, 220 * s, 54 * s), Texte.T("schliessen"), true, true, Close);
            }
            else
            {
                y += TextBlock(g, "✖  " + Texte.T("s4_fehler_titel"), new RectangleF(r.X, y, r.Width, 34 * s), 26, Rot, FontStyle.Bold) + 14 * s;
                y += TextBlock(g, sc.Fehler ?? "?", new RectangleF(r.X, y, r.Width, 90 * s), 19, Schwarz) + 16 * s;
                TextBlock(g, Texte.T("s4_fehler_tipp"), new RectangleF(r.X, y, r.Width, 50 * s), 16, Hex("5d574b"));
                Knopf(g, new RectangleF(r.X, r.Bottom - 56 * s, 200 * s, 54 * s), "◀  " + Texte.T("zurueck"), false, true, delegate { seite = 2; KartenSuchen(); });
                if (sc.MiyooPaket == null && sc.Gesamt > 0 && Interlocked.Read(ref sc.Geprueft) == sc.Gesamt && (sc.Bau != null || !string.IsNullOrEmpty(sc.WlanName)))
                {
                    // Image ist geschrieben und geprueft – nur der letzte Schritt fehlt
                    Knopf(g, new RectangleF(r.Right - 380 * s, r.Bottom - 56 * s, 380 * s, 54 * s), Texte.T("bau_nachholen"), true, true, delegate
                    {
                        var alt = schreiber;
                        schreiber = new Schreiber { Disk = alt.Disk, Bau = alt.Bau, WlanName = alt.WlanName, WlanPasswort = alt.WlanPasswort,
                                                    WlanLand = alt.WlanLand, NurVoreinstellungen = true, Log = alt.Log };
                        schreibThread = new Thread(schreiber.Ausfuehren) { IsBackground = true, Name = "Schreiben" };
                        seite = 3;
                        schreibThread.Start();
                    });
                }
                else Knopf(g, new RectangleF(r.Right - 280 * s, r.Bottom - 56 * s, 280 * s, 54 * s), Texte.T("s4_wiederholen"), true, true, delegate { seite = 2; KartenSuchen(); });
            }
        }

        void Lizenzen()
        {
            MessageBox.Show(this,
                "Dave-Box-Flasher – Teil der Dave Box (GPL-3.0)\nhttps://github.com/ProD-byte/davebox\n\n" +
                "Schrift „Permanent Marker“ von Font Diner – Apache License 2.0\nhttps://www.apache.org/licenses/LICENSE-2.0\n\n" +
                "xz-Entpacker: eigene Umsetzung nach der freien xz-Spezifikation.",
                Texte.T("lizenzen"), MessageBoxButtons.OK, MessageBoxIcon.Information);
        }

        // ================= Vorschau (Bilder aller Seiten fuer Doku/Test) =================
        public static void Vorschau(string ordner)
        {
            Directory.CreateDirectory(ordner);
            for (int sp = 0; sp < 2; sp++)
            {
                Texte.Sprache = sp;
                string k = sp == 0 ? "de" : "en";
                using (var o = new Oberflaeche())
                {
                    o.takt.Stop();
                    o.StartPosition = FormStartPosition.Manual;
                    o.Location = new Point(-5000, -5000);
                    o.ShowInTaskbar = false;
                    o.Show();
                    Application.DoEvents();
                    o.suchStatus = null;
                    o.neuestes = new ImageInfo { Name = "davebox-2026-12-08.img.xz", Version = "2026.12.08", Groesse = 1480000000 };
                    o.gefunden = null;
                    o.Foto(Path.Combine(ordner, k + "-1-auswahl.png"));
                    o.bild = @"C:\Users\dave\Downloads\Dave Box\davebox-2026-12-08.img.xz"; o.bildGroesse = 4200000000; o.bildGeprueft = true;
                    o.Foto(Path.Combine(ordner, k + "-1-bereit.png"));
                    o.seite = 2;
                    o.karten = new List<Datentraeger> {
                        new Datentraeger { Nummer = 3, Name = "Generic STORAGE DEVICE", Groesse = 31914983424, Bus = "USB", Laufwerke = new List<string> { "F: (SDHC)" } },
                        new Datentraeger { Nummer = 4, Name = "SanDisk Cruzer Blade", Groesse = 4004511744, Bus = "USB", Laufwerke = new List<string> { "G:" } } };
                    o.gewaehlt = 3;
                    o.Foto(Path.Combine(ordner, k + "-2-karte.png"));
                    o.wlanAn = true; o.wlanName.Text = "FRITZ!Box 7590 XY"; o.wlanPasswort.Text = "1234567890";
                    o.Foto(Path.Combine(ordner, k + "-2-wlan.png"));
                    o.sicherheitsfrage = true;
                    o.Foto(Path.Combine(ordner, k + "-2-sicherheitsfrage.png"));
                    o.sicherheitsfrage = false;
                    o.schreiber = new Schreiber { WlanName = "FRITZ!Box 7590 XY", Gesamt = 4200000000, Geschrieben = 1730000000, Phase = "schreiben" };
                    o.seite = 3; o.tempo = 21500000; o.tempoPhase = "schreiben";
                    o.Foto(Path.Combine(ordner, k + "-3-schreiben.png"));
                    o.seite = 4; o.schreiber.Phase = "fertig"; o.schreiber.WlanErgebnis = "x";
                    o.Foto(Path.Combine(ordner, k + "-4-fertig.png"));
                    o.schreiber.Phase = "fehler"; o.schreiber.Fehler = Texte.T("vergleich_falsch");
                    o.Foto(Path.Combine(ordner, k + "-4-fehler.png"));
                    // Bau-Karte
                    o.bauModus = true; o.seite = 1; o.bild = null; o.bildGroesse = -1; o.suchStatus = null;
                    o.neuestes = new ImageInfo { Name = "2026-12-05-raspios-trixie-arm64-lite.img.xz", Version = "2026-12-05", Groesse = 562261348 };
                    o.Foto(Path.Combine(ordner, k + "-bau-1.png"));
                    o.seite = 2; o.wlanAn = true; o.bildGroesse = 3112173568;
                    o.Foto(Path.Combine(ordner, k + "-bau-2.png"));
                    o.bau.WlanName = "FRITZ!Box 7590 XY";
                    o.schreiber = new Schreiber { Bau = o.bau, Phase = "fertig", WlanErgebnis = "x", Gesamt = 1 };
                    o.seite = 4;
                    o.Foto(Path.Combine(ordner, k + "-bau-4.png"));
                    // Miyoo Mini Plus
                    o.bauModus = false; o.miyoo = true; Texte.Miyoo = true; o.seite = 1; o.bild = null; o.bildGroesse = -1; o.suchStatus = null;
                    o.neuestes = new ImageInfo { Name = "DaveOS-Miyoo.zip", Version = "2026.12.14", Groesse = 123000000 };
                    o.Foto(Path.Combine(ordner, k + "-miyoo-1.png"));
                    o.seite = 2; o.wlanAn = true; o.bildGroesse = 400000000; o.sicherheitsfrage = false;
                    o.Foto(Path.Combine(ordner, k + "-miyoo-2.png"));
                    o.schreiber = new Schreiber { MiyooPaket = "x.zip", WlanName = "FRITZ!Box 7590 XY", Gesamt = 265000000, Geschrieben = 98000000, Phase = "schreiben" };
                    o.seite = 3; o.tempo = 12500000; o.tempoPhase = "schreiben";
                    o.Foto(Path.Combine(ordner, k + "-miyoo-3.png"));
                    o.seite = 4; o.schreiber.Phase = "fertig"; o.schreiber.WlanErgebnis = "x";
                    o.Foto(Path.Combine(ordner, k + "-miyoo-4.png"));
                    o.miyoo = false; Texte.Miyoo = false;
                }
            }
        }

        void Foto(string pfad)
        {
            FelderZeigen();
            using (var bmp = new Bitmap(ClientSize.Width, ClientSize.Height))
            {
                using (var g = Graphics.FromImage(bmp))
                    OnPaint(new PaintEventArgs(g, ClientRectangle));
                FelderZeigen();
                foreach (Control c in Controls)
                    if (c.Visible) { using (var cb = new Bitmap(c.Width, c.Height)) { c.DrawToBitmap(cb, new Rectangle(0, 0, c.Width, c.Height)); using (var g = Graphics.FromImage(bmp)) g.DrawImage(cb, c.Left, c.Top); } }
                bmp.Save(pfad, System.Drawing.Imaging.ImageFormat.Png);
            }
        }

        // ================= Maus =================
        protected override void OnMouseMove(MouseEventArgs e) { base.OnMouseMove(e); maus = e.Location; Cursor = bereiche.Any(b => b.Aktiv && b.R.Contains(maus)) ? Cursors.Hand : Cursors.Default; }
        protected override void OnMouseLeave(EventArgs e) { base.OnMouseLeave(e); maus = new Point(-1, -1); Invalidate(); }
        protected override void OnMouseDown(MouseEventArgs e) { base.OnMouseDown(e); Invalidate(); }
        protected override void OnMouseUp(MouseEventArgs e)
        {
            base.OnMouseUp(e);
            if (e.Button != MouseButtons.Left) return;
            // von hinten: zuletzt gezeichnet liegt oben
            for (int i = bereiche.Count - 1; i >= 0; i--)
            {
                var b = bereiche[i];
                if (!b.R.Contains(e.Location)) continue;
                if (b.Aktiv && b.Klick != null) b.Klick();
                break;
            }
            Invalidate();
        }
    }
}
