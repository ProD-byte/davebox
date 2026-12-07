// Dave-Box-Flasher – eigener xz-Entpacker (nur LZMA2, wie es "xz" erzeugt; auch mehrere Bloecke/Streams).
// Nach der freien xz-Spezifikation geschrieben (https://tukaani.org/xz/xz-file-format.txt), ohne fremden Code.
using System;
using System.IO;
using System.Security.Cryptography;

namespace DaveBoxFlasher
{
    /// <summary>Liest eine .xz-Datei und liefert die entpackten Bytes. Prueft CRC32/CRC64 jedes Blocks.</summary>
    public sealed class XzLeser
    {
        readonly Stream ein;
        readonly Lzma2 lzma = new Lzma2();
        int pruefTyp;           // 0 keine, 1 CRC32, 4 CRC64, 10 SHA-256
        bool imBlock, ende;
        long blockAus;          // entpackte Bytes im aktuellen Block
        uint crc32; ulong crc64; SHA256 sha;

        public XzLeser(Stream ein)
        {
            this.ein = ein;
            StreamKopfLesen();
        }

        public static bool IstXz(string pfad)
        {
            using (var f = File.OpenRead(pfad))
            {
                var k = new byte[6];
                return f.Read(k, 0, 6) == 6 && k[0] == 0xFD && k[1] == 0x37 && k[2] == 0x7A && k[3] == 0x58 && k[4] == 0x5A && k[5] == 0;
            }
        }

        /// <summary>Entpackte Groesse aus dem Index am Dateiende (ohne zu entpacken).</summary>
        public static long EntpackteGroesse(string pfad)
        {
            using (var f = File.OpenRead(pfad))
            {
                long pos = f.Length, summe = 0;
                var b4 = new byte[4];
                while (pos > 0)
                {
                    // Stream-Padding (Nullen, Vielfache von 4) rueckwaerts ueberspringen
                    while (true)
                    {
                        if (pos < 12) throw new InvalidDataException("xz: Ende kaputt");
                        f.Position = pos - 4; Voll(f, b4, 4);
                        if (b4[0] == 0 && b4[1] == 0 && b4[2] == 0 && b4[3] == 0) pos -= 4; else break;
                    }
                    var fuss = new byte[12];
                    f.Position = pos - 12; Voll(f, fuss, 12);
                    if (fuss[10] != (byte)'Y' || fuss[11] != (byte)'Z') throw new InvalidDataException("xz: Fusszeile fehlt");
                    long indexGroesse = ((long)BitConverter.ToUInt32(fuss, 4) + 1) * 4;
                    var index = new byte[indexGroesse];
                    f.Position = pos - 12 - indexGroesse; Voll(f, index, (int)indexGroesse);
                    if (index[0] != 0) throw new InvalidDataException("xz: Index fehlt");
                    int i = 1;
                    long anzahl = (long)VarInt(index, ref i), bloecke = 0;
                    for (long n = 0; n < anzahl; n++)
                    {
                        long ungepolstert = (long)VarInt(index, ref i);
                        summe += (long)VarInt(index, ref i);
                        bloecke += (ungepolstert + 3) & ~3L;
                    }
                    pos = pos - 12 - indexGroesse - bloecke - 12;
                }
                return summe;
            }
        }

        static ulong VarInt(byte[] b, ref int i)
        {
            ulong w = 0; int s = 0;
            while (true)
            {
                byte x = b[i++];
                w |= (ulong)(x & 0x7F) << s;
                if ((x & 0x80) == 0) return w;
                s += 7;
                if (s > 63) throw new InvalidDataException("xz: Zahl zu lang");
            }
        }

        static void Voll(Stream s, byte[] b, int n)
        {
            int o = 0;
            while (o < n)
            {
                int r = s.Read(b, o, n - o);
                if (r <= 0) throw new EndOfStreamException("xz: Datei zu kurz");
                o += r;
            }
        }

        byte[] Lies(int n) { var b = new byte[n]; Voll(ein, b, n); return b; }

