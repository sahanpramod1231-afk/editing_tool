# Rivo Cinema Watermark Studio

## Setup
Install Python 3.10+ and FFmpeg (with ffprobe).
- Windows: `winget install Gyan.FFmpeg`
- Debian/Ubuntu/Mint: `sudo apt install ffmpeg python3-tk python3-venv fonts-dejavu-core`

    python -m venv .venv
    .venv\Scripts\activate          # Linux: source .venv/bin/activate
    pip install -r requirements.txt
    python main.py

## Use
1. Drop your logo, adjust both layers, then **Presets > Set default**.
2. Drop movies, then **Export queue** and pick a folder.

Drag a layer to move it; drag its corner square to resize. While animated, vertical position
follows the animation, so only horizontal dragging applies.
Click a queue line to preview that movie. Audio playback needs `ffplay` (ships with most FFmpeg builds).
Presets and logos are stored in `~/.rivo_cinema/`.

## Build (run on the target OS)
    pyinstaller --noconfirm --windowed --name RivoStudio --collect-all customtkinter --collect-all tkinterdnd2 main.py
Output: `dist/RivoStudio/` (`RivoStudio.exe` on Windows). FFmpeg is not bundled.

## Tests
    python -m pytest

## Linux AppImage (Ubuntu, Debian, Mint)
    sudo apt install ffmpeg python3-tk python3-venv fonts-dejavu-core
    # in the activated venv, with appimagetool from github.com/AppImage/appimagetool/releases
    APPIMAGETOOL=/path/to/appimagetool sh packaging/build_appimage.sh
To run: `chmod +x RivoStudio-x86_64.AppImage`, then start it (needs FFmpeg installed; without FUSE set `APPIMAGE_EXTRACT_AND_RUN=1`).

## Windows
`winget install Gyan.FFmpeg`, reopen the terminal, set up the venv, run `python -m pytest`, then `packaging\build_windows.bat`.
`.github/workflows/windows.yml` runs tests and the build on a real Windows runner if you push the project to GitHub.

Known limitations and test results: TEST_REPORT.md.

## Supported systems
- Linux: tested only in an Ubuntu 24.04 container. AppImage needs glibc 2.39+ and installed `ffmpeg` (includes ffprobe and ffplay).
- Windows 10/11: intended, not yet verified. To verify: push this folder to a GitHub repository, open **Actions > windows > Run workflow**. A green run provides the `RivoStudio-windows` build as an artifact. The runner is Windows Server, so also try it on your own PC.
- Developed with FFmpeg 6.1.1; FFmpeg must include libx264 (and libx265 for H.265).

## Video compatibility
The app warns about HDR, Dolby Vision, anamorphic video, 10-bit H.264 and subtitles MP4 cannot keep. Use MKV to keep image subtitles. HDR and Dolby Vision preservation is not supported or verified.
