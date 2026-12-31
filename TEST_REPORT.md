# Release validation report (31 Dec 2026)
**Verdict:** Linux release candidate. Windows is NOT verified. No real movie has been tested.

## This round (Linux container: Ubuntu 24.04, FFmpeg 6.1.1, 1 CPU, 3 GB RAM). All synthetic.
| Test | Input | Expected | Actual | Status |
|---|---|---|---|---|
| Automated suite | - | All pass | 15 of 15 | Pass |
| Export vs renderer and position model | 720p, 3 s | Mean channel difference under 1.5 of 255 | Within limit | Pass |
| Text and logo opacity, transparency | 60% text, half-transparent PNG | Blended with background | Logo pixel in range; frame inspected | Pass |
| Static watermark flicker | 72 frames | Stable | Stable | Pass |
| Text animation | 640x360, 24 fps | Never moves backwards, steps of 8 px or less | As expected | Pass |
| HDR, anamorphic, 10-bit warnings | Tagged HEVC 576p | Warned | Warned | Pass |
| Dolby Vision, PGS-to-MP4 warnings | Simulated metadata only | Warned | Warned | Pass (logic only) |
| Performance, H.264 CRF 18 medium | 1080p24, 60 s test pattern | Measure | 1.32x real time, 45 s CPU, peak RSS 379 MB, temp 14 KB (the partial output also needs space in the output folder) | Measured |
| Preview | 640x360 8 s clip | Measure | First frame 83 ms, overlay draw 3 ms | Measured |
| AppImage rebuild and launch | - | Stays open | Running after 12 s | Pass (launch only) |
| Windows workflow (no repository access) | - | - | Never run | Not tested |
| Real movies | None provided | - | - | Not tested |
| Audible playback, preview A/V sync, OS drag-and-drop | - | - | - | Not tested |

The expanded Windows workflow covers tests, FFmpeg/ffprobe/ffplay detection, window smoke test, restart persistence, packaging and EXE launch.
It cannot check drag-and-drop, audible sound or visual quality: check those by hand.

## Earlier round (not rerun unless covered above; preceded this round's changes)
| Test (env L) | Input | Expected | Actual | Status |
|---|---|---|---|---|
| Sync, VFR, offset audio, MKV and MP4 | 320x240, 20 s, AAC 44.1 + 48 kHz | Frame times kept within 5 ms, audio within 30 ms | First run: MP4 became constant frame rate. Fixed, both within limits | Pass |
| Long-duration drift, MP4 output | 320x180, 23.976 fps, 30 min | No growing offset | Constant -18 ms offset at start and end; change between them 0.2 ms | Pass |
| Multiple tracks, H.265 + AAC | 640x360 MKV, 2 audio, 2 SRT | All kept | All kept | Pass |
| Position and animation timing | 640x360, 360x640, 1920x800, 720x576 | Logo within 3 px of the model at 1, 2, 3 s | Within 3 px | Pass |
| Large file 1.5 GB | 1.63 GB 1080p30 H.264 + AAC, 12 s, high bitrate | Completes, bounded memory | 30 s, peak child RSS 214 MB, CPU 40 s, duration 12.1 s | Pass |
| Large file 2 GB | 2.17 GB, same kind, 16 s | Same | 39 s, peak 206 MB, CPU 51 s, duration 16.1 s | Pass |
| Large file 5 GB | - | - | Not enough disk | Not run |
| Errors: corrupt input, bad FFmpeg path, missing logo/font, cancel, stale part file, full disk (simulated) | small clips | Clear error, no partial output | As expected | Pass |
| Preset after restart | 2 processes, original logo deleted | Same values, unchanged by import | Same | Pass |
| Window: import, playback, logo drag, pages | 8 s MP4, non-English name | Works | Works | Pass |
| AppImage launch | built in L | Starts and stays open | Running after 12 s | Pass (launch only) |
| Windows 10/11: all items, packaging, CI workflow | - | - | - | Not tested |
| Real movies (long, high-bitrate, HEVC 10-bit/HDR) | - | - | - | Not tested |
| Audible playback, preview A/V sync, real drag-and-drop | - | - | - | Not tested |
| Text position/opacity/font pixels, flicker on screen | - | - | - | Not tested |
| Unsupported codec, missing ffplay, read-only folder, app killed mid-export | - | - | - | Not tested |

## Known limitations
- Large-file runs were short, so they show memory and size handling, not hours-long stability.
- Animated watermarks enter and leave at the frame edge by design.
- Anamorphic video is not corrected for. HDR/Dolby Vision metadata may be lost. MP4 drops image subtitles.
- The AppImage does not bundle FFmpeg and was built against glibc 2.39 (Ubuntu 24.04 / Mint 22 or newer; build on the oldest system you target).
