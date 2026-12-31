#!/bin/sh
# Run from the project root. Needs appimagetool (set APPIMAGETOOL=/path) and requirements installed.
set -e
python3 -m PyInstaller --noconfirm --windowed --name RivoStudio --collect-all customtkinter --collect-all tkinterdnd2 --hidden-import PIL._tkinter_finder main.py
rm -rf build/AppDir; mkdir -p build/AppDir
cp -r dist/RivoStudio/. build/AppDir/
printf '#!/bin/sh\nexec "$(dirname "$(readlink -f "$0")")/RivoStudio" "$@"\n' > build/AppDir/AppRun
chmod +x build/AppDir/AppRun
printf '[Desktop Entry]\nType=Application\nName=Rivo Cinema Watermark Studio\nExec=RivoStudio\nIcon=rivo\nCategories=AudioVideo;\n' > build/AppDir/rivo.desktop
python3 -c "from PIL import Image; Image.new('RGB',(256,256),'#5146c9').save('build/AppDir/rivo.png')"
ARCH=x86_64 "${APPIMAGETOOL:-appimagetool}" build/AppDir RivoStudio-x86_64.AppImage
