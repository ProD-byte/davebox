"""Passt DOSBox 0.74-3 an den Miyoo Mini Plus an (Teil der Dave Box, GPL).

- Der Bildschirm ist im Gerät um 180 Grad gedreht eingebaut: DOSBox zeichnet in eine
  Schattenfläche, die bei jedem Bildwechsel gedreht auf den echten Bildschirm kommt.
- Select + Start zusammen beenden DOSBox (zurück in die Dave Box).

Aufruf: python3 anpassen.py <dosbox-quellordner>
"""
import sys
from pathlib import Path

quelle = Path(sys.argv[1]) / "src" / "gui" / "sdlmain.cpp"
t = quelle.read_text(encoding="latin-1")
if "MIYOO_DAVEOS" in t:
    print("schon angepasst")
    sys.exit(0)

KOPF = r'''
/* ---- MIYOO_DAVEOS: gedrehter Bildschirm (Dave OS) ---- */
static SDL_Surface *miyoo_echt = NULL, *miyoo_schatten = NULL;
#include <sys/time.h>
static long long miyoo_us_drehen, miyoo_us_sdl, miyoo_aufrufe, miyoo_zeilen;
static long long miyoo_jetzt(void) { struct timeval t; gettimeofday(&t, NULL); return t.tv_sec * 1000000LL + t.tv_usec; }

/* Profiler zum Messen (nur wenn /tmp/dosbox_profil existiert): merkt sich bei jeder ms
   Rechenzeit die Programmstelle; nach 20000 Proben -> /tmp/dosbox_pcs + /tmp/dosbox_maps */
#include <signal.h>
#include <ucontext.h>
#include <unistd.h>
#define MIYOO_PROBEN 20000
static unsigned long miyoo_pcs[MIYOO_PROBEN];
static volatile int miyoo_pc_n = -1;
static void miyoo_prof_signal(int s, siginfo_t *i, void *k) {
	(void)s; (void)i;
	if (miyoo_pc_n >= 0 && miyoo_pc_n < MIYOO_PROBEN)
		miyoo_pcs[miyoo_pc_n++] = ((ucontext_t *)k)->uc_mcontext.arm_pc;
}
static void miyoo_prof_pruefen(void) {
	if (miyoo_pc_n == -1) {
		miyoo_pc_n = -2;
		if (access("/tmp/dosbox_profil", F_OK) != 0) return;
		struct sigaction a; memset(&a, 0, sizeof a);
		a.sa_sigaction = miyoo_prof_signal; a.sa_flags = SA_SIGINFO | SA_RESTART;
		sigaction(SIGPROF, &a, NULL);
		struct itimerval t = {{0, 1000}, {0, 1000}};
		miyoo_pc_n = 0;
		setitimer(ITIMER_PROF, &t, NULL);
	} else if (miyoo_pc_n >= MIYOO_PROBEN) {
		struct itimerval t = {{0, 0}, {0, 0}};
		setitimer(ITIMER_PROF, &t, NULL);
		FILE *f = fopen("/tmp/dosbox_pcs", "wb");
		if (f) { fwrite(miyoo_pcs, sizeof(unsigned long), MIYOO_PROBEN, f); fclose(f); }
		FILE *q = fopen("/proc/self/maps", "r"), *z = fopen("/tmp/dosbox_maps", "w");
		if (q && z) { char l[512]; while (fgets(l, sizeof l, q)) fputs(l, z); }
		if (q) fclose(q);
		if (z) fclose(z);
		miyoo_pc_n = -3;
	}
}

static int miyoo_tast_an = 0;
static SDL_Rect miyoo_tastatur_malen(SDL_Surface *z);   /* Bildschirmtastatur, s. u. */
static void miyoo_zeigen(void) {
	if (!miyoo_echt || !miyoo_schatten) return;
	SDL_Surface *q = miyoo_schatten, *z = miyoo_echt;
	SDL_LockSurface(z);
	int bpp = q->format->BytesPerPixel, w = q->w, h = q->h;
	for (int y = 0; y < h; y++) {
		Bit8u *qz = (Bit8u *)q->pixels + y * q->pitch;
		Bit8u *zz = (Bit8u *)z->pixels + (h - 1 - y) * z->pitch;
		if (bpp == 4) {
			Bit32u *a = (Bit32u *)qz, *b = (Bit32u *)zz + (w - 1);
			for (int x = 0; x < w; x++) *b-- = *a++;
		} else if (bpp == 2) {
			Bit16u *a = (Bit16u *)qz, *b = (Bit16u *)zz + (w - 1);
			for (int x = 0; x < w; x++) *b-- = *a++;
		} else {
			for (int x = 0; x < w; x++) zz[w - 1 - x] = qz[x];
		}
	}
	SDL_UnlockSurface(z);
	if (miyoo_tast_an) miyoo_tastatur_malen(z);
	long long t1 = miyoo_jetzt();
	SDL_Flip(z);
	miyoo_us_sdl += miyoo_jetzt() - t1;
}

/* Nur die geänderten Bereiche drehen (DOSBox meldet geänderte Zeilen): spart viel Rechenzeit,
   wenn sich z. B. nur der Mauszeiger bewegt. */
static void miyoo_zeigen_teile(int n, SDL_Rect *r) {
	if (!miyoo_echt || !miyoo_schatten) return;
	SDL_Surface *q = miyoo_schatten, *z = miyoo_echt;
	int bpp = q->format->BytesPerPixel, W = q->w, H = q->h;
	if (bpp != 4 && bpp != 2) { miyoo_zeigen(); return; }
	SDL_Rect gedreht[65];
	if (n > 64) { miyoo_zeigen(); return; }
	long long t0 = miyoo_jetzt();
	miyoo_aufrufe++;
	SDL_LockSurface(z);
	for (int i = 0; i < n; i++) {
		int x0 = r[i].x, y0 = r[i].y, w = r[i].w, h = r[i].h;
		if (x0 < 0) { w += x0; x0 = 0; }
		if (y0 < 0) { h += y0; y0 = 0; }
		if (x0 + w > W) w = W - x0;
		if (y0 + h > H) h = H - y0;
		if (w <= 0 || h <= 0) { gedreht[i].x = gedreht[i].y = 0; gedreht[i].w = gedreht[i].h = 0; continue; }
		for (int y = y0; y < y0 + h; y++) {
			Bit8u *qz = (Bit8u *)q->pixels + y * q->pitch;
			Bit8u *zz = (Bit8u *)z->pixels + (H - 1 - y) * z->pitch;
			if (bpp == 4) {
				Bit32u *a = (Bit32u *)qz + x0, *b = (Bit32u *)zz + (W - 1 - x0);
				for (int x = 0; x < w; x++) *b-- = *a++;
			} else {
				Bit16u *a = (Bit16u *)qz + x0, *b = (Bit16u *)zz + (W - 1 - x0);
				for (int x = 0; x < w; x++) *b-- = *a++;
			}
		}
		gedreht[i].x = W - x0 - w; gedreht[i].y = H - y0 - h; gedreht[i].w = w; gedreht[i].h = h;
		miyoo_zeilen += h;
	}
	SDL_UnlockSurface(z);
	if (miyoo_tast_an) gedreht[n++] = miyoo_tastatur_malen(z);
	long long t1 = miyoo_jetzt();
	miyoo_us_drehen += t1 - t0;
	SDL_UpdateRects(z, n, gedreht);
	miyoo_us_sdl += miyoo_jetzt() - t1;
}

/* Den ganzen Bildspeicher schwärzen: ist der neue Bildmodus kleiner als der Schirm
   (z. B. 640x400 auf 640x480), bliebe sonst oben/unten ein Rest vom vorigen Bild stehen. */
#include <fcntl.h>
#include <sys/mman.h>
#include <linux/fb.h>
#include <sys/ioctl.h>
static void miyoo_schirm_leeren(void) {
	int fd = open("/dev/fb0", O_RDWR);
	if (fd < 0) return;
	struct fb_fix_screeninfo fi;
	if (ioctl(fd, FBIOGET_FSCREENINFO, &fi) == 0 && fi.smem_len) {
		void *m = mmap(NULL, fi.smem_len, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
		if (m != MAP_FAILED) { memset(m, 0, fi.smem_len); munmap(m, fi.smem_len); }
	}
	close(fd);
}

static SDL_Surface *miyoo_setvideomode(int width, int height, int bpp, Bit32u flags) {
	miyoo_echt = SDL_SetVideoMode(width, height, bpp, flags & ~(SDL_HWSURFACE | SDL_DOUBLEBUF));
	if (!miyoo_echt) return NULL;
	miyoo_schirm_leeren();
	SDL_FillRect(miyoo_echt, NULL, 0);
	if (miyoo_schatten) SDL_FreeSurface(miyoo_schatten);
	SDL_PixelFormat *f = miyoo_echt->format;
	miyoo_schatten = SDL_CreateRGBSurface(SDL_SWSURFACE, miyoo_echt->w, miyoo_echt->h, f->BitsPerPixel,
		f->Rmask, f->Gmask, f->Bmask, f->Amask);
	if (miyoo_schatten && f->palette) SDL_SetColors(miyoo_schatten, f->palette->colors, 0, f->palette->ncolors);
	return miyoo_schatten;
}
/* Für eigene Bilder (Pause-Menü, Handbuch): wirklich anzeigen, ohne das Spielbild darüberzulegen */
static void miyoo_flip_echt(SDL_Surface *z) { SDL_Flip(z); }
#define SDL_Flip(s) (miyoo_zeigen(), 0)
#define SDL_UpdateRects(s, n, r) miyoo_zeigen_teile((n), (r))
#define SDL_UpdateRect(s, x, y, w, h) miyoo_zeigen()
/* ---- Ende MIYOO_DAVEOS ---- */
'''

