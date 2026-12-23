#!/usr/bin/env bash
# Builds installer/dist/DealHunter-Setup-<version>.exe on Linux.
# Needs: uv, curl, tar, x86_64-w64-mingw32-gcc (+ windres), makensis (NSIS).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(dirname "$HERE")"
UV="${UV:-uv}"
PY_URL="https://github.com/astral-sh/python-build-standalone/releases/download/20261215/cpython-3.13.18%2B20261215-x86_64-pc-windows-msvc-install_only_stripped.tar.gz"
VERSION="$(python3 -c "import re;print(re.search(r'APP_VERSION = \"([0-9.]+)', open('$ROOT/dealhunter/__init__.py').read()).group(1))")"
CACHE="$HERE/.cache"; BUILD="$HERE/build"; DIST="$HERE/dist"
mkdir -p "$CACHE" "$DIST"; rm -rf "$BUILD"; mkdir -p "$BUILD"

echo "== 1. Windows Python 3.13 (official standalone build)"
[ -f "$CACHE/python.tar.gz" ] || curl -sSL --fail -o "$CACHE/python.tar.gz" "$PY_URL"
tar xzf "$CACHE/python.tar.gz" -C "$BUILD"            # -> build/python
rm -rf "$BUILD/python/include" "$BUILD/python/libs" "$BUILD/python/tcl" \
       "$BUILD/python/Lib/tkinter" "$BUILD/python/Lib/idlelib" "$BUILD/python/Lib/turtledemo" \
       "$BUILD/python/Lib/test" "$BUILD/python/DLLs/_tkinter.pyd" "$BUILD/python/DLLs/tcl"*.dll \
       "$BUILD/python/DLLs/tk"*.dll

echo "== 2. Windows libraries (PySide6-Essentials) into the bundled Python"
SITE="$BUILD/python/Lib/site-packages"
"$UV" pip install --python-platform x86_64-pc-windows-msvc --python-version 3.13 \
      --target "$SITE" --no-cache -q -r "$ROOT/requirements.txt"
# Remove developer tools and files the app never uses (keeps all runtime DLLs)
( cd "$SITE/PySide6" && rm -f ./*.exe && rm -rf qml metatypes typesystems include glue doc \
      scripts lib translations )
rm -rf "$SITE/bin"

echo "== 3. App files"
mkdir -p "$BUILD/app"
cp "$ROOT/main.py" "$BUILD/app/"
cp -r "$ROOT/dealhunter" "$BUILD/app/"
find "$BUILD" -name "__pycache__" -prune -exec rm -rf {} +

echo "== 4. Deal Hunter.exe (starter program)"
x86_64-w64-mingw32-windres "$HERE/launcher.rc" -O coff -o "$BUILD/launcher.res" -I "$HERE"
x86_64-w64-mingw32-gcc -O2 -s -municode -mwindows -static -o "$BUILD/Deal Hunter.exe" \
      "$HERE/launcher.c" "$BUILD/launcher.res" -lshell32

echo "== 5. Installer"
( cd "$HERE" && makensis -V2 -DVERSION="$VERSION" -DOUTFILE="dist/DealHunter-Setup-$VERSION.exe" DealHunter.nsi )
ls -la "$DIST/DealHunter-Setup-$VERSION.exe"
