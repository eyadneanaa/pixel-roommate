"""Loads config.json (next to the exe / script), merged over defaults."""
import copy
import json
import os
import sys

DEFAULTS = {
    "fps": 10,
    "scale": 4,
    "screen": 0,
    "desk": {"corner": "bottom-left", "x": 80, "y": 0},
    "bed": {"corner": "bottom-right", "x": 80, "y": 0},
    "closet": {"corner": "bottom-center", "x": 0, "y": 0},
    "furniture_on_top": False,
    "outfit": "default",
    "revenge_mode": True,
    "revenge_cooldown_seconds": 3,
    "dance_partner": True,
    "system_check_seconds": 2,
    "sleep_after_seconds": 300,
    "cpu_hot_percent": 70,
    "work_apps": ["WindowsTerminal.exe", "cmd.exe", "powershell.exe", "pwsh.exe",
                  "Code.exe", "Claude.exe"],
    "music_detection": True,
    "music_check_seconds": 3,
    "audio_pulse": True,
    "run_chance": 0.3,
    "pause_on_fullscreen": True,
    "hotkey": "Ctrl+Alt+P",
    "bubble_font": "Segoe UI",
    "colors": {
        "shirt": "#4f8bd6",
        "hair": "#4a2f27",
        "skin": "#f2c29b",
        "pants": "#3b3b55",
    },
    "greetings": {
        "morning": ["Good morning! Coffee first?", "Morning! Big day today.", "Rise and grind!"],
        "afternoon": ["Good afternoon!", "Afternoon! How's it going?", "Halfway there!"],
        "evening": ["Good evening!", "Evening! Winding down?", "Nice work today."],
        "late_night": ["It's late... go to sleep?", "Night owl mode, huh?", "Still up? Me too."],
    },
    "punch_lines": ["ouch!", "why?!", "ok ok I'm working", "hey!", "that hurt...", "what did I do?"],
    "ko_lines": ["...really?", "I'm telling HR.", "ok that's enough.", "rude.", "my head..."],
    "wake_lines": ["oh! you're back", "*yawn* hi", "I wasn't sleeping!"],
    "hot_lines": ["it's getting hot in here", "your CPU is cooking me", "fan... need fan..."],
    "typing_lines": ["coding time!", "let's ship it", "*clack clack*"],
    "held_lines": ["whoa!", "put me down!", "wheee", "where are we going?"],
    "dance_lines": ["this is my song!", "dance break!", "turn it up!"],
    "revenge_lines": ["you asked for it!", "my turn!", "that's it!", "say sorry!"],
    "closet_lines": ["new fit!", "how do I look?", "drip check.", "dressed to impress"],
    "dance_fail_lines": ["how does she do that?!", "whoa... dizzy", "nailed it. (not)",
                         "my legs don't bend like that"],
    "partner_hello_lines": ["yalla, let's dance!", "dance with me!", "this song!!"],
    "partner_bye_lines": ["yalla, bye!", "ma'a el-salama!", "bye bye!"],
    "partner_scream_lines": ["AAAAAH!!", "NOT THE AK!!", "I'M OUT!!"],
}

CORNERS = ("bottom-right", "bottom-left", "bottom-center", "top-right", "top-left", "top-center")
OUTFITS = ("default", "hoodie", "suit", "pajamas", "headset", "military")
LINE_KEYS = ("punch_lines", "ko_lines", "wake_lines", "hot_lines", "typing_lines",
             "held_lines", "dance_lines", "revenge_lines", "closet_lines", "dance_fail_lines",
             "partner_hello_lines", "partner_bye_lines", "partner_scream_lines")


def app_dir():
    if getattr(sys, "frozen", False):
        return os.path.dirname(sys.executable)
    return os.path.dirname(os.path.abspath(sys.argv[0]))


def _merge(base, over):
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _merge(out[k], v)
        else:
            out[k] = v
    return out


def _num(v, lo, hi, default, cast=int):
    try:
        v = cast(v)
    except (TypeError, ValueError):
        return default
    return max(lo, min(hi, v))


