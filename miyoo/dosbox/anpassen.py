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
	SDL_Flip(z);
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
#define SDL_UpdateRects(s, n, r) miyoo_zeigen()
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

quelle.write_text(t, encoding="latin-1")
print("angepasst:", quelle)
