#!/bin/sh
# Empaqueta dist/WarrenIA como AppImage de x86_64.
set -eu

version=$(python -c "import tomllib; print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])")
root=$(mktemp -d)
appdir="$root/WarrenIA.AppDir"
mkdir -p "$appdir/usr/bin"
cp -a dist/WarrenIA/. "$appdir/usr/bin/"
chmod 755 "$appdir/usr/bin/WarrenIA"
python packaging/make_icon.py "$appdir/warrenia.png"

cat > "$appdir/warrenia.desktop" << 'EOF'
[Desktop Entry]
Type=Application
Name=WarrenIA
Comment=Cierre de Dow Jones y Nasdaq, panel y simulación
Exec=WarrenIA
Icon=warrenia
Categories=Office;Finance;
Terminal=false
EOF

cat > "$appdir/AppRun" << 'EOF'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/bin/WarrenIA" "$@"
EOF
chmod 755 "$appdir/AppRun"

tool="$root/appimagetool"
curl -fsSL -o "$tool" https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage
chmod +x "$tool"
mkdir -p dist
APPIMAGE_EXTRACT_AND_RUN=1 ARCH=x86_64 "$tool" "$appdir" "dist/WarrenIA-${version}-x86_64.AppImage"
chmod +x "dist/WarrenIA-${version}-x86_64.AppImage"
rm -rf "$root"