        void StreamKopfLesen()
        {
            var k = Lies(12);
            if (k[0] != 0xFD || k[1] != 0x37 || k[2] != 0x7A || k[3] != 0x58 || k[4] != 0x5A || k[5] != 0)
                throw new InvalidDataException("Keine xz-Datei");
            if (Crc.Crc32(k, 6, 2) != BitConverter.ToUInt32(k, 8)) throw new InvalidDataException("xz: Kopf beschaedigt");
            pruefTyp = k[7] & 0x0F;
            if (pruefTyp != 0 && pruefTyp != 1 && pruefTyp != 4 && pruefTyp != 10)
                throw new InvalidDataException("xz: unbekannte Pruefsumme " + pruefTyp);
        }

        /// <summary>Liest bis zu n entpackte Bytes; 0 = Ende.</summary>
        public int Lesen(byte[] ziel, int off, int n)
        {
            int gesamt = 0;
            while (n > 0 && !ende)
            {
                if (!imBlock)
                {
                    if (!BlockStarten()) continue;
                }
                int r = lzma.Lesen(ein, ziel, off, n);
                if (r == 0)
                {
                    BlockBeenden();
                    continue;
                }
                Pruefen(ziel, off, r);
                blockAus += r; off += r; n -= r; gesamt += r;
            }
            return gesamt;
        }

        void Pruefen(byte[] b, int off, int n)
        {
            if (pruefTyp == 1) crc32 = Crc.Crc32Weiter(crc32, b, off, n);
            else if (pruefTyp == 4) crc64 = Crc.Crc64Weiter(crc64, b, off, n);
            else if (pruefTyp == 10) sha.TransformBlock(b, off, n, null, 0);
        }

        long blockKomprimiertStart;
        /// <summary>true = Block begonnen; false = Index/Stream-Ende verarbeitet.</summary>
        bool BlockStarten()
        {
            int g = ein.ReadByte();
            if (g < 0) throw new EndOfStreamException("xz: Datei zu kurz");
            if (g == 0) { IndexUndFussLesen(); return false; }
            int groesse = (g + 1) * 4;
            var kopf = new byte[groesse];
            kopf[0] = (byte)g;
            var rest = Lies(groesse - 1);
            Array.Copy(rest, 0, kopf, 1, groesse - 1);
            if (Crc.Crc32(kopf, 0, groesse - 4) != BitConverter.ToUInt32(kopf, groesse - 4))
                throw new InvalidDataException("xz: Blockkopf beschaedigt");
            int flags = kopf[1];
            if ((flags & 0x3C) != 0) throw new InvalidDataException("xz: unbekannte Blockflags");
            int filter = (flags & 3) + 1, i = 2;
            if ((flags & 0x40) != 0) VarInt(kopf, ref i);
            if ((flags & 0x80) != 0) VarInt(kopf, ref i);
            int dictByte = -1;
            for (int f = 0; f < filter; f++)
            {
                ulong id = VarInt(kopf, ref i);
                int propGroesse = (int)VarInt(kopf, ref i);
                if (id != 0x21 || propGroesse != 1 || f != filter - 1)
                    throw new InvalidDataException("xz: Filter " + id + " wird nicht unterstuetzt (nur LZMA2)");
                dictByte = kopf[i++];
            }
            lzma.Neu(dictByte);
            imBlock = true; blockAus = 0;
            crc32 = 0; crc64 = 0;
            if (pruefTyp == 10) { sha = SHA256.Create(); }
            blockKomprimiertStart = lzma.GelesenGesamt;
            return true;
        }

        void BlockBeenden()
        {
            long komprimiert = lzma.GelesenGesamt - blockKomprimiertStart;
            int polster = (int)((4 - (komprimiert & 3)) & 3);
            var p = Lies(polster);
            foreach (var x in p) if (x != 0) throw new InvalidDataException("xz: Blockpolster nicht null");
            if (pruefTyp == 1)
            {
                if (BitConverter.ToUInt32(Lies(4), 0) != crc32) throw new InvalidDataException("xz: CRC32 falsch – Image beschaedigt");
            }
            else if (pruefTyp == 4)
            {
                if (BitConverter.ToUInt64(Lies(8), 0) != crc64) throw new InvalidDataException("xz: CRC64 falsch – Image beschaedigt");
            }
            else if (pruefTyp == 10)
            {
                sha.TransformFinalBlock(new byte[0], 0, 0);
                var soll = Lies(32);
                for (int i = 0; i < 32; i++) if (soll[i] != sha.Hash[i]) throw new InvalidDataException("xz: SHA-256 falsch – Image beschaedigt");
            }
            imBlock = false;
        }

