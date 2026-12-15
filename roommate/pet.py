"""The roommate's brain: a state machine that turns time + system signals
into frames for the character window, the dance partner's window and the
revenge overlay. No Qt here.

World coordinates are screen pixels (Qt device-independent pixels); the
character's position is the bottom-centre of their feet. Everything drawn
inside a window uses window-local art pixels (scaled by S).

Timing uses the pet's own clock, which only advances while rendering runs,
so pausing never makes animations skip ahead.
"""
import math
import random
from collections import deque

CHAR_W, CHAR_H = 14, 18

# Character window layout, in art pixels
WIN_W, WIN_H = 48, 50
FEET = (24, 47)          # feet bottom-centre inside the window
STAND = (17, 29)         # sprite top-left when standing
SIT = (17, 31)
LIE = (15, 34)
DESK_SEAT = (17, 18)     # sitting behind the desk
DESK_SET_AT = (9, 23)    # desk-set image (desk top-left lands at 10,32)
LAPTOP_AT = (21, 28)
BED_AT = (6, 20)
BED_LIE = (18, 28)
BLANKET_AT = (11, 33)
CLOSET_W, CLOSET_H = 22, 34
CLOSET_AT = (13, 13)     # closed closet inside the character window
# Where the character window sits relative to the furniture windows (art px)
DESK_OFFSET = (-9, -23)
BED_OFFSET = (-6, -20)
CLOSET_OFFSET = (-CLOSET_AT[0], -CLOSET_AT[1])

OUTFITS = ("default", "hoodie", "suit", "pajamas", "headset", "military")

WALK_SPEED, RUN_SPEED = 12.0, 32.0   # art pixels per second
INTERRUPTIBLE = ("idle", "walk", "pose", "sleep", "type", "hot", "dance")
SHAKE = ((1, -1), (-1, 1), (1, 1), (-1, -1), (0, 1), (1, 0))
BEAM_COLORS = 5
POSES = (("happy", "big", "flail"), ("happy", "smile", "hips"), ("open", "smile", "wave1"),
         ("look_r", "smile", "hips"))
DANCE_MOVES = (("wave1", "walk1", -1, 0), ("flail", "stand", 0, -1),
               ("wave2", "walk2", 1, 0), ("hips", "stand", 0, -1))

# Punch timeline (seconds). The window ticks with dt=0 right after a click
# and restarts its frame timer, so the flash is exactly one frame.
P_FLASH, P_KNOCK, P_DIZZY_END, P_END = 0.05, 0.3, 1.8, 3.0
# KO timeline (seconds)
K_FLASH, K_FALL, K_DOWN_END, K_SIT_END, K_END = 0.05, 0.35, 3.35, 3.8, 6.0
BURST_END = 0.15
COMBO_CLICKS, COMBO_WINDOW = 3, 2.0

# Revenge (seconds unless noted)
R_WINDUP = 0.45          # punch -> gun comes out
R_DRAW = 0.35            # aiming before the first shot
R_FIRE, R_EXTEND, R_MAX = 2.0, 1.0, 5.0
R_HOLSTER = 0.5
FIRE_RATE = 8.0          # shots per second
BULLET_SPEED = 800.0     # art px per second
TRACER_LEN = 9           # art px
IMPACT_LIFE = 3.0
MAX_IMPACTS = 60
GUN_PIVOT = (6, 3)       # grip, in AK sprite pixels (sprites.AK)
GUN_MUZZLE = (19, 1)
HAND_R = (30, 41)        # grip hand in the character window, aiming right / left
HAND_L = (17, 41)

# Closet (seconds)
C_IN, C_SWAP, C_OUT = 0.5, 2.0, 2.7

# Dance partner window (art px)
PW, PH = 36, 44
P_SPRITE = (9, 19)       # 18 x 24 dancer sprite
P_FEET = (18, 43)
P_HAND = (23, 30)        # right hand when raised (cane spins here)
P_GAP = 17               # feet-to-feet distance while dancing
P_SPEED, P_FLEE = 40.0, 110.0
PHRASE = 8               # beats per dance phrase (4 beats per second)
PARTNER_MOVES = {"belly": ("hips", "cane", "twirl", "arms"),
                 "tanoura": ("spin", "raise", "arms", "spin")}
COPY = {"hips": "hips", "cane": "cane", "twirl": "spin", "spin": "spin", "raise": "arms",
        "arms": "arms"}
FAILABLE = ("hips", "cane", "spin")


def _clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def greeting_key(hour):
    if 5 <= hour < 12:
        return "morning"
    if 12 <= hour < 17:
        return "afternoon"
    if 17 <= hour < 23:
        return "evening"
    return "late_night"


class Partner:
    """The dance partner: walks in, dances next to the roommate, walks off."""

    def __init__(self, kind, x, y, side, clock):
        self.kind = kind          # 'belly' or 'tanoura'
        self.x, self.y = x, y     # feet, screen px
        self.side = side          # which side of the roommate she dances on
        self.face = -side
        self.mode, self.t0 = "enter", clock
        self.exit_x = x
        self.bubble = None