# 1. Nach den eigenen Kopfdateien einfügen (SDL.h und Bit8u sind dann bekannt)
anker = '#include "control.h"\n'
assert anker in t
t = t.replace(anker, anker + KOPF, 1)

# 2. Die eine Stelle, an der DOSBox den Bildmodus setzt, umleiten.
#    (In miyoo_zeigen steht das echte SDL_Flip vor dem #define und bleibt echt.)
alt = "\tSDL_Surface* s = SDL_SetVideoMode(width,height,bpp,flags);\n"
assert alt in t
t = t.replace(alt, "\tSDL_Surface* s = miyoo_setvideomode(width,height,bpp,flags);\n", 1)

# 3. Select (rechte Strg) + Start (Enter) = DOSBox beenden
alt = "void GFX_Events() {\n"
assert alt in t, "GFX_Events nicht gefunden"
t = t.replace(alt, alt + r'''	{
		Uint8 *tasten = SDL_GetKeyState(NULL);
		if (tasten[SDLK_RCTRL] && tasten[SDLK_RETURN]) throw(0);   /* MIYOO_DAVEOS: Select + Start */
	}
''', 1)

TAST = r'''
/* ---- MIYOO_DAVEOS: Bildschirmtastatur (Select + R) ----
   Steuerkreuz wählt, A tippt, B löscht, X = Umschalt, Start = Eingabe, Select + R schließt.
   Die Tasten gehen als echte Tastendrücke an DOS (deutsches Layout: Taste nach Lage). */
#include "keyboard.h"
#include "../ints/int10.h"
#define MIYOO_TR 5
#define MIYOO_TS 11
struct miyoo_taste { const char *text; KBD_KEYS code; int breite; };
static const miyoo_taste miyoo_tasten[MIYOO_TR][MIYOO_TS] = {
	{{"1",KBD_1,1},{"2",KBD_2,1},{"3",KBD_3,1},{"4",KBD_4,1},{"5",KBD_5,1},{"6",KBD_6,1},{"7",KBD_7,1},{"8",KBD_8,1},{"9",KBD_9,1},{"0",KBD_0,1},{"\xE1",KBD_minus,1}},
	{{"q",KBD_q,1},{"w",KBD_w,1},{"e",KBD_e,1},{"r",KBD_r,1},{"t",KBD_t,1},{"z",KBD_y,1},{"u",KBD_u,1},{"i",KBD_i,1},{"o",KBD_o,1},{"p",KBD_p,1},{"\x81",KBD_leftbracket,1}},
	{{"a",KBD_a,1},{"s",KBD_s,1},{"d",KBD_d,1},{"f",KBD_f,1},{"g",KBD_g,1},{"h",KBD_h,1},{"j",KBD_j,1},{"k",KBD_k,1},{"l",KBD_l,1},{"\x94",KBD_semicolon,1},{"\x84",KBD_quote,1}},
	{{"\x18",KBD_leftshift,1},{"y",KBD_z,1},{"x",KBD_x,1},{"c",KBD_c,1},{"v",KBD_v,1},{"b",KBD_b,1},{"n",KBD_n,1},{"m",KBD_m,1},{",",KBD_comma,1},{".",KBD_period,1},{"-",KBD_slash,1}},
	{{"Leer",KBD_space,4},{"\x1B""Del",KBD_backspace,2},{"Enter",KBD_enter,2},{"Esc",KBD_esc,1},{"OK",KBD_NONE,2}},
};
static int miyoo_tz, miyoo_ts, miyoo_umschalt;
static KBD_KEYS miyoo_gedrueckt = KBD_NONE;
static bool miyoo_mit_umschalt;

static int miyoo_zeilen_tasten(int r) { int n = 0; while (n < MIYOO_TS && miyoo_tasten[r][n].text) n++; return n; }

#define MIYOO_KB 56
#define MIYOO_KH 34
static void miyoo_kasten(SDL_Surface *z, int x, int y, int w, int h, Uint32 farbe) {
	int W = z->w, H = z->h, bpp = z->format->BytesPerPixel;
	for (int j = y; j < y + h; j++) {
		if (j < 0 || j >= H) continue;
		Bit8u *zz = (Bit8u *)z->pixels + (H - 1 - j) * z->pitch;
		for (int i = x; i < x + w; i++) {
			if (i < 0 || i >= W) continue;
			if (bpp == 4) ((Bit32u *)zz)[W - 1 - i] = farbe; else ((Bit16u *)zz)[W - 1 - i] = (Bit16u)farbe;
		}
	}
}
static void miyoo_text(SDL_Surface *z, int x, int y, const char *t, Uint32 farbe, bool gross) {
	for (; *t; t++) {
		unsigned char c = (unsigned char)*t;
		if (gross && c >= 'a' && c <= 'z') c -= 32;
		if (gross && c == 0x81) c = 0x9A; else if (gross && c == 0x94) c = 0x99; else if (gross && c == 0x84) c = 0x8E;
		for (int j = 0; j < 16; j++) {
			Bit8u b = int10_font_16[c * 16 + j];
			for (int i = 0; i < 8; i++) if (b & (0x80 >> i)) miyoo_kasten(z, x + i * 2, y + j * 2, 2, 2, farbe);
		}
		x += 16;
	}
}

static SDL_Rect miyoo_tastatur_malen(SDL_Surface *z) {
	int gb = MIYOO_TS * MIYOO_KB + 8, gh = MIYOO_TR * MIYOO_KH + 8;
	int x0 = (z->w - gb) / 2, y0 = z->h - gh - 4;
	SDL_PixelFormat *f = z->format;
	Uint32 grund = SDL_MapRGB(f, 20, 20, 28), taste = SDL_MapRGB(f, 60, 60, 75), wahl = SDL_MapRGB(f, 255, 176, 0),
	       schrift = SDL_MapRGB(f, 235, 235, 235), dunkel = SDL_MapRGB(f, 20, 20, 20), an = SDL_MapRGB(f, 90, 140, 90);
	SDL_LockSurface(z);
	miyoo_kasten(z, x0, y0, gb, gh, grund);
	for (int r = 0; r < MIYOO_TR; r++) {
		int x = x0 + 4;
		for (int s = 0; s < miyoo_zeilen_tasten(r); s++) {
			const miyoo_taste &k = miyoo_tasten[r][s];
			int w = k.breite * MIYOO_KB, y = y0 + 4 + r * MIYOO_KH;
			bool gewaehlt = r == miyoo_tz && s == miyoo_ts;
			Uint32 hg = gewaehlt ? wahl : (k.code == KBD_leftshift && miyoo_umschalt) ? an : taste;
			miyoo_kasten(z, x + 2, y + 2, w - 4, MIYOO_KH - 4, hg);
			int len = (int)strlen(k.text);
			miyoo_text(z, x + (w - len * 16) / 2, y + 1, k.text, gewaehlt ? dunkel : schrift, miyoo_umschalt != 0);
			x += w;
		}
	}
	SDL_UnlockSurface(z);
	SDL_Rect r;
	int rx = z->w - x0 - gb, ry = z->h - y0 - gh;
	r.x = rx < 0 ? 0 : rx; r.y = ry < 0 ? 0 : ry; r.w = gb > z->w ? z->w : gb; r.h = gh;
	return r;
}

static void miyoo_tippen(bool unten) {
	if (unten) {
		const miyoo_taste &k = miyoo_tasten[miyoo_tz][miyoo_ts];
		if (k.code == KBD_NONE) { miyoo_tast_an = 0; miyoo_zeigen(); return; }
		if (k.code == KBD_leftshift) { miyoo_umschalt = !miyoo_umschalt; miyoo_zeigen(); return; }
		miyoo_mit_umschalt = miyoo_umschalt != 0;
		if (miyoo_mit_umschalt) KEYBOARD_AddKey(KBD_leftshift, true);
		KEYBOARD_AddKey(k.code, true);
		miyoo_gedrueckt = k.code;
	} else if (miyoo_gedrueckt != KBD_NONE) {
		KEYBOARD_AddKey(miyoo_gedrueckt, false);
		if (miyoo_mit_umschalt) { KEYBOARD_AddKey(KBD_leftshift, false); miyoo_umschalt = 0; miyoo_zeigen(); }
		miyoo_gedrueckt = KBD_NONE;
	}
}

static bool miyoo_tastatur_ereignis(SDL_Event *e) {
	if (e->type != SDL_KEYDOWN && e->type != SDL_KEYUP) return false;
	bool unten = e->type == SDL_KEYDOWN;
	SDLKey k = e->key.keysym.sym;
	if (k == SDLK_t && unten && (SDL_GetModState() & KMOD_RCTRL)) {
		miyoo_tast_an = !miyoo_tast_an;
		miyoo_zeigen();
		return true;
	}
	if (!miyoo_tast_an) return false;
	switch (k) {
	case SDLK_UP: case SDLK_DOWN:
		if (unten) {
			int px = 0;
			for (int s = 0; s < miyoo_ts; s++) px += miyoo_tasten[miyoo_tz][s].breite;
			miyoo_tz = (miyoo_tz + (k == SDLK_UP ? MIYOO_TR - 1 : 1)) % MIYOO_TR;
			int q = 0; miyoo_ts = 0;
			for (int s = 0; s < miyoo_zeilen_tasten(miyoo_tz); s++) { if (q <= px) miyoo_ts = s; q += miyoo_tasten[miyoo_tz][s].breite; }
			miyoo_zeigen();
		}
		return true;
	case SDLK_LEFT: case SDLK_RIGHT:
		if (unten) {
			int n = miyoo_zeilen_tasten(miyoo_tz);
			miyoo_ts = (miyoo_ts + (k == SDLK_LEFT ? n - 1 : 1)) % n;
			miyoo_zeigen();
		}
		return true;
	case SDLK_SPACE: miyoo_tippen(unten); return true;
	case SDLK_LCTRL: KEYBOARD_AddKey(KBD_backspace, unten); return true;
	case SDLK_LSHIFT: if (unten) { miyoo_umschalt = !miyoo_umschalt; miyoo_zeigen(); } return true;
	default: return false;
	}
}
/* ---- Ende Bildschirmtastatur ---- */
'''