        void IndexUndFussLesen()
        {
            // Index: Anzahl, je Block (ungepolstert, entpackt), Polster, CRC32 – nur ueberlesen (Bloecke sind schon geprueft)
            var ms = new MemoryStream();
            ms.WriteByte(0);
            ulong anzahl = VarIntStrom(ms);
            for (ulong n = 0; n < anzahl; n++) { VarIntStrom(ms); VarIntStrom(ms); }
            while (ms.Length % 4 != 0) { int b = ein.ReadByte(); if (b != 0) throw new InvalidDataException("xz: Indexpolster"); ms.WriteByte(0); }
            var arr = ms.ToArray();
            if (Crc.Crc32(arr, 0, arr.Length) != BitConverter.ToUInt32(Lies(4), 0)) throw new InvalidDataException("xz: Index beschaedigt");
            var fuss = Lies(12);
            if (fuss[10] != (byte)'Y' || fuss[11] != (byte)'Z') throw new InvalidDataException("xz: Fusszeile fehlt");
            // weiterer Stream (verkettete .xz)? Polster aus Nullen ueberspringen
            while (true)
            {
                var b4 = new byte[4];
                int r = 0;
                while (r < 4) { int x = ein.Read(b4, r, 4 - r); if (x <= 0) break; r += x; }
                if (r == 0) { ende = true; return; }
                if (r < 4) throw new InvalidDataException("xz: Rest am Ende");
                if (b4[0] == 0 && b4[1] == 0 && b4[2] == 0 && b4[3] == 0) continue;
                var k = new byte[12];
                Array.Copy(b4, k, 4);
                var rest = Lies(8);
                Array.Copy(rest, 0, k, 4, 8);
                if (k[0] != 0xFD || k[1] != 0x37 || k[2] != 0x7A || k[3] != 0x58 || k[4] != 0x5A || k[5] != 0)
                    throw new InvalidDataException("xz: Muell nach dem Ende");
                if (Crc.Crc32(k, 6, 2) != BitConverter.ToUInt32(k, 8)) throw new InvalidDataException("xz: Kopf beschaedigt");
                pruefTyp = k[7] & 0x0F;
                return;
            }
        }

        ulong VarIntStrom(MemoryStream ms)
        {
            ulong w = 0; int s = 0;
            while (true)
            {
                int x = ein.ReadByte();
                if (x < 0) throw new EndOfStreamException("xz: Index zu kurz");
                ms.WriteByte((byte)x);
                w |= (ulong)(x & 0x7F) << s;
                if ((x & 0x80) == 0) return w;
                s += 7;
                if (s > 63) throw new InvalidDataException("xz: Zahl zu lang");
            }
        }
    }

    /// <summary>LZMA2-Dekoder (Chunks aus LZMA- und Rohdaten) mit eigenem LZMA-Kern.</summary>
    sealed class Lzma2
    {
        // Woerterbuch (Ringpuffer)
        byte[] dict = new byte[0];
        int dictPos, dictVoll;
        long pos;                    // Position seit dem letzten Woerterbuch-Reset (fuer lp/pb)
        public long GelesenGesamt;   // komprimierte Bytes, die dieser Dekoder gelesen hat

        // aktueller Chunk
        int chunkRest;               // noch auszugebende Bytes im Chunk
        bool chunkRoh, blockEnde, ersterChunk = true, propsDa;
        byte[] einPuffer = new byte[65536 + 16];
        int einPos, einLaenge;

        // LZMA-Zustand
        int lc, lp, pb;
        ushort[] p = new ushort[0];
        int state;
        uint rep0, rep1, rep2, rep3;
        int restLaenge;              // Rest einer Kopie, die ueber das Chunkende ging
        uint range, code;

        // Wahrscheinlichkeits-Tabellen (Offsets in p)
        const int NS = 12;
        int oIsMatch, oIsRep, oIsRepG0, oIsRepG1, oIsRepG2, oIsRep0Long, oPosSlot, oSpecPos, oAlign, oLen, oRepLen, oLit;
        const int LenChoice = 0, LenChoice2 = 1, LenLow = 2, LenMid = 2 + 16 * 8, LenHigh = 2 + 16 * 8 * 2, LenGroesse = 2 + 16 * 8 * 2 + 256;