class Pet:
    def __init__(self, cfg, scale, rng=None):
        self.cfg = cfg
        self.S = scale
        self.rng = rng or random.Random()
        self.clock = 0.0
        self.area = (0.0, 0.0, 1920.0, 1040.0)
        self.screen_rect = (0.0, 0.0, 1920.0, 1080.0)
        self.fx, self.fy = 960.0, 1040.0
        self.desk_seat = self.bed_origin = self.closet_origin = (0.0, 0.0)
        self.desk_approach = self.bed_approach = self.closet_approach = (0.0, 0.0)
        self.closet_rect = (0.0, 0.0, 0.0, 0.0)
        self.mode, self.t0 = "idle", 0.0
        self.target, self.after, self.running = (self.fx, self.fy), "idle", False
        self.idle_for = 3.0
        self.pose = POSES[0]
        self.look, self.next_look = "open", 2.0
        self.blink_until, self.next_blink = 0.0, 2.0
        self.bubble = None            # (text, until)
        self.clicks = deque()
        self.hit_dir = 1
        self.kb_from = self.kb_to = self.fx
        self.shake_t0, self.shake_len, self.shake_amp = -99.0, 0.0, 0
        self.spoke = self.swapped = False
        self.last_hot_line = self.last_dance_line = -999.0
        self.rect = (STAND[0], STAND[1], CHAR_W, CHAR_H)
        # inputs
        self.idle_secs, self.hot, self.working, self.music = 0.0, False, False, False
        self.force_sleep = self.force_dance = False
        self.peak = None              # audio peak 0..1 while dancing, if available
        self.cursor = (0.0, 0.0)      # screen px, updated by the window every frame
        # revenge
        self.revenge_on = bool(cfg.get("revenge_mode", True))
        self.revenge_ready = 0.0
        self.punch_revenge = self.ko_revenge = False
        self.fire_end = R_DRAW + R_FIRE
        self.shot_acc, self.last_shot, self.flash_until = 0.0, -99.0, -99.0
        self.bullets, self.impacts, self.casings = [], [], []
        # wardrobe
        self.outfit = cfg.get("outfit", "default")
        if self.outfit not in OUTFITS:
            self.outfit = "default"
        self.pj = False               # pajamas while sleeping from the menu
        self.closet_pending = False
        self.on_outfit = None         # callback(outfit) when it changes
        # dance partner
        self.partner_on = bool(cfg.get("dance_partner", True))
        self.pt = None
        self.partner_back = 0.0
        self.phrase_idx, self.phrase_move, self.phrase_kind = None, None, "copy"

    # ------------------------------------------------------------ layout
    def set_layout(self, area, screen, desk_pos, bed_pos, closet_pos):
        """area/screen = (left, top, right, bottom); *_pos = furniture window top-left."""
        S = self.S
        self.area = tuple(float(v) for v in area)
        self.screen_rect = tuple(float(v) for v in screen)
        self.desk_seat = (desk_pos[0] + DESK_OFFSET[0] * S, desk_pos[1] + DESK_OFFSET[1] * S)
        self.desk_approach = self.clamp_feet(desk_pos[0] + 15 * S, desk_pos[1] + 24 * S)
        self.bed_origin = (bed_pos[0] + BED_OFFSET[0] * S, bed_pos[1] + BED_OFFSET[1] * S)
        self.bed_approach = self.clamp_feet(bed_pos[0] + 17 * S, bed_pos[1] + 28 * S)
        cx, cy = closet_pos
        self.closet_origin = (cx + CLOSET_OFFSET[0] * S, cy + CLOSET_OFFSET[1] * S)
        self.closet_approach = (cx + (CLOSET_W // 2) * S, cy + CLOSET_H * S)
        self.closet_rect = (cx, cy, cx + CLOSET_W * S, cy + CLOSET_H * S)
        self.fx, self.fy = self.clamp_feet(self.fx, self.fy)

    def clamp_feet(self, x, y):
        l, t, r, b = self.area
        S = self.S
        return (float(_clamp(x, l + FEET[0] * S, r - (WIN_W - FEET[0]) * S)),
                float(_clamp(y, t + FEET[1] * S, b)))

    def spawn(self, x, y):
        self.fx, self.fy = self.clamp_feet(x, y)

    @property
    def outfit_now(self):
        return "pajamas" if self.pj else self.outfit

    # ------------------------------------------------------------- inputs
    def update_sensors(self, idle_secs, cpu, working, music):
        self.idle_secs = idle_secs
        thr = self.cfg["cpu_hot_percent"]
        if cpu >= thr:
            self.hot = True
        elif cpu < thr - 10:
            self.hot = False
        self.working = working
        self.music = music

    def greet(self, hour):
        self._set("greet")
        lines = self.cfg["greetings"].get(greeting_key(hour)) or ["Hi!"]
        self.say(self.rng.choice(lines), 4.0, force=True)

    def set_force_sleep(self, on):
        self.force_sleep = on
        if on:
            self.force_dance = False
        else:
            self.idle_secs = 0.0

    def set_force_dance(self, on):
        self.force_dance = on
        if on:
            self.force_sleep = False

    def set_revenge(self, on):
        self.revenge_on = on

    def set_partner(self, on):
        self.partner_on = on

    def request_closet(self):
        """Menu: walk to the closet and change into the next outfit."""
        self.closet_pending = True
        self.force_sleep = False

    def _leave_furniture(self):
        if self.mode == "type":
            self.fx, self.fy = self.desk_approach
        elif self.mode == "sleep":
            self.fx, self.fy = self.bed_approach

    def click(self, lx):
        """Left click on the character: punch, or KO on a 3-click combo."""
        t = self.clock - self.t0
        if self.mode == "ko" and t < K_SIT_END:
            return  # already knocked out, leave them alone
        now = self.clock
        self.idle_secs = 0.0  # a click is input: don't walk back to bed
        if self.mode == "revenge" and t >= R_DRAW:
            # punched mid-attack: keep firing for longer
            self.fire_end = min(R_DRAW + R_MAX, max(self.fire_end, t) + R_EXTEND)
            self.flash_until = now + 0.05
            return
        self.clicks.append(now)
        while self.clicks and now - self.clicks[0] > COMBO_WINDOW:
            self.clicks.popleft()
        self.hit_dir = 1 if lx < self.rect[0] + self.rect[2] / 2.0 else -1
        self._leave_furniture()
        self.bubble = None
        if len(self.clicks) >= COMBO_CLICKS:
            self.clicks.clear()
            self.ko_revenge = self.revenge_on
            self._set("ko")
            dist, self.shake_len, self.shake_amp = 7, 0.5, 6
        else:
            self.punch_revenge = self.revenge_on and now >= self.revenge_ready
            self._set("punch")
            dist, self.shake_len, self.shake_amp = 4, 0.35, 4
        self.shake_t0 = now
        self.kb_from = self.fx
        self.kb_to = self.clamp_feet(self.fx + self.hit_dir * dist * self.S, self.fy)[0]

    def start_drag(self):
        self.idle_secs = 0.0
        self.bubble = None
        self._set("held")
        if self.rng.random() < 0.5:
            self.say(self._line("held_lines"))

    def drag_to(self, cursor_x, cursor_y):
        # hold them by the head: cursor sits near the top of the sprite
        self.fx, self.fy = cursor_x, cursor_y + 15 * self.S

    def drop(self):
        if self._over_closet():
            self.fx, self.fy = self.closet_approach
            self._set("closet")
        else:
            self.fx, self.fy = self.clamp_feet(self.fx, self.fy)
            self._set("land")

    def _over_closet(self):
        l, t, r, b = self.closet_rect
        m = 4 * self.S
        cx, cy = self.fx, self.fy - 9 * self.S   # middle of the sprite
        return r > l and l - m <= cx <= r + m and t - m <= cy <= b + m

    def say(self, text, secs=None, force=False):
        if not text or (self.bubble and not force):
            return
        secs = secs or max(2.2, 1.2 + 0.07 * len(text))
        self.bubble = (text, self.clock + secs)

    def _line(self, key):
        lines = self.cfg.get(key) or []
        return self.rng.choice(lines) if lines else ""

    # -------------------------------------------------------------- logic
    def _set(self, mode):
        prev = self.mode
        if prev == "revenge" and mode != "revenge":
            self.revenge_ready = self.clock + self.cfg.get("revenge_cooldown_seconds", 3.0)
        if prev == "sleep" and mode != "sleep":
            self.pj = False
        self.mode, self.t0, self.spoke, self.swapped = mode, self.clock, False, False
        if mode == "idle":
            self.idle_for = self.rng.uniform(2.0, 6.0)
        elif mode == "sleep":
            self.pj = self.force_sleep
        elif mode == "closet":
            self.closet_pending = False
        elif mode == "type" and self.rng.random() < 0.4:
            self.say(self._line("typing_lines"))
        elif mode == "dance" and self.clock - self.last_dance_line > 120:
            self.last_dance_line = self.clock
            self.say(self._line("dance_lines"))

    def _walk_to(self, tx, ty, after, run=False):
        tx, ty = self.clamp_feet(tx, ty)
        if math.hypot(tx - self.fx, ty - self.fy) < 1.0:
            self.fx, self.fy = tx, ty
            self._set(after)
        else:
            self.target, self.after, self.running = (tx, ty), after, run
            self._set("walk")

    def _want(self):
        if self.closet_pending:
            return "closet"
        if self.force_sleep:
            return "sleep"
        if self.force_dance:
            return "dance"
        if self.idle_secs >= self.cfg["sleep_after_seconds"]:
            return "sleep"
        if self.hot:
            return "hot"
        if self.working:
            return "type"
        if self.music:
            return "dance"
        return "wander"

    def _brain(self):
        want = self._want()
        m = self.mode
        going = self.after if m == "walk" else None
        # leave furniture / abandon trips that are no longer wanted
        if m == "sleep" and want != "sleep":
            self._leave_furniture()
            self._set("wake")
            self.say(self._line("wake_lines"))
            return
        if m == "type" and want != "type":
            self._leave_furniture()
            self._set("idle")
            return
        if going in ("sleep", "type", "closet") and want != going:
            self._set("idle")
            return
        if want == "closet":
            if going != "closet":
                self._walk_to(*self.closet_approach, "closet")
        elif want == "sleep":
            if m != "sleep" and going != "sleep":
                self._walk_to(*self.bed_approach, "sleep")
        elif want == "type":
            if m != "type" and going != "type":
                self._walk_to(*self.desk_approach, "type")
        elif want == "hot":
            if m != "hot":
                self._set("hot")
                if self.clock - self.last_hot_line > 60:
                    self.last_hot_line = self.clock
                    self.say(self._line("hot_lines"))
        elif want == "dance":
            if m != "dance":
                self._set("dance")
        elif m in ("hot", "dance"):
            self._set("idle")

    def _start_revenge(self):
        self._set("revenge")
        self.fire_end = R_DRAW + R_FIRE
        self.shot_acc = 0.99          # first shot on the first firing frame
        self.say(self._line("revenge_lines"), 2.5, force=True)
        pt = self.pt
        if pt and pt.mode != "flee":
            self._partner_set("flee")
            self._partner_say(self._line("partner_scream_lines"), 3.0)

    def _update(self, dt):
        t = self.clock - self.t0
        m = self.mode
        S = self.S
        c = self.clock
        if m == "idle":
            if t > self.idle_for:
                roll = self.rng.random()
                if roll < 0.2:
                    self.pose = self.rng.choice(POSES)
                    self._set("pose")
                elif roll < 0.35:
                    self._set("idle")
                else:
                    l, top, r, b = self.area
                    tx = self.rng.uniform(l, r)
                    ty = self.rng.uniform(top, b)
                    self._walk_to(tx, ty, "idle", self.rng.random() < self.cfg["run_chance"])
        elif m == "walk":
            dx, dy = self.target[0] - self.fx, self.target[1] - self.fy
            dist = math.hypot(dx, dy)
            step = (RUN_SPEED if self.running else WALK_SPEED) * S * dt
            if dist <= step:
                self.fx, self.fy = self.target
                self._set(self.after)
            else:
                self.fx += dx / dist * step
                self.fy += dy / dist * step
        elif m == "pose":
            if t > 1.6:
                self._set("idle")
        elif m == "greet":
            if t > 3.2:
                self._set("idle")
        elif m in ("wake", "land"):
            if t > (1.0 if m == "wake" else 0.6):
                self._set("idle")
        elif m == "punch":
            k = min(1.0, t / P_KNOCK)
            self.fx = self.kb_from + (self.kb_to - self.kb_from) * k
            if self.punch_revenge:
                if t >= R_WINDUP:
                    self._start_revenge()
            else:
                if t >= P_DIZZY_END and not self.spoke:
                    self.spoke = True
                    self.say(self._line("punch_lines"), force=True)
                if t > P_END:
                    self._set("idle")
        elif m == "ko":
            k = _clamp((t - K_FLASH) / (K_FALL - K_FLASH), 0.0, 1.0)
            self.fx = self.kb_from + (self.kb_to - self.kb_from) * k
            if t >= K_SIT_END and self.ko_revenge:
                self._start_revenge()   # gets up shooting instead of sulking
            else:
                if t >= K_SIT_END and not self.spoke:
                    self.spoke = True
                    self.say(self._line("ko_lines"), force=True)
                if t > K_END:
                    self._set("idle")
        elif m == "revenge":
            if R_DRAW <= t < self.fire_end:
                self.shot_acc += dt * FIRE_RATE
                while self.shot_acc >= 1.0:
                    self.shot_acc -= 1.0
                    self._shoot()
            if t > self.fire_end + R_HOLSTER:
                self._set("idle")
        elif m == "closet":
            if t >= C_IN and not self.spoke:
                self.spoke = True
                self.say("*rustle rustle*", C_SWAP - C_IN, force=True)
            if t >= C_SWAP and not self.swapped:
                self.swapped = True
                self.outfit = OUTFITS[(OUTFITS.index(self.outfit) + 1) % len(OUTFITS)]
                if self.on_outfit:
                    self.on_outfit(self.outfit)
            if t > C_OUT:
                self.pose = ("happy", "big", "hips")
                self._set("pose")
                self.say(self._line("closet_lines"), force=True)
        elif m == "dance":
            pt = self.pt
            if pt and pt.mode == "dance":
                beat = int(c * 4)
                phrase = beat // PHRASE
                if phrase != self.phrase_idx:
                    self.phrase_idx = phrase
                    move = self.rng.choice(PARTNER_MOVES[pt.kind])
                    roll = self.rng.random()
                    self.phrase_move = move
                    self.phrase_kind = ("hi5" if roll < 0.2 else
                                        "fail" if roll < 0.5 and COPY[move] in FAILABLE else "copy")
                    self.spoke = False
                if (self.phrase_kind == "fail" and beat % PHRASE >= 4 and not self.spoke
                        and self.bubble is None):
                    self.spoke = True
                    if self.rng.random() < 0.6:
                        self.say(self._line("dance_fail_lines"))

        self._update_shots(dt)
        self._update_partner(dt)
        if c >= self.next_blink:
            self.blink_until = c + 0.15
            self.next_blink = c + self.rng.uniform(2.5, 5.5)
        if c >= self.next_look:
            self.look = self.rng.choice(("open", "open", "look_l", "look_r"))
            self.next_look = c + self.rng.uniform(1.2, 3.5)
        if self.bubble and c > self.bubble[1]:
            self.bubble = None

    def tick(self, dt):
        dt = _clamp(dt, 0.0, 0.25)
        self.clock += dt
        if self.mode in INTERRUPTIBLE:
            self._brain()
        self._update(dt)
        return self.frame()

    # ------------------------------------------------------------ revenge
    def _origin(self):
        S = self.S
        return self.fx - FEET[0] * S, self.fy - FEET[1] * S

    def _aim(self):
        """-> side (+1 right / -1 left), angle bucket, hand (art px), muzzle (art px), barrel dir."""
        S = self.S
        ox, oy = self._origin()
        cx, cy = self.cursor
        side = 1 if cx >= ox + FEET[0] * S else -1
        hx, hy = HAND_R if side > 0 else HAND_L
        dx = cx - (ox + hx * S)
        dy = cy - (oy + hy * S)
        elev = math.degrees(math.atan2(-dy, abs(dx) + 1e-6))
        bucket = int(round(_clamp(elev, -45.0, 75.0) / 15.0))
        rad = math.radians(-15 * bucket if side > 0 else 15 * bucket)
        ca, sa = math.cos(rad), math.sin(rad)
        vx, vy = (GUN_MUZZLE[0] - GUN_PIVOT[0]) * side, GUN_MUZZLE[1] - GUN_PIVOT[1]
        mx, my = hx + vx * ca - vy * sa, hy + vx * sa + vy * ca
        return side, bucket, (hx, hy), (mx, my), (side * ca, side * sa)

    def _shoot(self):
        S, c, rng = self.S, self.clock, self.rng
        side, _, (hx, hy), (mx, my), _ = self._aim()
        ox, oy = self._origin()
        sx, sy = ox + mx * S, oy + my * S
        l, t, r, b = self.screen_rect
        tx = _clamp(self.cursor[0] + rng.uniform(-5, 5) * S, l + 1, r - 2)
        ty = _clamp(self.cursor[1] + rng.uniform(-5, 5) * S, t + 1, b - 2)
        travel = max(0.05, math.hypot(tx - sx, ty - sy) / (BULLET_SPEED * S))
        self.bullets.append((c, sx, sy, tx, ty, c + travel,
                             rng.choice(("hole1", "hole2")), rng.random() < 0.5))
        if len(self.casings) < 12:
            self.casings.append([hx + 2 * side, hy - 2, -side * rng.uniform(15, 30),
                                 -rng.uniform(25, 40), c, False])
        self.last_shot = c
        self.shake_t0, self.shake_len, self.shake_amp = c, 0.12, 1

    def _update_shots(self, dt):
        c = self.clock
        if self.bullets:
            flying = []
            for bl in self.bullets:
                if c >= bl[5]:
                    self.impacts.append((bl[3], bl[4], bl[6], bl[7], bl[5]))
                else:
                    flying.append(bl)
            self.bullets = flying
        if self.impacts:
            self.impacts = [i for i in self.impacts if c - i[4] < IMPACT_LIFE][-MAX_IMPACTS:]
        if self.casings:
            for cs in self.casings:
                cs[3] += 160.0 * dt
                cs[0] += cs[2] * dt
                cs[1] += cs[3] * dt
                if cs[1] >= FEET[1] - 1 and cs[3] > 0:
                    cs[1] = FEET[1] - 1
                    if cs[5]:
                        cs[2] = cs[3] = 0.0
                    else:
                        cs[5] = True
                        cs[3] *= -0.35
                        cs[2] *= 0.5
            self.casings = [cs for cs in self.casings if c - cs[4] < 1.0]

    def _shots_frame(self):
        if not (self.bullets or self.impacts):
            return None
        c, S = self.clock, self.S
        tracers = []
        for tf, x0, y0, x1, y1, th, _, _ in self.bullets:
            dist = max(1.0, math.hypot(x1 - x0, y1 - y0))
            p = _clamp((c - tf) / (th - tf), 0.0, 1.0)
            q = max(0.0, p - TRACER_LEN * S / dist)
            tracers.append((int(x0 + (x1 - x0) * q), int(y0 + (y1 - y0) * q),
                            int(x0 + (x1 - x0) * p), int(y0 + (y1 - y0) * p)))
        impacts = []
        for x, y, var, flip, th in self.impacts:
            a = 1.0 - (c - th) / IMPACT_LIFE
            if a > 0:
                impacts.append((int(x), int(y), var, flip, int(a * 16) * 16 + 15))
        return tuple(tracers), tuple(impacts)

    # ------------------------------------------------------------ partner
    def _partner_say(self, text, secs=None):
        if self.pt and text:
            self.pt.bubble = (text, self.clock + (secs or max(2.0, 1.0 + 0.07 * len(text))))

    def _partner_set(self, mode):
        pt = self.pt
        pt.mode, pt.t0 = mode, self.clock
        if mode in ("leave", "flee"):
            l, _, r, _ = self.area
            if mode == "flee":
                right = pt.x >= self.fx
            else:
                right = pt.side > 0
            pt.exit_x = r + (PW - P_FEET[0] + 2) * self.S if right else l - (P_FEET[0] + 2) * self.S
            pt.face = 1 if right else -1

    def _slot(self, pt):
        l, _, r, _ = self.area
        S = self.S
        x = self.fx + pt.side * P_GAP * S
        if not (l + P_FEET[0] * S <= x <= r - (PW - P_FEET[0]) * S):
            pt.side = -pt.side
            x = self.fx + pt.side * P_GAP * S
        return x, self.fy

    def _partner_move(self, pt, tx, ty, step):
        dx, dy = tx - pt.x, ty - pt.y
        dist = math.hypot(dx, dy)
        if abs(dx) > 0.5:
            pt.face = 1 if dx > 0 else -1
        if dist <= step:
            pt.x, pt.y = tx, ty
            return True
        pt.x += dx / dist * step
        pt.y += dy / dist * step
        return False

    def _update_partner(self, dt):
        dancing = self.mode == "dance"
        pt = self.pt
        if pt is None:
            if dancing and self.partner_on and self.clock >= self.partner_back:
                l, _, r, _ = self.area
                S = self.S
                side = 1 if self.fx + (P_GAP + 20) * S < r else -1
                start = r + (PW - P_FEET[0] + 2) * S if side > 0 else l - (P_FEET[0] + 2) * S
                self.pt = Partner(self.rng.choice(("belly", "tanoura")), start, self.fy, side,
                                  self.clock)
                self.phrase_idx = None
            return
        c, S = self.clock, self.S
        t = c - pt.t0
        if pt.bubble and c > pt.bubble[1]:
            pt.bubble = None
        m = pt.mode
        if m in ("enter", "dance", "wait") and not self.partner_on:
            self._partner_set("bye")
            self._partner_say(self._line("partner_bye_lines"))
            return
        if m in ("enter", "dance", "wait"):
            sx, sy = self._slot(pt)
            if m == "enter":
                if self._partner_move(pt, sx, sy, P_SPEED * S * dt):
                    self._partner_set("dance" if dancing else "wait")
                    if dancing and self.rng.random() < 0.7:
                        self._partner_say(self._line("partner_hello_lines"))
            elif math.hypot(sx - pt.x, sy - pt.y) > 2 * S:
                self._partner_set("enter")
            elif m == "dance":
                pt.face = -pt.side
                if not dancing:
                    self._partner_set("wait")
            elif dancing:
                self._partner_set("dance")
            elif t > 2.0:
                self._partner_set("bye")
                self._partner_say(self._line("partner_bye_lines"))
        elif m == "bye":
            if dancing and self.partner_on:
                self._partner_set("enter")
            elif t > 1.4:
                self._partner_set("leave")
        elif m == "leave":
            if dancing and self.partner_on:
                self._partner_set("enter")
            elif self._partner_move(pt, pt.exit_x, pt.y, P_SPEED * S * dt):
                self.pt = None
        elif m == "flee":
            if self._partner_move(pt, pt.exit_x, pt.y, P_FLEE * S * dt):
                self.pt = None
                self.partner_back = c + 12.0   # she needs a minute after that

    def _level(self):
        pulse = abs(math.sin(self.clock * math.pi * 2))  # ~2 pulses per second
        return min(1.0, max(pulse * 0.6, self.peak or 0.0))

    def _partner_frame(self):
        pt = self.pt
        if pt is None:
            return None
        c, S = self.clock, self.S
        t = c - pt.t0
        beat = int(c * 4)
        hp = int(c * 8) % 2
        kind = pt.kind
        eyes = "look_r" if pt.face > 0 else "look_l"
        mouth, arms, sway, back, spin, flare, step = "smile", "down", 0, False, 0, False, 0
        glow = kind == "tanoura" and self.mode == "dance" and self._level() > 0.45
        dx = dy = 0
        extra = []
        m = pt.mode
        if m in ("enter", "leave", "flee"):
            fast = m == "flee"
            ph = int(c * (12 if fast else 6)) % 2
            step, dy, spin = 1 + ph, -ph, int(c * 6)
            if fast:
                eyes, mouth, arms = "hurt", "open", "flee"
        elif m == "wait":
            arms, dy = "hip", -(beat % 2)
        elif m == "bye":
            eyes, mouth = "happy", "big"
            arms = "wave1" if int(t * 5) % 2 else "wave2"
        else:  # dance
            b = beat % PHRASE
            move = self.phrase_move or PARTNER_MOVES[kind][0]
            eyes, mouth = "happy", "big" if beat % 2 else "smile"
            if self.phrase_kind == "hi5" and b in (3, 4):
                arms = "hi5_l" if pt.side > 0 else "hi5_r"
                dx = -pt.side
            elif move == "hips":
                arms, sway = "hip", (-1, 1)[hp]
            elif move == "cane":
                arms, sway = "cane", (-1, 0, 1, 0)[beat % 4]
                extra.append((("fx", f"cane{int(c * 10) % 8}", 0), P_HAND[0] - 5, P_HAND[1] - 5))
            elif move == "twirl":
                arms, flare = "out", True
                back = int(c * 4) % 2 == 1
            elif move == "spin":
                arms, spin = "out", int(c * 10)
            elif move == "raise":
                arms, flare, spin = "up", True, int(c * 15)
            else:  # arms
                arms = "up" if beat % 2 else "out"
                sway = (-1, 1)[beat % 2] if kind == "belly" else 0
                spin = int(c * 5)
        if kind == "belly":
            spin = 0
        else:
            sway = 0
        key = ("dancer", kind, eyes, mouth, arms, sway, back, spin % 10, flare, glow, step)
        layers = ((key, P_SPRITE[0], P_SPRITE[1]),) + tuple(extra)
        ox = pt.x - P_FEET[0] * S + dx * S
        oy = pt.y - P_FEET[1] * S + dy * S
        bubble = None
        if pt.bubble:
            bubble = (pt.bubble[0], int(ox + P_FEET[0] * S), int(oy + (P_SPRITE[1] - 1) * S))
        return (int(round(ox)), int(round(oy))), (layers, (), 0), bubble

    # ------------------------------------------------------------ drawing
    def frame(self):
        """-> dict(origin, content, bubble, using, shots, partner).

        content = (layers, beams, beam_alpha); layers are (sprite key, lx, ly)
        in window art pixels; bubble = (text, screen x, screen y) of the tail tip;
        shots = (tracers, impacts) in screen px for the overlay, or None;
        partner = (origin, content, bubble) for the dance partner, or None.
        """
        c = self.clock
        t = c - self.t0
        m = self.mode
        S = self.S
        blink = c < self.blink_until
        outfit = self.outfit_now
        layers, front, beams = [], [], []
        alpha = 0
        origin = self._origin()
        anchor = (24, STAND[1] - 1)
        using = None
        x, y = STAND

        def char(eyes="open", mouth="smile", arms="down", legs="stand",
                 blush=False, flash=False, rot=0, at=STAND):
            layers.append((("char", eyes, mouth, arms, legs, blush, flash, rot, outfit),
                           at[0], at[1]))
            w, h = (CHAR_H, CHAR_W) if rot else (CHAR_W, CHAR_H)
            self.rect = (at[0], at[1], w, h)

        def fx(name, fx_x, fx_y, flip=0):
            front.append((("fx", name, flip), int(fx_x), int(fx_y)))

        def stars(cx, cy):
            for i in range(3):
                a = c * 4.0 + i * 2.0 * math.pi / 3.0
                sx = cx + round(math.cos(a) * 6)
                sy = cy + round(math.sin(a) * 2)
                if math.sin(a) > 0:
                    fx("star", sx - 2, sy - 2)
                else:
                    fx("star_s", sx - 1, sy - 1)

        def burst():
            if t < BURST_END:
                fx("burst", x - 4 if self.hit_dir > 0 else x + 11, y + 3)

        if m == "idle":
            char(eyes="closed" if blink else self.look)

        elif m == "walk":
            dx = self.target[0] - self.fx
            eyes = "closed" if blink else ("open" if abs(dx) < 2 else "look_r" if dx > 0 else "look_l")
            ph = int(c * (10 if self.running else 5)) % 2
            arms = ("run1" if ph else "run2") if self.running else "down"
            char(eyes=eyes, arms=arms, legs="walk1" if ph else "walk2")

        elif m == "pose":
            eyes, mouth, arms = self.pose
            char(eyes=eyes, mouth=mouth, arms=arms)

        elif m == "greet":
            ph = int(t * 4) % 2
            char(eyes="happy", mouth="big" if ph else "smile", arms="wave1" if ph else "wave2")
            if t < 2.0:
                fx("heart", x + 12, y - 3 - int(t * 3))

        elif m == "hot":
            ph = int(c * 4) % 2
            char(eyes="closed" if blink else "open", mouth="open", arms="fan2" if ph else "fan1",
                 blush=True)
            fx("fan", x + 11 if ph else x + 10, y + 5)
            p1 = (c * 1.2) % 1.0
            if p1 < 0.85:
                fx("drop", x, y + 3 + int(p1 * 7))
            p2 = (c * 1.2 + 0.5) % 1.0
            if p2 < 0.6:
                fx("drop", x + 3 - int(p2 * 4), y - 2 - int(p2 * 4))

        elif m == "dance":
            beat = int(c * 4)
            pt = self.pt
            toward = (1 if pt.x > self.fx else -1) if pt else 0
            look = "look_r" if toward > 0 else "look_l"
            eyes, mouth, legs, at = "happy", "big" if beat % 2 else "smile", "stand", None
            dx = dy = 0
            if pt and pt.mode == "dance" and self.phrase_move:
                b = beat % PHRASE
                move = COPY[self.phrase_move]
                hp = int(c * 8) % 2
                kind = self.phrase_kind
                if kind == "hi5" and b in (3, 4):
                    arms, mouth, dx = ("wave2" if toward > 0 else "hi_l"), "big", toward
                    if b == 4:
                        fx("burst", 24 + toward * 8 - 3, 34)
                elif b < 2 and kind != "hi5":
                    eyes, arms, dy = look, "down", -(beat % 2)    # watch her first
                elif kind == "fail" and b >= 4:
                    if move == "spin":                              # too dizzy
                        eyes, mouth, arms, legs = ("swirl1" if hp else "swirl2"), "wavy", "down", "sit"
                        at = SIT
                        stars(x + 7, SIT[1])
                    elif move == "cane":                            # tangled up
                        eyes, mouth, arms = "hurt", "frown", "flail"
                        fx("drop", x, y + 3)
                    else:                                           # stiff hips
                        eyes, mouth, arms = "closed", "flat", "down"
                        fx("drop", x, y + 3)
                elif move == "hips":
                    arms, dx = "hips", (-1, 1)[hp]
                elif move == "cane":
                    arms, legs = ("wave1", "walk1") if hp else ("wave2", "walk2")
                elif move == "spin":
                    eyes = ("look_l", "closed", "look_r", "open")[int(c * 8) % 4]
                    arms, legs = ("flail", "walk1") if hp else ("hips", "walk2")
                else:
                    arms, dy = ("flail" if beat % 2 else "wave1"), -hp
            else:
                arms, legs, dx, dy = DANCE_MOVES[beat % 4]
                if self.peak is not None and self.peak > 0.45:
                    dy = -1
                if pt and pt.mode == "enter":
                    eyes = look
            char(eyes=eyes, mouth=mouth, arms=arms, legs=legs, at=at or (x + dx, y + dy))
            level = self._level()
            alpha = int(60 + 150 * level)
            for i in range(4):
                a = c * 1.6 + i * math.pi / 2
                beams.append((24, 6, 24 + round(math.cos(a) * 22), 44 + round(math.sin(a) * 4),
                              (i + beat) % BEAM_COLORS))
            fx("disco1" if beat % 2 else "disco2", 21, 0)
            anchor = (24, -1)   # bubble above the disco ball

        elif m == "type":
            origin, using = self.desk_seat, "desk"
            ph = int(c * 6) % 2
            char(eyes="closed" if blink else "open", mouth="smile" if self.music else "flat",
                 arms="type1" if ph else "type2", legs="none", at=DESK_SEAT)
            layers.append((("deskset",), DESK_SET_AT[0], DESK_SET_AT[1]))
            fx("laptop", *LAPTOP_AT)
            for i in range(2):
                v = c * 0.6 + i * 0.5
                p = v % 1.0
                if p < 0.9:
                    if self.music:
                        name = "note" if i == 0 else "note2"
                    else:
                        name = "zero" if int(v) % 2 else "one"
                    fx(name, 13 if i == 0 else 33, 28 - int(p * 12))
            anchor = (24, DESK_SEAT[1] - 1)

        elif m == "sleep":
            origin, using = self.bed_origin, "bed"
            layers.append((("bed",), BED_AT[0], BED_AT[1]))
            char(eyes="closed", mouth="smile", rot=1, at=BED_LIE)
            fx("blanket", *BLANKET_AT)
            for i in range(2):
                p = (c * 0.4 + i * 0.5) % 1.0
                fx("z" if i == 0 else "z_s", 31 - int(p * 5), 28 - int(p * 12))
            anchor = (31, 27)

        elif m == "closet":
            origin, using = self.closet_origin, "closet"
            cx0, cy0 = CLOSET_AT
            if C_IN <= t < C_SWAP:   # doors shut, rummaging inside
                j = (-1, 1)[int(c * 10) % 2]
                layers.append((("closet", 0), cx0 + j, cy0))
                self.rect = (cx0, cy0, CLOSET_W, CLOSET_H)
                r = "rustle1" if int(c * 10) % 2 else "rustle2"
                fx(r, cx0 - 5, cy0 + 10)
                fx(r, cx0 + CLOSET_W + 1, cy0 + 16)
                fx(r, cx0 + 9, cy0 - 3)
            else:
                layers.append((("closet", 1), cx0 - 4, cy0))
                if t < C_IN:
                    char(eyes="happy", mouth="smile", arms="wave1" if int(t * 6) % 2 else "wave2")
                else:
                    char(eyes="happy", mouth="big", arms="hips")
                    for i, (sx, sy) in enumerate(((x - 3, y + 2), (x + 14, y + 6), (x + 6, y - 4))):
                        if (int(c * 6) + i) % 3:
                            fx("star_s", sx, sy)
            anchor = (24, cy0 - 1)

        elif m == "wake":
            if t < 0.5:
                char(eyes="closed", mouth="open", arms="flail", legs="sit", at=SIT)
            else:
                char(eyes="closed" if t < 0.7 else "open", mouth="smile")

        elif m == "held":
            sway = (-1, 0, 1, 0)[int(t * 4) % 4]
            char(eyes="hurt" if t < 0.3 else "open", mouth="open", arms="flail",
                 legs="walk1" if int(t * 7) % 2 else "walk2", at=(x + sway, y))

        elif m == "land":
            if t < 0.25:
                char(eyes="closed", mouth="flat", legs="sit", at=SIT)
            else:
                char(eyes="open", mouth="smile")

        elif m == "punch":
            if t < P_FLASH:
                char(eyes="hurt", mouth="grit", arms="flail", flash=True)
                burst()
            elif t < P_KNOCK:
                char(eyes="hurt", mouth="grit", arms="flail")
                burst()
            elif self.punch_revenge:     # about to snap
                char(eyes="angry", mouth="grit", arms="hips")
                fx("anger" if int(t * 6) % 2 else "anger_s", x + 11, y - 2)
            elif t < P_DIZZY_END:
                char(eyes="swirl1" if int(t * 5) % 2 else "swirl2", mouth="wavy",
                     legs="sit", at=SIT)
                stars(x + 7, y)
            else:
                eyes = "hurt" if t < P_DIZZY_END + 0.4 else ("closed" if blink else "open")
                char(eyes=eyes, mouth="frown", arms="rub1" if int(t * 5) % 2 else "rub2")
                fx("lump", x + 6, y - 1)

        elif m == "ko":
            if t < K_FLASH:
                char(eyes="hurt", mouth="grit", arms="flail", flash=True)
                burst()
            elif t < K_FALL:
                char(eyes="hurt", mouth="open", arms="flail")
                burst()
            elif t < K_DOWN_END:
                rot = 1 if self.hit_dir > 0 else -1
                char(eyes="x", mouth="open", rot=rot, at=LIE)
                stars(LIE[0] + (12 if rot == 1 else 5), LIE[1] - 1)
            elif t < K_SIT_END:
                char(eyes="closed", mouth="flat", legs="sit", at=SIT)
            else:
                char(eyes="angry", mouth="frown", arms="hips")
                fx("anger" if int(t * 3) % 2 else "anger_s", x + 11, y - 2)

        elif m == "revenge":
            if t < self.fire_end:
                side, bucket, (hx, hy), (mx, my), (ddx, ddy) = self._aim()
                firing = t >= R_DRAW
                shot = firing and c - self.last_shot < 0.09
                char(eyes="angry", mouth="grit" if firing and int(c * 10) % 2 else "frown",
                     arms="aim_r" if side > 0 else "aim_l", flash=c < self.flash_until)
                rx, ry = (-round(ddx), -round(ddy)) if shot else (0, 0)
                front.append((("gun", bucket, side), hx + rx, hy + ry))
                if shot:
                    fx("flash1" if int(c * 10) % 2 else "flash2", round(mx) - 3, round(my) - 3)
                if t < 1.2:
                    fx("anger" if int(t * 6) % 2 else "anger_s",
                       x + (11 if side < 0 else -2), y - 2)
            else:
                char(eyes="angry" if t < self.fire_end + 0.25 else "open", mouth="smile", arms="hips")

        for cs in self.casings:
            fx("casing_v" if int((c - cs[4]) * 12) % 2 else "casing", int(cs[0]), int(cs[1]))

        ox, oy = origin
        bubble = None
        if self.bubble:
            bubble = (self.bubble[0], int(ox + anchor[0] * S), int(oy + anchor[1] * S))
        st = c - self.shake_t0
        if st < self.shake_len:
            amp = max(1, round(self.shake_amp * (1.0 - st / self.shake_len)))
            sdx, sdy = SHAKE[int(st * 10) % len(SHAKE)]
            ox, oy = ox + sdx * amp, oy + sdy * amp
        return {
            "origin": (int(round(ox)), int(round(oy))),
            "content": (tuple(layers + front), tuple(beams), alpha),
            "bubble": bubble,
            "using": using,
            "shots": self._shots_frame(),
            "partner": self._partner_frame(),
        }
