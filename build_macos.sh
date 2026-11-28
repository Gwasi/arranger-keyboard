#!/bin/zsh
set -euo pipefail
cd "$(dirname "$0")"

if [ -x ".venv/bin/python" ]; then
    PY=".venv/bin/python"
else
    PY="python3"
fi

if ! "$PY" -c "import PyInstaller" >/dev/null 2>&1; then
    "$PY" -m pip install --disable-pip-version-check pyinstaller
fi

rm -rf "dist/Arranger Keyboard.app" "dist/Arranger Keyboard" build/pyinstaller
ICON="$PWD/assets/AppIcon.icns"

"$PY" -m PyInstaller \
    --noconfirm \
    --clean \
    --windowed \
    --name "Arranger Keyboard" \
    --icon "$ICON" \
    --osx-bundle-identifier "com.local.ArrangerKeyboardDesktop" \
    --paths "arranger_keyboard" \
    --add-data "$PWD/arranger_keyboard/samples:samples" \
    --add-data "$PWD/arranger_keyboard/drumkits:drumkits" \
    --hidden-import "pygame.midi" \
    --hidden-import "AVFoundation" \
    --hidden-import "AppKit" \
    --hidden-import "Foundation" \
    --hidden-import "PyObjCTools" \
    --hidden-import "PyObjCTools.AppHelper" \
    --hidden-import "objc" \
    --hidden-import "vsthost" \
    --hidden-import "style_editor" \
    --hidden-import "mido" \
    --hidden-import "sounddevice" \
    --collect-all "pedalboard" \
    --collect-all "sounddevice" \
    --collect-all "_sounddevice_data" \
    --exclude-module "tkinter" \
    --exclude-module "matplotlib" \
    --exclude-module "PyQt5" \
    --exclude-module "PySide6" \
    --exclude-module "torch" \
    --exclude-module "torchvision" \
    --exclude-module "torchaudio" \
    --exclude-module "yt_dlp" \
    --exclude-module "PIL" \
    --distpath "dist" \
    --workpath "build/pyinstaller" \
    --specpath "build" \
    "desktop_launcher.py"

codesign --force --deep --sign - "dist/Arranger Keyboard.app"
echo "Built: $(pwd)/dist/Arranger Keyboard.app"