        public void Neu(int dictByte)
        {
            if (dictByte > 40) throw new InvalidDataException("xz: Woerterbuch zu gross");
            long groesse = dictByte == 40 ? 0xFFFFFFFFL : ((2L | (dictByte & 1)) << (dictByte / 2 + 11));
            if (groesse > (1L << 30)) throw new InvalidDataException("xz: Woerterbuch ueber 1 GB");
            if (groesse < 4096) groesse = 4096;
            if (dict.Length != groesse) dict = new byte[groesse];
            dictPos = 0; dictVoll = 0; pos = 0;
            chunkRest = 0; blockEnde = false; ersterChunk = true; propsDa = false; restLaenge = 0;
        }

        static void Voll(Stream s, byte[] b, int o, int n)
        {
            while (n > 0)
            {
                int r = s.Read(b, o, n);
                if (r <= 0) throw new EndOfStreamException("xz: Datei zu kurz");
                o += r; n -= r;
            }
        }

        int ByteLesen(Stream s)
        {
            int b = s.ReadByte();
            if (b < 0) throw new EndOfStreamException("xz: Datei zu kurz");
            GelesenGesamt++;
            return b;
        }

        /// <summary>Liefert entpackte Bytes des laufenden Blocks; 0 = Blockende.</summary>
        public int Lesen(Stream s, byte[] ziel, int off, int n)
        {
            int gesamt = 0;
            while (n > 0)
            {
                if (chunkRest == 0)
                {
                    if (blockEnde || !ChunkStarten(s)) { blockEnde = true; break; }
                    continue;
                }
                int r;
                if (chunkRoh)
                {
                    r = Math.Min(n, chunkRest);
                    Voll(s, ziel, off, r);
                    GelesenGesamt += r;
                    for (int i = 0; i < r; i++) Setzen(ziel[off + i]);
                }
                else
                {
                    r = Dekodieren(ziel, off, Math.Min(n, chunkRest));
                }
                chunkRest -= r; off += r; n -= r; gesamt += r;
                if (chunkRest == 0 && !chunkRoh)
                {
                    if (einLaenge - einPos > 1 || code != 0) throw new InvalidDataException("xz: LZMA-Daten beschaedigt");
                }
            }
            return gesamt;
        }

        bool ChunkStarten(Stream s)
        {
            int c = ByteLesen(s);
            if (c == 0) return false;
            if (c == 1 || c == 2)
            {
                if (c == 1) { dictPos = 0; dictVoll = 0; pos = 0; }
                else if (ersterChunk) throw new InvalidDataException("xz: erster Chunk ohne Reset");
                chunkRest = ((ByteLesen(s) << 8) | ByteLesen(s)) + 1;
                chunkRoh = true; ersterChunk = false;
                return true;
            }
            if (c < 0x80) throw new InvalidDataException("xz: ungueltiger LZMA2-Chunk");
            int reset = (c >> 5) & 3;
            int unpacked = ((c & 0x1F) << 16) + (ByteLesen(s) << 8) + ByteLesen(s) + 1;
            int packed = (ByteLesen(s) << 8) + ByteLesen(s) + 1;
            if (reset == 3) { dictPos = 0; dictVoll = 0; pos = 0; }
            else if (ersterChunk) throw new InvalidDataException("xz: erster Chunk ohne Reset");
            if (reset >= 2)
            {
                int props = ByteLesen(s);
                if (props > 224) throw new InvalidDataException("xz: LZMA-Eigenschaften ungueltig");
                pb = props / 45; props %= 45; lp = props / 9; lc = props % 9;
                if (lc + lp > 4) throw new InvalidDataException("xz: lc+lp > 4");
                propsDa = true;
            }
            else if (!propsDa) throw new InvalidDataException("xz: LZMA ohne Eigenschaften");
            if (reset >= 1) ZustandZuruecksetzen();
            ersterChunk = false;
            Voll(s, einPuffer, 0, packed);
            GelesenGesamt += packed;
            einPos = 0; einLaenge = packed;
            // Bereichsdekoder starten (jeder LZMA-Chunk beginnt neu)
            if (packed < 5 || einPuffer[0] != 0) throw new InvalidDataException("xz: LZMA-Chunk beschaedigt");
            range = 0xFFFFFFFF; code = 0;
            for (int i = 1; i < 5; i++) code = (code << 8) | einPuffer[i];
            einPos = 5;
            chunkRest = unpacked; chunkRoh = false;
            return true;
        }

