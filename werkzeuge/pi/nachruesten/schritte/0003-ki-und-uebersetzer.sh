# KI-Helfer-Paket und Offline-Uebersetzer gleich mitbringen (ausser Spielen soll die Box beim
# ersten Start nichts mehr nachladen muessen).
#  - Python-Pakete anthropic, ctranslate2, sentencepiece nach <Daten>/pylibs (der Server haengt den Ordner an)
#  - freie Argos-Translate-Modelle Englisch<->Deutsch (OPUS-MT, CC BY 4.0) nach <Daten>/uebersetzer/<von>-<nach>
PYLIBS="$NR_DATEN/pylibs"
UEB="$NR_DATEN/uebersetzer"
install -d -o "$NR_BENUTZER" -g "$(id -gn "$NR_BENUTZER")" "$NR_DATEN" "$PYLIBS" "$UEB"

fehlt=()
for m in anthropic ctranslate2 sentencepiece; do
  [ -d "$PYLIBS/$m" ] || fehlt+=("$m")
done
if [ ${#fehlt[@]} -gt 0 ]; then
  pakete python3-pip
  echo "Lade Python-Pakete: ${fehlt[*]}"
  runuser -u "$NR_BENUTZER" -- python3 -m pip install --quiet --disable-pip-version-check --upgrade \
    --target "$PYLIBS" --break-system-packages --only-binary=:all: anthropic ctranslate2 sentencepiece
else
  echo "Python-Pakete schon da"
fi
runuser -u "$NR_BENUTZER" -- env PYTHONPATH="$PYLIBS" python3 -c "import anthropic, ctranslate2, sentencepiece"

modell() {   # modell <von-nach> <url> <sha256>
  local ziel="$UEB/$1" t
  if [ -d "$ziel/model" ] && [ -f "$ziel/sentencepiece.model" ]; then echo "Übersetzer $1 schon da"; return 0; fi
  t="$(mktemp -d)"
  curl -fsSL --retry 3 -o "$t/m.zip" "$2"
  echo "$3  $t/m.zip" | sha256sum -c -
  python3 - "$t/m.zip" "$t/aus" <<'PY'
import sys, zipfile
from pathlib import Path
z, aus = zipfile.ZipFile(sys.argv[1]), Path(sys.argv[2])
for n in z.namelist():
    rest = n.split("/", 1)[1] if "/" in n else ""
    if rest and not n.endswith("/") and (rest.startswith("model/") or rest in ("sentencepiece.model", "metadata.json")):
        (aus / rest).parent.mkdir(parents=True, exist_ok=True)
        (aus / rest).write_bytes(z.read(n))
PY
  rm -rf "$ziel"
  mv "$t/aus" "$ziel"
  chown -R "$NR_BENUTZER:$(id -gn "$NR_BENUTZER")" "$ziel"
  rm -rf "$t"
  echo "Übersetzer $1 eingerichtet"
}
modell en-de https://argos-net.com/v1/translate-en_de-1_3.argosmodel 6cd847f0c06c9c66013e6b0932e07fd54a6d90894659c02bf6c5247b72fb25b1
modell de-en https://argos-net.com/v1/translate-de_en-1_3.argosmodel becc2b0011f8249fcb89be9ecb75ba0d876b1fab93c28ee6ff0420936897d637
