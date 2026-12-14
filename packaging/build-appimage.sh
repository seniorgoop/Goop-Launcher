#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
BUILD="${BUILD_DIR:-$ROOT/build/appimage}"
OUT="${OUT_DIR:-$ROOT/dist}"
VERSION=$(python3 -c 'import re,sys; print(re.search(r"GOOP_VERSION\s*=\s*\"([^\"]+)\"", open(sys.argv[1]).read()).group(1))' "$ROOT/goop_app/common.py")

rm -rf "$BUILD"
mkdir -p "$BUILD" "$OUT"
cd "$BUILD"

# Download and extract the Python AppImage
PYTHON_APPIMAGE_URL="${PYTHON_APPIMAGE_URL:-https://github.com/niess/python-appimage/releases/download/python3.12/python3.12.15-cp312-cp312-manylinux2014_x86_64.AppImage}"
curl -fL "$PYTHON_APPIMAGE_URL" -o python.AppImage
chmod +x python.AppImage
./python.AppImage --appimage-extract >/dev/null
mv squashfs-root AppDir

# Clean up the base image
rm -rf AppDir/AppRun AppDir/*.desktop AppDir/*.png AppDir/.DirIcon AppDir/usr/share/metainfo

# Install required Python packages
PY=AppDir/opt/python3.12/bin/python3.12
"$PY" -m pip install --no-cache-dir --no-warn-script-location customtkinter pillow keyring websocket-client

# Copy the Goop Launcher source
mkdir -p AppDir/opt/goop
(cd "$ROOT" && git archive --format=tar HEAD) | tar -x -C AppDir/opt/goop
rm -rf AppDir/opt/goop/{tests,docs,.github,windows-check} \
       'AppDir/opt/goop/Install Goop.cmd' \
       AppDir/opt/goop/.gitattributes AppDir/opt/goop/.gitignore

# Create AppRun script
cat > AppDir/AppRun <<'EOF'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
export APPDIR="${APPDIR:-$HERE}"
for d in "$APPDIR"/usr/share/tcltk/tcl8*; do [ -d "$d" ] && export TCL_LIBRARY="$d"; done
for d in "$APPDIR"/usr/share/tcltk/tk8*; do [ -d "$d" ] && export TK_LIBRARY="$d"; done
if [ -z "$SSL_CERT_FILE" ]; then
  for c in "$APPDIR"/opt/_internal/certs.pem /etc/pki/tls/certs/ca-bundle.crt /etc/ssl/certs/ca-certificates.crt /etc/ssl/cert.pem; do
    if [ -f "$c" ]; then
      export SSL_CERT_FILE="$c"
      break
    fi
  done
fi
unset APPIMAGE_COMMAND PYTHONHOME PYTHONPATH
exec "$APPDIR/opt/python3.12/bin/python3.12" "$APPDIR/opt/goop/GoopLauncher.py" "$@"
EOF
chmod +x AppDir/AppRun

# Create desktop entry
cat > AppDir/goop-launcher.desktop <<EOF
[Desktop Entry]
Type=Application
Name=Goop Launcher
Comment=Your games, mods and saves in one place
Exec=AppRun
Icon=goop-launcher
Terminal=false
Categories=Game;
X-AppImage-Version=$VERSION
EOF

# Add icon
cp "$ROOT/assets/goop_logo_256.png" AppDir/goop-launcher.png
ln -sf goop-launcher.png AppDir/.DirIcon

# The extracted base image has 0700 folders: others couldn't read them
chmod -R a+rX AppDir

# Download and run appimagetool
APPIMAGETOOL_URL="${APPIMAGETOOL_URL:-https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage}"
curl -fL "$APPIMAGETOOL_URL" -o appimagetool
chmod +x appimagetool
ARCH=x86_64 ./appimagetool --appimage-extract-and-run AppDir "$OUT/Goop-Launcher-$VERSION-x86_64.AppImage"

echo "$OUT/Goop-Launcher-$VERSION-x86_64.AppImage"