        void ZustandZuruecksetzen()
        {
            oIsMatch = 0;
            oIsRep = oIsMatch + (NS << 4);
            oIsRepG0 = oIsRep + NS; oIsRepG1 = oIsRepG0 + NS; oIsRepG2 = oIsRepG1 + NS;
            oIsRep0Long = oIsRepG2 + NS;
            oPosSlot = oIsRep0Long + (NS << 4);
            oSpecPos = oPosSlot + 4 * 64;
            oAlign = oSpecPos + 115;
            oLen = oAlign + 16;
            oRepLen = oLen + LenGroesse;
            oLit = oRepLen + LenGroesse;
            int n = oLit + 0x300 * (1 << (lc + lp));
            if (p.Length != n) p = new ushort[n];
            for (int i = 0; i < n; i++) p[i] = 1024;
            state = 0; rep0 = rep1 = rep2 = rep3 = 0; restLaenge = 0;
        }

        // ---------- Woerterbuch ----------
        void Setzen(byte b)
        {
            dict[dictPos++] = b;
            if (dictPos == dict.Length) dictPos = 0;
            if (dictVoll < dict.Length) dictVoll++;
            pos++;
        }

        byte Holen(uint abstand) // abstand >= 1
        {
            int i = dictPos - (int)abstand;
            if (i < 0) i += dict.Length;
            return dict[i];
        }

        // ---------- Bereichsdekoder ----------
        int Bit(int i)
        {
            if (range < (1u << 24))
            {
                range <<= 8;
                code = (code << 8) | EinByte();
            }
            uint w = p[i];
            uint bound = (range >> 11) * w;
            if (code < bound)
            {
                range = bound;
                p[i] = (ushort)(w + ((2048 - w) >> 5));
                return 0;
            }
            range -= bound; code -= bound;
            p[i] = (ushort)(w - (w >> 5));
            return 1;
        }

        uint EinByte()
        {
            if (einPos >= einLaenge) throw new InvalidDataException("xz: LZMA-Daten zu kurz");
            return einPuffer[einPos++];
        }

        uint Direkt(int anzahl)
        {
            uint w = 0;
            for (; anzahl > 0; anzahl--)
            {
                if (range < (1u << 24)) { range <<= 8; code = (code << 8) | EinByte(); }
                range >>= 1;
                code -= range;
                uint maske = 0u - (code >> 31);
                code += range & maske;
                w = (w << 1) + (maske + 1);
            }
            return w;
        }

        int Baum(int basis, int bits)
        {
            int m = 1;
            for (int i = 0; i < bits; i++) m = (m << 1) + Bit(basis + m);
            return m - (1 << bits);
        }

        int BaumRueckwaerts(int basis, int bits)
        {
            int m = 1, sym = 0;
            for (int i = 0; i < bits; i++)
            {
                int b = Bit(basis + m);
                m = (m << 1) + b;
                sym |= b << i;
            }
            return sym;
        }

        int Laenge(int basis, int posState)
        {
            if (Bit(basis + LenChoice) == 0) return Baum(basis + LenLow + posState * 8, 3);
            if (Bit(basis + LenChoice2) == 0) return 8 + Baum(basis + LenMid + posState * 8, 3);
            return 16 + Baum(basis + LenHigh, 8);
        }

