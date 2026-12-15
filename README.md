# Pixel Roommate

A tiny pixel-art roommate who lives on your whole Windows desktop. There's no box and no room: your wallpaper is the room. A desk sits in the bottom-left corner, a closet in the middle and a bed in the bottom-right, and the roommate wanders, works, dances, changes clothes and sleeps between them. Punch him and he fights back.

All art (character, outfits, dance partners, AK-47, furniture, effects, tray icon) is drawn in code as pixel grids and scaled up with nearest-neighbour. There are no image files.

## ⬇️ Download (Windows)

**[Download PixelRoommate.exe](../../releases/latest)**: one file, no install. Double-click it and he shows up on your desktop. Right-click him (or the tray icon) for the menu.

Windows may show a blue "Windows protected your PC" screen because the app isn't signed. Click **More info → Run anyway**.

<div dir="rtl">

### بالعربي 🇪🇬

1. ادخل على **[صفحة التحميل](../../releases/latest)** ونزّل ملف `PixelRoommate.exe`
2. دوس عليه دبل كليك، ومش محتاج تسطّب أي حاجة
3. لو ويندوز طلعلك شاشة زرقا مكتوب فيها "Windows protected your PC"، دوس **More info** وبعدين **Run anyway** (ده عشان البرنامج مش متوقّع digitally، مش فيروس)
4. كليك يمين على الكاركتر أو على الأيقونة اللي جنب الساعة هتلاقي كل الأوامر