# 4. Mausmodus (Maus-Spiele, DAVEOS_MAUS=1): Steuerkreuz = Mauszeiger, A = links, B = rechts.
#    Select + L schaltet zwischen Maus und Pfeiltasten um.
MAUS = r'''
/* ---- MIYOO_DAVEOS: Maus über das Steuerkreuz ---- */
#include "mouse.h"
static int miyoo_maus = -1;                    /* -1 = noch nicht gelesen */
static int miyoo_hoch, miyoo_runter, miyoo_links, miyoo_rechts;
static Uint32 miyoo_seit, miyoo_zuletzt;
static float miyoo_rest_x, miyoo_rest_y;

static bool miyoo_maus_ereignis(SDL_Event *e) {
	if (miyoo_maus < 0) { const char *v = getenv("DAVEOS_MAUS"); miyoo_maus = v && v[0] == '1'; }
	if (e->type != SDL_KEYDOWN && e->type != SDL_KEYUP) return false;
	bool unten = e->type == SDL_KEYDOWN;
	SDLKey k = e->key.keysym.sym;
	if (k == SDLK_e && unten && (SDL_GetModState() & KMOD_RCTRL)) {     /* Select + L: umschalten */
		miyoo_maus = !miyoo_maus;
		miyoo_hoch = miyoo_runter = miyoo_links = miyoo_rechts = 0;
		return true;
	}
	if (!miyoo_maus) return false;
	switch (k) {
	case SDLK_UP: miyoo_hoch = unten; break;
	case SDLK_DOWN: miyoo_runter = unten; break;
	case SDLK_LEFT: miyoo_links = unten; break;
	case SDLK_RIGHT: miyoo_rechts = unten; break;
	case SDLK_SPACE: if (unten) Mouse_ButtonPressed(0); else Mouse_ButtonReleased(0); return true;   /* A */
	case SDLK_LCTRL: if (unten) Mouse_ButtonPressed(1); else Mouse_ButtonReleased(1); return true;   /* B */
	default: return false;
	}
	if (unten && !miyoo_seit) miyoo_seit = SDL_GetTicks();
	return true;
}

static void miyoo_maus_bewegen(void) {
	Uint32 jetzt = SDL_GetTicks();
	Uint32 dt = miyoo_zuletzt ? jetzt - miyoo_zuletzt : 0;
	miyoo_zuletzt = jetzt;
	int dx = miyoo_rechts - miyoo_links, dy = miyoo_runter - miyoo_hoch;
	if (miyoo_maus <= 0 || (!dx && !dy)) { miyoo_seit = 0; miyoo_rest_x = miyoo_rest_y = 0; return; }
	if (!miyoo_seit) miyoo_seit = jetzt;
	if (dt > 50) dt = 50;
	/* erst langsam (fein zielen), nach einer Sekunde schnell: 90 -> 480 Pixel pro Sekunde */
	float t = (jetzt - miyoo_seit) / 1000.0f; if (t > 1) t = 1;
	float tempo = 90 + 390 * t * t;
	miyoo_rest_x += dx * tempo * dt / 1000.0f;
	miyoo_rest_y += dy * tempo * dt / 1000.0f;
	int mx = (int)miyoo_rest_x, my = (int)miyoo_rest_y;
	if (mx || my) {
		miyoo_rest_x -= mx; miyoo_rest_y -= my;
		Mouse_CursorMoved((float)mx, (float)my, 0, 0, true);
	}
}
/* ---- Ende Maus ---- */
'''
anker = "/* ---- Ende MIYOO_DAVEOS ---- */\n"
assert anker in t
t = t.replace(anker, anker + MAUS + TAST, 1)
alt = "\t\tif (tasten[SDLK_RCTRL] && tasten[SDLK_RETURN]) throw(0);   /* MIYOO_DAVEOS: Select + Start */\n"
assert alt in t
t = t.replace(alt, alt + "\t\tmiyoo_maus_bewegen();\n\t\tmiyoo_prof_pruefen();\n\t\t{ static Uint32 z = 0; Uint32 j = SDL_GetTicks(); if (j - z > 5000) { z = j; extern Bit32s CPU_CycleMax; fprintf(stderr, \"Zyklen %d, Bild: %lld Aufrufe, %lld Zeilen, drehen %lld ms, SDL %lld ms (je 5 s)\\n\", (int)CPU_CycleMax, miyoo_aufrufe, miyoo_zeilen, miyoo_us_drehen / 1000, miyoo_us_sdl / 1000); miyoo_aufrufe = miyoo_zeilen = miyoo_us_drehen = miyoo_us_sdl = 0; } }   /* MIYOO_DAVEOS: Leistung */\n", 1)
alt = "\twhile (SDL_PollEvent(&event)) {\n#if SDL_XORG_FIX\n"
assert alt in t, "Ereignisschleife nicht gefunden"
t = t.replace(alt, "\twhile (SDL_PollEvent(&event)) {\n\t\tif (miyoo_tastatur_ereignis(&event) || miyoo_maus_ereignis(&event)) continue;   /* MIYOO_DAVEOS */\n#if SDL_XORG_FIX\n", 1)

