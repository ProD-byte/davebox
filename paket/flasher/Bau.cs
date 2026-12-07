// Dave-Box-Flasher – Bau-Karte: offizielles Raspberry Pi OS Lite (64 bit, Trixie) mit Voreinstellungen
// wie beim Raspberry Pi Imager (cloud-init: user-data, network-config, meta-data auf bootfs).
// Daraus richtet werkzeuge/pi/image/einrichten.sh per SSH die Dave Box ein.
using System;
using System.Collections.Generic;
using System.IO;
using System.Net;
using System.Security.Cryptography;
using System.Text;
using System.Web.Script.Serialization;

namespace DaveBoxFlasher
{
    public sealed class BauEinstellungen
    {
        public string Hostname = "davebox";
        public string Benutzer = "dave";
        public string SshSchluessel;          // Inhalt der .pub-Datei (eine Zeile)
        public string SshDatei;               // woher (zur Anzeige)
        public string WlanName, WlanPasswort; // vom Nutzer selbst eingetippt
        public string Land = "DE";
        public string Zeitzone = "Europe/Berlin";
        public string Tastatur = "de";

        /// <summary>Oeffentlicher Schluessel fuer "ssh davebox": IdentityFile aus ~/.ssh/config, sonst id_ed25519.pub.</summary>
        public static string SchluesselFinden()
        {
            string ssh = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.UserProfile), ".ssh");
            var kandidaten = new List<string>();
            try
            {
                string cfg = Path.Combine(ssh, "config");
                if (File.Exists(cfg))
                {
                    bool imBlock = false;
                    foreach (var roh in File.ReadAllLines(cfg))
                    {
                        string z = roh.Trim();
                        if (z.StartsWith("Host ", StringComparison.OrdinalIgnoreCase))
                            imBlock = Array.IndexOf(z.Substring(5).Split(new[] { ' ', '\t' }, StringSplitOptions.RemoveEmptyEntries), "davebox") >= 0;
                        else if (imBlock && z.StartsWith("IdentityFile", StringComparison.OrdinalIgnoreCase))
                        {
                            string p = z.Substring(12).Trim().Trim('"');
                            if (p.StartsWith("~")) p = Environment.GetFolderPath(Environment.SpecialFolder.UserProfile) + p.Substring(1);
                            kandidaten.Add(p.Replace('/', '\\') + ".pub");
                        }
                    }
                }
            }
            catch { }
            foreach (var n in new[] { "id_ed25519.pub", "id_ecdsa.pub", "id_rsa.pub" }) kandidaten.Add(Path.Combine(ssh, n));
            foreach (var k in kandidaten)
                if (SchluesselGueltig(Lesen(k))) return k;
            return null;
        }

        static string Lesen(string pfad) { try { return File.Exists(pfad) ? File.ReadAllText(pfad).Trim() : null; } catch { return null; } }

        public static bool SchluesselGueltig(string s)
        {
            if (string.IsNullOrEmpty(s) || s.Contains("\n") || s.Contains("PRIVATE")) return false;
            return s.StartsWith("ssh-ed25519 ") || s.StartsWith("ssh-rsa ") || s.StartsWith("ecdsa-sha2-") || s.StartsWith("sk-ssh-ed25519");
        }

        public bool SchluesselLaden(string pfad)
        {
            string s = Lesen(pfad);
            if (!SchluesselGueltig(s)) return false;
            SshSchluessel = s; SshDatei = pfad;
            return true;
        }

        /// <summary>Kurzform zur Anzeige: Typ + Ende + Kommentar.</summary>
        public string SchluesselKurz
        {
            get
            {
                if (SshSchluessel == null) return "–";
                var t = SshSchluessel.Split(' ');
                string ende = t.Length > 1 && t[1].Length > 10 ? "…" + t[1].Substring(t[1].Length - 10) : "";
                return t[0] + " " + ende + (t.Length > 2 ? " " + t[2] : "");
            }
        }

        static string Q(string s) { return "\"" + (s ?? "").Replace("\\", "\\\\").Replace("\"", "\\\"") + "\""; }

        /// <summary>Dateien fuer bootfs (Name -> Inhalt), wie der Raspberry Pi Imager sie fuer cloud-init schreibt.</summary>
        public Dictionary<string, string> Dateien()
        {
            if (!SchluesselGueltig(SshSchluessel)) throw new InvalidOperationException("Kein SSH-Schluessel");
            var d = new Dictionary<string, string>();
            var u = new StringBuilder();
            u.Append("#cloud-config\n");
            u.Append("# Dave Box: Bau-Karte vom Dave-Box-Flasher (wie Raspberry Pi Imager)\n");
            u.Append("hostname: ").Append(Hostname).Append('\n');
            u.Append("manage_etc_hosts: true\n");
            u.Append("packages:\n- avahi-daemon\n");
            u.Append("apt:\n  conf: |\n    Acquire {\n      Check-Date \"false\";\n    };\n\n");
            u.Append("timezone: ").Append(Zeitzone).Append('\n');
            u.Append("keyboard:\n  model: pc105\n  layout: ").Append(Q(Tastatur)).Append("\n\n");
            u.Append("users:\n");
            u.Append("- name: ").Append(Benutzer).Append('\n');
            u.Append("  groups: users,adm,dialout,audio,netdev,video,plugdev,cdrom,games,input,gpio,spi,i2c,render,sudo\n");
            u.Append("  shell: /bin/bash\n");
            u.Append("  lock_passwd: true\n");                     // kein Passwort: Anmeldung nur mit Schluessel
            u.Append("  ssh_authorized_keys:\n    - ").Append(SshSchluessel).Append('\n');
            u.Append("  sudo: ALL=(ALL) NOPASSWD:ALL\n\n");
            u.Append("enable_ssh: true\n");
            u.Append("ssh_pwauth: false\n\n");
            // Rueckfallebene, falls das rpi-Modul enable_ssh nicht kennt
            u.Append("runcmd:\n- [ systemctl, enable, --now, ssh ]\n");
            d["user-data"] = u.ToString();

            var n = new StringBuilder();
            n.Append("network:\n  version: 2\n");
            if (!string.IsNullOrEmpty(WlanName))
            {
                n.Append("  wifis:\n    renderer: NetworkManager\n    wlan0:\n      dhcp4: true\n");
                n.Append("      regulatory-domain: ").Append(Q(Land)).Append('\n');
                n.Append("      access-points:\n        ").Append(Q(WlanName)).Append(":\n");
                // wie der Imager: nicht das Kennwort, sondern der daraus berechnete WPA-Schluessel (PBKDF2)
                if (!string.IsNullOrEmpty(WlanPasswort)) n.Append("          password: ").Append(Q(Psk(WlanPasswort, WlanName))).Append('\n');
                n.Append("      optional: true\n");
            }
            d["network-config"] = n.ToString();
            d["meta-data"] = "instance-id: davebox-bau-" + DateTime.UtcNow.ToString("yyyyMMddHHmmss") + "\n";
            d["ssh"] = "";   // alte Pi-OS-Art, SSH einzuschalten (schadet nicht)
            return d;
        }

        /// <summary>cmdline.txt: WLAN-Land anhaengen (wie der Imager), eine Zeile bleibt eine Zeile.</summary>
        public string Cmdline(string alt)
        {
            string z = (alt ?? "").Replace("\r", "").Split('\n')[0].TrimEnd();
            z = System.Text.RegularExpressions.Regex.Replace(z, @"\s*cfg80211\.ieee80211_regdom=\S*", "");
            return z + " cfg80211.ieee80211_regdom=" + Land + "\n";
        }

        /// <summary>WPA-PSK = PBKDF2-HMAC-SHA1(Kennwort, SSID, 4096, 32 Bytes) als Hex (wie wpa_passphrase).
        /// Eigene Umsetzung, weil Rfc2898DeriveBytes Salze unter 8 Bytes (kurze SSIDs) ablehnt.</summary>
        public static string Psk(string passwort, string ssid)
        {
            if (passwort.Length == 64 && System.Linq.Enumerable.All(passwort, Uri.IsHexDigit)) return passwort.ToLowerInvariant();
            var schluessel = Encoding.UTF8.GetBytes(passwort);
            var salz = Encoding.UTF8.GetBytes(ssid);
            var aus = new byte[32];
            using (var h = new HMACSHA1(schluessel))
            {
                for (int block = 1; block * 20 - 20 < 32; block++)
                {
                    var s = new byte[salz.Length + 4];
                    Array.Copy(salz, s, salz.Length);
                    s[salz.Length] = (byte)(block >> 24); s[salz.Length + 1] = (byte)(block >> 16);
                    s[salz.Length + 2] = (byte)(block >> 8); s[salz.Length + 3] = (byte)block;
                    var u = h.ComputeHash(s);
                    var t = (byte[])u.Clone();
                    for (int i = 1; i < 4096; i++)
                    {
                        u = h.ComputeHash(u);
                        for (int j = 0; j < t.Length; j++) t[j] ^= u[j];
                    }
                    Array.Copy(t, 0, aus, (block - 1) * 20, Math.Min(20, 32 - (block - 1) * 20));
                }
            }
            return Schreiber.Hex(aus);
        }
    }

    public static class BauQuelle
    {
        public static string Liste = "https://downloads.raspberrypi.com/os_list_imagingutility_v4.json";

        /// <summary>Raspberry Pi OS Lite (64 bit) aus der offiziellen Imager-Liste (mit cloud-init).</summary>
        public static ImageInfo Neuestes()
        {
            var r = Laden.Anfrage(Liste);   // setzt auch TLS 1.2/1.3
            string json;
            using (var a = r.GetResponse())
            using (var s = new StreamReader(a.GetResponseStream())) json = s.ReadToEnd();
            var js = new JavaScriptSerializer { MaxJsonLength = 64 << 20 };
            var wurzel = js.DeserializeObject(json) as Dictionary<string, object>;
            var gefunden = Suchen(wurzel != null && wurzel.ContainsKey("os_list") ? wurzel["os_list"] as object[] : null);
            if (gefunden == null) return null;
            string url = gefunden["url"] as string;
            var info = new ImageInfo
            {
                Name = Path.GetFileName(new Uri(url).AbsolutePath),
                Url = url,
                Groesse = Convert.ToInt64(gefunden["image_download_size"]),
                Version = gefunden.ContainsKey("release_date") ? gefunden["release_date"] as string ?? "" : "",
                ShaUrl = url + ".sha256",
                EntpacktSha = gefunden.ContainsKey("extract_sha256") ? gefunden["extract_sha256"] as string : null,
                EntpacktGroesse = gefunden.ContainsKey("extract_size") ? Convert.ToInt64(gefunden["extract_size"]) : 0,
            };
            string dl = gefunden.ContainsKey("image_download_sha256") ? gefunden["image_download_sha256"] as string : null;
            if (!string.IsNullOrEmpty(dl)) { info.ShaUrl = null; info.ShaDirekt = dl; }
            return info;
        }

        static Dictionary<string, object> Suchen(object[] liste)
        {
            if (liste == null) return null;
            foreach (var o in liste)
            {
                var e = o as Dictionary<string, object>;
                if (e == null) continue;
                if (e.ContainsKey("subitems"))
                {
                    var f = Suchen(e["subitems"] as object[]);
                    if (f != null) return f;
                    continue;
                }
                string url = e.ContainsKey("url") ? e["url"] as string ?? "" : "";
                string init = e.ContainsKey("init_format") ? e["init_format"] as string ?? "" : "";
                if (url.Contains("/raspios_lite_arm64/") && url.EndsWith(".img.xz") && init.StartsWith("cloudinit")) return e;
            }
            return null;
        }
    }
}