        // ---------- LZMA ----------
        int Dekodieren(byte[] ziel, int off, int max)
        {
            int start = off, ende = off + max;
            int pbMaske = (1 << pb) - 1, lpMaske = (1 << lp) - 1;
            while (off < ende)
            {
                if (restLaenge > 0)
                {
                    if (rep0 >= (uint)dictVoll) throw new InvalidDataException("xz: Abstand zu gross");
                    byte b = Holen(rep0 + 1);
                    Setzen(b); ziel[off++] = b; restLaenge--;
                    continue;
                }
                int posState = (int)pos & pbMaske;
                if (Bit(oIsMatch + (state << 4) + posState) == 0)
                {
                    // Literal
                    int prev = dictVoll > 0 ? Holen(1) : 0;
                    int litState = (((int)pos & lpMaske) << lc) + (prev >> (8 - lc));
                    int basis = oLit + 0x300 * litState;
                    int sym = 1;
                    if (state >= 7)
                    {
                        int matchByte = Holen(rep0 + 1);
                        do
                        {
                            int matchBit = (matchByte >> 7) & 1;
                            matchByte <<= 1;
                            int bit = Bit(basis + ((1 + matchBit) << 8) + sym);
                            sym = (sym << 1) | bit;
                            if (matchBit != bit) break;
                        } while (sym < 0x100);
                    }
                    while (sym < 0x100) sym = (sym << 1) | Bit(basis + sym);
                    byte lb = (byte)sym;
                    Setzen(lb); ziel[off++] = lb;
                    state = state < 4 ? 0 : (state < 10 ? state - 3 : state - 6);
                    continue;
                }
                int len;
                if (Bit(oIsRep + state) != 0)
                {
                    if (dictVoll == 0) throw new InvalidDataException("xz: Wiederholung am Anfang");
                    if (Bit(oIsRepG0 + state) == 0)
                    {
                        if (Bit(oIsRep0Long + (state << 4) + posState) == 0)
                        {
                            state = state < 7 ? 9 : 11;
                            byte b1 = Holen(rep0 + 1);
                            Setzen(b1); ziel[off++] = b1;
                            continue;
                        }
                    }
                    else
                    {
                        uint dist;
                        if (Bit(oIsRepG1 + state) == 0) dist = rep1;
                        else
                        {
                            if (Bit(oIsRepG2 + state) == 0) dist = rep2;
                            else { dist = rep3; rep3 = rep2; }
                            rep2 = rep1;
                        }
                        rep1 = rep0; rep0 = dist;
                    }
                    len = Laenge(oRepLen, posState);
                    state = state < 7 ? 8 : 11;
                }
                else
                {
                    rep3 = rep2; rep2 = rep1; rep1 = rep0;
                    len = Laenge(oLen, posState);
                    state = state < 7 ? 7 : 10;
                    // Abstand
                    int lenState = len < 3 ? len : 3;
                    int slot = Baum(oPosSlot + lenState * 64, 6);
                    if (slot < 4) rep0 = (uint)slot;
                    else
                    {
                        int direkt = (slot >> 1) - 1;
                        uint dist = (uint)((2 | (slot & 1)) << direkt);
                        if (slot < 14) dist += (uint)BaumRueckwaerts(oSpecPos + (int)dist - slot, direkt);
                        else
                        {
                            dist += Direkt(direkt - 4) << 4;
                            dist += (uint)BaumRueckwaerts(oAlign, 4);
                        }
                        rep0 = dist;
                    }
                    if (rep0 == 0xFFFFFFFF) throw new InvalidDataException("xz: Endemarke in LZMA2");
                    if (rep0 >= (uint)dictVoll) throw new InvalidDataException("xz: Abstand zu gross");
                }
                restLaenge = len + 2;
            }
            return off - start;
        }
    }

    static class Crc
    {
        static readonly uint[] t32 = new uint[256];
        static readonly ulong[] t64 = new ulong[256];
        static Crc()
        {
            for (uint i = 0; i < 256; i++)
            {
                uint c = i;
                for (int k = 0; k < 8; k++) c = (c & 1) != 0 ? 0xEDB88320u ^ (c >> 1) : c >> 1;
                t32[i] = c;
                ulong d = i;
                for (int k = 0; k < 8; k++) d = (d & 1) != 0 ? 0xC96C5795D7870F42UL ^ (d >> 1) : d >> 1;
                t64[i] = d;
            }
        }
        public static uint Crc32(byte[] b, int off, int n) { return Crc32Weiter(0, b, off, n); }
        public static uint Crc32Weiter(uint crc, byte[] b, int off, int n)
        {
            crc = ~crc;
            for (int i = off; i < off + n; i++) crc = t32[(crc ^ b[i]) & 0xFF] ^ (crc >> 8);
            return ~crc;
        }
        public static ulong Crc64Weiter(ulong crc, byte[] b, int off, int n)
        {
            crc = ~crc;
            for (int i = off; i < off + n; i++) crc = t64[(crc ^ b[i]) & 0xFF] ^ (crc >> 8);
            return ~crc;
        }
    }
}