def _str_list(v, default):
    if isinstance(v, list):
        v = [s for s in v if isinstance(s, str) and s.strip()]
        if v:
            return v
    return list(default)


def _sanitize(cfg):
    d = DEFAULTS
    cfg["fps"] = _num(cfg["fps"], 1, 10, d["fps"])  # hard cap: 10 FPS
    cfg["scale"] = _num(cfg["scale"], 1, 6, d["scale"])
    cfg["screen"] = _num(cfg["screen"], 0, 16, 0)
    for name in ("desk", "bed", "closet"):
        f = cfg[name] if isinstance(cfg[name], dict) else {}
        cfg[name] = {
            "corner": f.get("corner") if f.get("corner") in CORNERS else d[name]["corner"],
            "x": _num(f.get("x"), -5000, 10000, d[name]["x"]),
            "y": _num(f.get("y"), -5000, 10000, d[name]["y"]),
        }
    cfg["furniture_on_top"] = bool(cfg["furniture_on_top"])
    if cfg["outfit"] not in OUTFITS:
        cfg["outfit"] = "default"
    cfg["revenge_mode"] = bool(cfg["revenge_mode"])
    cfg["revenge_cooldown_seconds"] = _num(cfg["revenge_cooldown_seconds"], 0, 600, 3, float)
    cfg["dance_partner"] = bool(cfg["dance_partner"])
    cfg["system_check_seconds"] = _num(cfg["system_check_seconds"], 1, 10, 2, float)
    cfg["sleep_after_seconds"] = _num(cfg["sleep_after_seconds"], 10, 86400, 300, float)
    cfg["cpu_hot_percent"] = _num(cfg["cpu_hot_percent"], 5, 100, 70, float)
    cfg["work_apps"] = _str_list(cfg["work_apps"], d["work_apps"])
    cfg["music_detection"] = bool(cfg["music_detection"])
    cfg["music_check_seconds"] = _num(cfg["music_check_seconds"], 1, 30, 3, float)
    cfg["audio_pulse"] = bool(cfg["audio_pulse"])
    cfg["run_chance"] = _num(cfg["run_chance"], 0.0, 1.0, 0.3, float)
    cfg["pause_on_fullscreen"] = bool(cfg["pause_on_fullscreen"])
    if not isinstance(cfg["hotkey"], str):
        cfg["hotkey"] = d["hotkey"]
    if not isinstance(cfg["bubble_font"], str):
        cfg["bubble_font"] = d["bubble_font"]
    if not isinstance(cfg["colors"], dict):
        cfg["colors"] = copy.deepcopy(d["colors"])
    if not isinstance(cfg["greetings"], dict):
        cfg["greetings"] = {}
    for k, v in d["greetings"].items():
        cfg["greetings"][k] = _str_list(cfg["greetings"].get(k), v)
    for k in LINE_KEYS:
        cfg[k] = _str_list(cfg[k], d[k])


def load():
    """Returns (cfg, path, error_or_None). Writes a default config on first run."""
    path = os.path.join(app_dir(), "config.json")
    user, err = {}, None
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8-sig") as f:
                user = json.load(f)
            if not isinstance(user, dict):
                user, err = {}, "top level must be a JSON object"
        except (OSError, ValueError) as ex:
            user, err = {}, str(ex)
    else:
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(DEFAULTS, f, indent=2)
        except OSError:
            pass
    cfg = _merge(DEFAULTS, user)
    _sanitize(cfg)
    return cfg, path, err


def save(path, updates):
    """Write a few keys back to config.json, keeping everything else the user wrote.

    Leaves a file it cannot parse alone, so a typo never wipes someone's config.
    Returns True on success.
    """
    data = {}
    if os.path.exists(path):
        try:
            with open(path, encoding="utf-8-sig") as f:
                data = json.load(f)
        except (OSError, ValueError):
            return False
        if not isinstance(data, dict):
            return False
    else:
        data = copy.deepcopy(DEFAULTS)
    data.update(updates)
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp, path)
    except OSError:
        return False
    return True
