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
	SDL_Rect gedreht[64];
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
	long long t1 = miyoo_jetzt();
	miyoo_us_drehen += t1 - t0;
	SDL_UpdateRects(z, n, gedreht);
	miyoo_us_sdl += miyoo_jetzt() - t1;
}

static SDL_Surface *miyoo_setvideomode(int width, int height, int bpp, Bit32u flags) {
	miyoo_echt = SDL_SetVideoMode(width, height, bpp, flags & ~(SDL_HWSURFACE | SDL_DOUBLEBUF));
	if (!miyoo_echt) return NULL;
	if (miyoo_schatten) SDL_FreeSurface(miyoo_schatten);
	SDL_PixelFormat *f = miyoo_echt->format;
	miyoo_schatten = SDL_CreateRGBSurface(SDL_SWSURFACE, miyoo_echt->w, miyoo_echt->h, f->BitsPerPixel,
		f->Rmask, f->Gmask, f->Bmask, f->Amask);
	if (miyoo_schatten && f->palette) SDL_SetColors(miyoo_schatten, f->palette->colors, 0, f->palette->ncolors);
	return miyoo_schatten;
}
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
t = t.replace(anker, anker + MAUS, 1)
alt = "\t\tif (tasten[SDLK_RCTRL] && tasten[SDLK_RETURN]) throw(0);   /* MIYOO_DAVEOS: Select + Start */\n"
assert alt in t
t = t.replace(alt, alt + "\t\tmiyoo_maus_bewegen();\n\t\tmiyoo_prof_pruefen();\n\t\t{ static Uint32 z = 0; Uint32 j = SDL_GetTicks(); if (j - z > 5000) { z = j; extern Bit32s CPU_CycleMax; fprintf(stderr, \"Zyklen %d, Bild: %lld Aufrufe, %lld Zeilen, drehen %lld ms, SDL %lld ms (je 5 s)\\n\", (int)CPU_CycleMax, miyoo_aufrufe, miyoo_zeilen, miyoo_us_drehen / 1000, miyoo_us_sdl / 1000); miyoo_aufrufe = miyoo_zeilen = miyoo_us_drehen = miyoo_us_sdl = 0; } }   /* MIYOO_DAVEOS: Leistung */\n", 1)
alt = "\twhile (SDL_PollEvent(&event)) {\n#if SDL_XORG_FIX\n"
assert alt in t, "Ereignisschleife nicht gefunden"
t = t.replace(alt, "\twhile (SDL_PollEvent(&event)) {\n\t\tif (miyoo_maus_ereignis(&event)) continue;   /* MIYOO_DAVEOS */\n#if SDL_XORG_FIX\n", 1)

quelle.write_text(t, encoding="latin-1")
print("angepasst:", quelle)