# 6. Pause-Menü (Select + Menü oder Select + Y): Weiterspielen, Handbuch (Seiten vom Dave-Box-Server), Bildschirmtastatur,
#    Maus/Pfeiltasten, nächste CD/Diskette, Spiel beenden. Das Spiel steht solange still, der Ton auch.
PAUSE = r"""
/* ---- MIYOO_DAVEOS: Pause-Menü (Select + Menü) ---- */
#include <sys/socket.h>
#include <netinet/in.h>
#include <arpa/inet.h>
void swapInNextDisk(bool pressed);
static int miyoo_en = -1;
#define MIYOO_T(de, en) (miyoo_en ? (en) : (de))

static void miyoo_text_s(SDL_Surface *z, int x, int y, const char *t, Uint32 farbe, int s) {
	for (; *t; t++) {
		unsigned char c = (unsigned char)*t;
		for (int j = 0; j < 16; j++) {
			Bit8u b = int10_font_16[c * 16 + j];
			for (int i = 0; i < 8; i++) if (b & (0x80 >> i)) miyoo_kasten(z, x + i * s, y + j * s, s, s, farbe);
		}
		x += 8 * s;
	}
}

/* GET beim Dave-Box-Server (127.0.0.1:8642) -> Inhalt (malloc), Länge, Kopfzeile X-Seiten */
static char *miyoo_http(const char *pfad, size_t *laenge, int *seiten) {
	int fd = socket(AF_INET, SOCK_STREAM, 0);
	if (fd < 0) return NULL;
	struct sockaddr_in a; memset(&a, 0, sizeof a);
	a.sin_family = AF_INET; a.sin_port = htons(8642); a.sin_addr.s_addr = inet_addr("127.0.0.1");
	struct timeval tz = {60, 0};
	setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tz, sizeof tz);
	if (connect(fd, (struct sockaddr *)&a, sizeof a) < 0) { close(fd); return NULL; }
	char anf[1024];
	snprintf(anf, sizeof anf, "GET %s HTTP/1.0\r\nHost: 127.0.0.1\r\n\r\n", pfad);
	send(fd, anf, strlen(anf), 0);
	size_t n = 0, platz = 1 << 20;
	char *d = (char *)malloc(platz + 1);
	for (;;) {
		if (n == platz) { platz *= 2; d = (char *)realloc(d, platz + 1); }
		ssize_t r = recv(fd, d + n, platz - n, 0);
		if (r <= 0) break;
		n += r;
	}
	close(fd);
	d[n] = 0;
	char *kopf_ende = strstr(d, "\r\n\r\n");
	if (!kopf_ende || strncmp(d + 9, "200", 3) != 0) { free(d); return NULL; }
	char *x = strstr(d, "X-Seiten: ");
	if (x && x < kopf_ende && seiten) *seiten = atoi(x + 10);
	size_t kopf = kopf_ende + 4 - d;
	memmove(d, d + kopf, n - kopf);
	*laenge = n - kopf;
	return d;
}

/* Bild aus dem Server-BMP gedreht auf den Schirm (der Bildschirm steckt kopfüber im Gerät) */
static void miyoo_bild(SDL_Surface *z, SDL_Surface *b, int px, int py) {
	SDL_Surface *c = SDL_ConvertSurface(b, z->format, SDL_SWSURFACE);
	if (!c) return;
	int W = z->w, H = z->h, bpp = z->format->BytesPerPixel;
	int ox = c->w < W ? (W - c->w) / 2 : -px, oy = c->h < H - 26 ? (H - 26 - c->h) / 2 : -py;
	SDL_LockSurface(z);
	for (int y = 0; y < c->h; y++) {
		int zy = y + oy;
		if (zy < 0 || zy >= H - 26) continue;
		Bit8u *q = (Bit8u *)c->pixels + y * c->pitch, *zz = (Bit8u *)z->pixels + (H - 1 - zy) * z->pitch;
		for (int x = 0; x < c->w; x++) {
			int zx = x + ox;
			if (zx < 0 || zx >= W) continue;
			if (bpp == 4) ((Bit32u *)zz)[W - 1 - zx] = ((Bit32u *)q)[x];
			else if (bpp == 2) ((Bit16u *)zz)[W - 1 - zx] = ((Bit16u *)q)[x];
		}
	}
	SDL_UnlockSurface(z);
	SDL_FreeSurface(c);
}

static void miyoo_handbuch(void) {
	SDL_Surface *z = miyoo_echt;
	if (!z || (z->format->BytesPerPixel != 4 && z->format->BytesPerPixel != 2)) return;
	const char *id = getenv("DAVEOS_SPIEL");
	SDL_PixelFormat *f = z->format;
	Uint32 schwarz = SDL_MapRGB(f, 16, 16, 16), leiste = SDL_MapRGB(f, 11, 22, 38),
	       gelb = SDL_MapRGB(f, 255, 210, 63), grau = SDL_MapRGB(f, 200, 200, 190);
	int nr = 0, seiten = 0, lupe = 0, px = 0, py = 0;
	SDL_Surface *b = NULL;
	bool neu_laden = true;
	for (;;) {
		if (neu_laden) {
			SDL_LockSurface(z); miyoo_kasten(z, 0, 0, z->w, z->h, schwarz); SDL_UnlockSurface(z);
			SDL_LockSurface(z); miyoo_text_s(z, 220, 220, MIYOO_T("Lade Seite ...", "Loading page ..."), grau, 1); SDL_UnlockSurface(z);
			miyoo_flip_echt(z);
			if (b) { SDL_FreeSurface(b); b = NULL; }
			char pfad[300];
			snprintf(pfad, sizeof pfad, "/api/handbuch/spielseite?id=%s&nr=%d&w=%d&h=%d&en=%d", id ? id : "", nr,
			         lupe ? 1240 : z->w, lupe ? 1754 : z->h - 26, miyoo_en);
			size_t n = 0;
			char *d = id ? miyoo_http(pfad, &n, &seiten) : NULL;
			if (d) { b = SDL_LoadBMP_RW(SDL_RWFromMem(d, (int)n), 1); free(d); }
			px = py = 0;
			neu_laden = false;
		}
		SDL_LockSurface(z);
		miyoo_kasten(z, 0, 0, z->w, z->h, schwarz);
		SDL_UnlockSurface(z);
		if (b) miyoo_bild(z, b, px, py);
		SDL_LockSurface(z);
		miyoo_kasten(z, 0, z->h - 26, z->w, 26, leiste);
		char zeile[120];
		if (b) snprintf(zeile, sizeof zeile, MIYOO_T("Handbuch  Seite %d/%d", "Manual  page %d/%d"), nr + 1, seiten);
		else snprintf(zeile, sizeof zeile, "%s", MIYOO_T("Zu diesem Spiel ist kein Handbuch da.", "No manual for this game."));
		miyoo_text_s(z, 8, z->h - 21, zeile, gelb, 1);
		const char *hilfe = lupe ? MIYOO_T("Kreuz schieben  L/R bl\x84ttern  A Lupe  B zur\x81" "ck", "D-pad move  L/R page  A zoom  B back")
		                         : MIYOO_T("\x1b\x1a bl\x84ttern  A Lupe  B zur\x81" "ck", "\x1b\x1a page  A zoom  B back");
		miyoo_text_s(z, z->w - 8 - 8 * (int)strlen(hilfe), z->h - 21, hilfe, grau, 1);
		SDL_UnlockSurface(z);
		miyoo_flip_echt(z);
		SDL_Event e;
		SDL_WaitEvent(&e);
		if (e.type == SDL_QUIT) { if (b) SDL_FreeSurface(b); throw(0); }
		if (e.type != SDL_KEYDOWN) continue;
		SDLKey k = e.key.keysym.sym;
		int mx = b && b->w > z->w ? b->w - z->w : 0, my = b && b->h > z->h - 26 ? b->h - (z->h - 26) : 0;
		bool vor = lupe ? (k == SDLK_t || k == SDLK_BACKSPACE) : (k == SDLK_RIGHT || k == SDLK_DOWN || k == SDLK_t || k == SDLK_BACKSPACE);
		bool zur = lupe ? (k == SDLK_e || k == SDLK_TAB) : (k == SDLK_LEFT || k == SDLK_UP || k == SDLK_e || k == SDLK_TAB);
		if (vor && nr + 1 < seiten) { nr++; neu_laden = true; }
		else if (zur && nr > 0) { nr--; neu_laden = true; }
		else if (k == SDLK_SPACE && b) { lupe = !lupe; neu_laden = true; }
		else if (lupe && k == SDLK_DOWN) py = py + 120 < my ? py + 120 : my;
		else if (lupe && k == SDLK_UP) py = py > 120 ? py - 120 : 0;
		else if (lupe && k == SDLK_RIGHT) px = px + 120 < mx ? px + 120 : mx;
		else if (lupe && k == SDLK_LEFT) px = px > 120 ? px - 120 : 0;
		else if (k == SDLK_LCTRL || k == SDLK_ESCAPE || k == SDLK_RCTRL) break;
	}
	if (b) SDL_FreeSurface(b);
}

static void miyoo_pause_malen(int wahl, const char **e, int n, const char *meldung) {
	SDL_Surface *z = miyoo_echt;
	if (!z) return;
	miyoo_zeigen();                                    /* Spielbild als Hintergrund */
	SDL_PixelFormat *f = z->format;
	Uint32 rahmen = SDL_MapRGB(f, 216, 210, 196), grund = SDL_MapRGB(f, 16, 38, 61), titel = SDL_MapRGB(f, 255, 138, 31),
	       weiss = SDL_MapRGB(f, 255, 255, 255), wahlf = SDL_MapRGB(f, 255, 138, 31), hell = SDL_MapRGB(f, 244, 240, 230),
	       gelb = SDL_MapRGB(f, 255, 210, 63);
	int w = 440, h = 64 + n * 40 + 34, x = (z->w - w) / 2, y = (z->h - h) / 2;
	SDL_LockSurface(z);
	miyoo_kasten(z, x, y, w, h, rahmen);
	miyoo_kasten(z, x + 4, y + 4, w - 8, 34, titel);
	miyoo_text_s(z, x + 16, y + 5, "Pause", weiss, 2);
	miyoo_kasten(z, x + 8, y + 42, w - 16, h - 50, grund);
	for (int i = 0; i < n; i++) {
		int zy = y + 50 + i * 40;
		if (i == wahl) miyoo_kasten(z, x + 16, zy, w - 32, 36, wahlf);
		miyoo_text_s(z, x + 28, zy + 2, e[i], i == wahl ? weiss : hell, 2);
	}
	miyoo_text_s(z, x + 20, y + h - 26, meldung ? meldung : MIYOO_T("A w\x84hlen  B/Men\x81: weiterspielen", "A select  B/Menu: resume"),
	             meldung ? gelb : rahmen, 1);
	SDL_UnlockSurface(z);
	miyoo_flip_echt(z);
}

static void miyoo_pause(void) {
	if (miyoo_en < 0) { const char *v = getenv("DAVEOS_EN"); miyoo_en = v && v[0] == '1'; }
	SDL_PauseAudio(1);
	KEYBOARD_ClrBuffer();
	int wahl = 0;
	const char *meldung = NULL;
	SDL_Event e;
	while (SDL_PollEvent(&e)) {}
	for (;;) {
		const char *eintraege[6] = {MIYOO_T("Weiterspielen", "Resume"), MIYOO_T("Handbuch", "Manual"),
			MIYOO_T("Bildschirmtastatur", "On-screen keyboard"),
			miyoo_maus > 0 ? MIYOO_T("Kreuz: Pfeiltasten", "D-pad: arrow keys") : MIYOO_T("Kreuz: Maus", "D-pad: mouse"),
			MIYOO_T("N\x84" "chste CD/Diskette", "Next CD/disk"), MIYOO_T("Spiel beenden", "Quit game")};
		miyoo_pause_malen(wahl, eintraege, 6, meldung);
		SDL_WaitEvent(&e);
		if (e.type == SDL_QUIT) throw(0);
		if (e.type != SDL_KEYDOWN) continue;
		SDLKey k = e.key.keysym.sym;
		meldung = NULL;
		if (k == SDLK_UP) wahl = (wahl + 5) % 6;
		else if (k == SDLK_DOWN) wahl = (wahl + 1) % 6;
		else if (k == SDLK_LCTRL || k == SDLK_ESCAPE) break;
		else if (k == SDLK_SPACE || k == SDLK_RETURN) {
			if (wahl == 0) break;
			if (wahl == 1) miyoo_handbuch();
			if (wahl == 2) { miyoo_tast_an = 1; break; }
			if (wahl == 3) { miyoo_maus = miyoo_maus > 0 ? 0 : 1; miyoo_hoch = miyoo_runter = miyoo_links = miyoo_rechts = 0;
			                 meldung = miyoo_maus ? MIYOO_T("Das Steuerkreuz ist jetzt die Maus.", "The d-pad is now the mouse.")
			                                      : MIYOO_T("Das Steuerkreuz sind jetzt die Pfeiltasten.", "The d-pad is now the arrow keys."); }
			if (wahl == 4) { swapInNextDisk(true); meldung = MIYOO_T("N\x84" "chste CD/Diskette ist eingelegt.", "Next CD/disk inserted."); }
			if (wahl == 5) throw(0);
		}
	}
	while (SDL_PollEvent(&e)) {}
	KEYBOARD_ClrBuffer();
	miyoo_zeigen();
	SDL_PauseAudio(0);
}

static bool miyoo_pause_ereignis(SDL_Event *e) {
	/* Select + Menü oder Select + Y (wie das Gamepad am PC) */
	if (e->type != SDL_KEYDOWN || (e->key.keysym.sym != SDLK_ESCAPE && e->key.keysym.sym != SDLK_LALT) ||
	    !(SDL_GetModState() & KMOD_RCTRL)) return false;
	miyoo_pause();
	return true;
}
/* ---- Ende Pause-Menü ---- */
"""
anker = "/* ---- Ende Bildschirmtastatur ---- */\n"
assert anker in t
t = t.replace(anker, anker + PAUSE, 1)
alt = "if (miyoo_tastatur_ereignis(&event) || miyoo_maus_ereignis(&event)) continue;"
assert alt in t
t = t.replace(alt, "if (miyoo_pause_ereignis(&event) || miyoo_tastatur_ereignis(&event) || miyoo_maus_ereignis(&event)) continue;", 1)