اتعمل بـ Claude في ويك إند، تابعني على إنستجرام **[@eyad__ai](https://instagram.com/eyad__ai)** عشان كل ويك إند فيه مشروع جديد 🔥

</div>

## Windows involved

| Window | Lives | Z-order | Clicks |
|---|---|---|---|
| **Character** (about 192x200 px) | Always | On top | Click-through everywhere except the sprite. The cursor is checked 10x per second and `WS_EX_TRANSPARENT` is toggled |
| **Desk + laptop + plant**, **closet**, **bed** | Always | At desktop level, above the wallpaper and under your apps (`furniture_on_top` to change) | Only their visible pixels catch clicks |
| **Speech bubbles** | While someone talks | On top | Never |
| **Dance partner** | Only while she is on screen | On top | Never |
| **Revenge overlay** (full screen) | Only from the first shot until the last bullet hole fades | On top | Never |

When the roommate uses a piece of furniture, the character window draws it itself, pixel-aligned, and the furniture window hides. This lets him type, sleep or change even while your apps cover that spot.

## States

| State | When |
|---|---|
| **Greeting** | On launch. A morning / afternoon / evening / late-night line |
| **Wander** | Default. Walks or runs (`run_chance`) to random spots anywhere in the work area, blinks, looks around, strikes the occasional pose |
| **Working** | Every 2 s the active app is checked. If it's Windows Terminal, cmd, PowerShell, pwsh, VS Code or Claude, he walks to the desk and types (0/1s float up, or music notes if music is playing). He leaves when you switch away |
| **Dancing** | Music is playing (any Windows media session: Spotify, a browser, ...) or *Dance* is ticked. Disco ball and light beams that pulse with the real audio level (pycaw). Stops when the music pauses |
| **Dance partner** | See below |
| **Sweating** | CPU above 70% (stops below 60%): fans himself |
| **Sleeping** | No input for 5 minutes, or *Sleep* from the menu: walks to bed, blanket, Zzz. From the menu he wears pajamas, and changes back when he wakes up |
| **Held** | You drag him: flails and kicks, then lands where you drop him |
| **Closet** | Drop him on the closet, or pick *Change outfit* (he walks over): he steps in, the doors shut and rattle for 1.5 s, and he comes out in the next outfit |
| **Punched** | Click: white hit-flash, impact burst, shake, knockback. With revenge off: dizzy stars, then he gets up rubbing a bump |
| **Revenge** | Revenge mode on: right after the punch he gets angry and fires at your cursor (see below) |
| **KO** | 3+ clicks within 2 s: flat on the floor with X eyes for 3 s, then gets up shooting (or annoyed, with revenge off) |

Priority, from highest: being punched, dragged, or in the closet > *Change outfit* > menu Sleep > menu Dance > idle-sleep > hot CPU > working > music > wander.

### Revenge mode

- He pulls out an AK-47, turns to face the cursor and aims at it. The gun rotates in 15° steps, from 45° down to 75° up.
- He fires for 2 s: muzzle flash, recoil, brass casings bouncing on the floor, and bullet tracers flying to where the cursor is.
- Every hit leaves a cracked-glass bullet hole that fades over 3 s.
- Punching him while he fires adds 1 s, up to 5 s in total.
- After an attack there's a 3 s cooldown (`revenge_cooldown_seconds`). Punches during the cooldown are ordinary punches.
- Bullets and holes are drawn on a click-through overlay that covers his monitor. It is created at the first shot and destroyed once the last hole is gone. If your cursor is on another monitor, he aims at the nearest edge of his own monitor.

### Dance partner

- When the dancing starts, a partner walks in from the edge of the screen and dances next to him. Each time it's one of two dancers, chosen at random:
  - a Raqs Assaya dancer in a long dress, coin hip-scarf and veil, spinning a cane;
  - a Tanoura dancer whose striped skirt spins and lifts, with light-up rings that glow on the loud beats.
- Each dance phrase is 2 s on the shared beat. She picks a move: hip shake, cane spin, twirl or arm waves, or for the Tanoura dancer, spin, skirt lift or arms.
- He watches for a moment, then copies her move. About a third of the time he gets it wrong: too dizzy to stand, tangled up, or stiff as a board. Now and then they high-five.
- When the music stops she waves bye and walks off. Her window is then destroyed.
- If he pulls the AK while she's there, she runs off screaming and won't come back for 12 s.

### Outfits

In order: default, hoodie, suit + tie, pajamas, gamer headset, military gear. The current one is saved to `config.json` as `outfit`.

## Controls

- **Left-click** the character to punch him. **Drag** him to move him anywhere, or onto the closet.
- **Right-click** the character, any furniture, or the **tray icon** to open the menu:
  - Sleep / Wake up
  - Dance
  - Dance partner
  - Change outfit
  - Revenge mode
  - Pause / Resume
  - Run at startup
  - Open config file
  - Quit

  *Dance partner*, *Revenge mode* and the outfit are saved to `config.json`.
- **Ctrl+Alt+P**, or double-click the tray icon, pauses and resumes.

## Run from source

Requires Windows 10/11 and **Python 3.10 to 3.12** (`winsdk` has no wheels for newer versions).

```bat
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\pythonw pixel_roommate.py
```

Use `python` instead of `pythonw` to see errors. `winsdk` and `pycaw` are optional: without them he never dances on his own, only from the menu, and the lights pulse on a timer instead of with the music.

## Build the .exe

```bat
build.bat
```

The output is **`dist\PixelRoommate.exe`** (about 48 MB, single file, no Python needed). `config.json` is created next to it on first run.

**Troubleshooting:** `PixelRoommate.exe --diag diag.txt` writes what the sensors see to `diag.txt`: media sessions, whether music is playing, the audio peak, the active app, fullscreen, idle time and CPU.

## Config (`config.json`)

Missing keys fall back to defaults. If the file has a JSON error, the defaults are used, a tray notification appears, and the app won't save over the file. Restart the app after editing.

| Key | Default | Notes |
|---|---|---|
| `fps` | `10` | Clamped to 1-10 |
| `scale` | `4` | Pixel size (character and furniture) |
| `screen` | `0` | Monitor index. He roams that monitor's work area (above the taskbar) |
| `desk`, `closet`, `bed` | `bottom-left` / `bottom-center` / `bottom-right` | `{"corner": ..., "x": 80, "y": 0}`. Corners: `bottom-left`, `bottom-center`, `bottom-right`, `top-left`, `top-center`, `top-right`. `x`/`y` move it inward in pixels; for the `-center` corners, `x` moves it right (negative moves it left) |
| `furniture_on_top` | `false` | `true` keeps the furniture above other windows |
| `outfit` | `"default"` | `default`, `hoodie`, `suit`, `pajamas`, `headset`, `military` |
| `revenge_mode` | `true` | |
| `revenge_cooldown_seconds` | `3` | |
| `dance_partner` | `true` | |
| `system_check_seconds` | `2` | Active app / idle / CPU / fullscreen check interval (1-10) |
| `work_apps` | Terminal, cmd, PowerShell, pwsh, Code, Claude | Process names that mean "working" |
| `music_detection` | `true` | Windows media sessions via winsdk |
| `music_check_seconds` | `3` | |
| `audio_pulse` | `true` | Disco lights follow the audio peak (pycaw) |
| `run_chance` | `0.3` | How often wandering is a run instead of a walk |
| `sleep_after_seconds` | `300` | |
| `cpu_hot_percent` | `70` | |
| `pause_on_fullscreen` | `true` | Hides everything and stops rendering while a fullscreen app, video or presentation is active, or the screen is locked |
| `hotkey` | `"Ctrl+Alt+P"` | |
| `colors`, `bubble_font` | | Look |
| Speech lines | | Random speech lines: `greetings`, `punch_lines`, `ko_lines`, `wake_lines`, `hot_lines`, `typing_lines`, `held_lines`, `dance_lines`, `revenge_lines`, `closet_lines`, `dance_fail_lines`, `partner_hello_lines`, `partner_bye_lines`, `partner_scream_lines` |

## Performance

- Rendering is capped at 10 FPS. Moving a window doesn't trigger a repaint, and a repaint happens only when the content changes. Every sprite is rendered once and cached.
- The partner window and the revenge overlay exist only while they're in use. The overlay repaints only the area around the bullets and holes.
- The system check runs every 2 s. Media sessions are polled every 3 s on a background thread. The audio peak is read only while dancing.
- While paused, rendering stops. While auto-paused (fullscreen or locked screen), all windows are hidden and rendering stops.
- Measured on an 8-core machine (share of total CPU):

  | Activity | CPU |
  |---|---|
  | Wandering | about 0.06% |
  | Dancing with the partner | about 0.10% |
  | During an attack, including the 3 s fade-out | about 0.43% |

## Code

- `pixel_roommate.py`: the windows, tray and menu, hotkey, timers, drag and click handling, config saving, and the `--diag` / `--export-icon` modes.
- `roommate/pet.py`: the state machine and all timelines (revenge, closet, partner), in screen coordinates. No Qt.
- `roommate/sprites.py`: all pixel art (character + outfit layers, dancers, gun, impacts, furniture) and the pixmap cache.
- `roommate/render.py`: draws window content, beams, bullets, impacts and bubbles.
- `roommate/media.py`: media-session watcher thread and audio peak meter.
- `roommate/winsys.py`: Win32 via ctypes: idle time, foreground app, fullscreen, click-through, z-order, hotkey, startup shortcut.
- `roommate/config.py`: defaults, validation and saving.
