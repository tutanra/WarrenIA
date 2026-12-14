#!/bin/sh
# Empaqueta dist/WarrenIA en un .deb de amd64.
set -eu

version=$(python -c "import tomllib; print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])")
root=$(mktemp -d)
mkdir -p "$root/opt/warrenia" "$root/usr/bin" "$root/usr/share/applications" "$root/DEBIAN"
cp -a dist/WarrenIA/. "$root/opt/warrenia/"
chmod 755 "$root/opt/warrenia/WarrenIA"

cat > "$root/usr/bin/warrenia" << 'EOF'
#!/bin/sh
exec /opt/warrenia/WarrenIA "$@"
EOF
chmod 755 "$root/usr/bin/warrenia"

cat > "$root/usr/share/applications/warrenia.desktop" << 'EOF'
[Desktop Entry]
Type=Application
Name=WarrenIA
Comment=Cierre de Dow Jones y Nasdaq, panel y simulación
Exec=/usr/bin/warrenia
Terminal=false
Categories=Office;Finance;
EOF

cat > "$root/DEBIAN/control" << EOF
Package: warrenia
Version: ${version}
Section: utils
Priority: optional
Architecture: amd64
Maintainer: WarrenIA <tutanra@users.noreply.github.com>
Depends: libc6, libglib2.0-0, libgl1, libegl1, libfontconfig1, libx11-6, libxcb1, libxcb-cursor0, libxkbcommon0, libxkbcommon-x11-0, libdbus-1-3
Description: Utilidad de cierre para Dow Jones y Nasdaq
 Panel de mercado, simulación de compras y exportación del cierre.
EOF

mkdir -p dist
dpkg-deb --root-owner-group --build "$root" "dist/warrenia_${version}_amd64.deb"
rm -rf "$root"