quelle.write_text(t, encoding="latin-1")
print("angepasst:", quelle)

# 5. Dateiprotokoll zur Fehlersuche (nur wenn /tmp/dateilog beim Start existiert):
#    jede DOS-Datei, die ein Spiel öffnen oder suchen will, mit Ergebnis -> dosbox.log
df = Path(sys.argv[1]) / "src" / "dos" / "dos_files.cpp"
d = df.read_text(encoding="latin-1")
if "MIYOO_DATEILOG" not in d:
    d = d.replace('#include <string.h>\n', '#include <string.h>\n#include <unistd.h>\n/* MIYOO_DATEILOG */\nstatic int miyoo_dl = -1;\nstatic bool miyoo_dl_an(void) { if (miyoo_dl < 0) miyoo_dl = access("/tmp/dateilog", F_OK) == 0; return miyoo_dl == 1; }\n', 1)
    for kopf, art in (("bool DOS_OpenFile(char const * name,Bit8u flags,Bit16u * entry) {\n", "OEFFNEN"),
                      ("bool DOS_FindFirst(char * search,Bit16u attr,bool fcb_findfirst) {\n", "SUCHEN")):
        assert kopf in d, kopf
        n = "name" if art == "OEFFNEN" else "search"
        d = d.replace(kopf, kopf + f'\tif (miyoo_dl_an()) fprintf(stderr, "{art} %s\\n", {n});\n', 1)
    assert "miyoo_dl_an" in d.split("bool DOS_OpenFile")[0]
    df.write_text(d, encoding="latin-1")
