"""Air Strings - a musical instrument made of air (desktop version).

Run:       python air_strings.py
Requires:  pip install pygame numpy
Camera:    pip install opencv-python mediapipe   (optional)
"""
import math, os, threading, time, urllib.request
import numpy as np
import pygame
from pygame import Vector2 as V
try:
    import cv2, mediapipe as mp
except ImportError:
    cv2 = mp = None

# ---------- Settings (distances are fractions of the window width) ----------
TONE = 88              # frequency in Hz of a string as long as the window is wide
MIN_LENGTH = 0.055     # shorter strings are removed
MAX_STRINGS = 24
PINCH_CLOSE, PINCH_OPEN = 0.30, 0.48   # thumb-index distance relative to hand size
GRAB_END, GRAB_BODY = 0.035, 0.022     # how close a pinch must be to grab a string
REARM = 0.012          # a finger must move this far away before it plays a string again
MIN_SPEED, MAX_SPEED = 0.12, 3.2       # window widths per second
HAND_LOST = 0.25       # seconds

BG, PANEL, LINE = (20, 17, 15), (38, 33, 29), (84, 74, 64)
FG, MUTED, BRASS, RED = (243, 235, 224), (184, 170, 154), (230, 184, 115), (226, 96, 80)
METALS = [(206, 112, 64), (230, 184, 115), (222, 232, 238)]
NOTES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B']
SCALES = {'Pentatonic': [0, 2, 4, 7, 9], 'C major': [0, 2, 4, 5, 7, 9, 11],
          'A minor': [0, 2, 4, 5, 8, 9, 11], 'Chromatic': list(range(12)), 'Free': None}
TIMBRES = {'Nylon': (0.42, 3.4), 'Steel': (0.12, 5.0), 'Muted': (0.48, 0.55)}   # damping, decay time
HARP = [57, 60, 62, 64, 67, 69, 72, 74]
MODEL_URL = ('https://storage.googleapis.com/mediapipe-models/hand_landmarker/'
             'hand_landmarker/float16/1/hand_landmarker.task')
MODEL = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'hand_landmarker.task')


def clamp(v, lo, hi): return max(lo, min(hi, v))


def pitch_for(length, scale):
    """Frequency and note name for a string length given as a fraction of the window width."""
    raw = clamp(TONE / max(length, .02), 60, 2000)
    midi = 69 + 12 * math.log2(raw / 440)
    n, allowed = round(midi), SCALES[scale]
    if allowed:
        near = range(math.floor(midi) - 4, math.floor(midi) + 6)
        n = min((x for x in near if x % 12 in allowed), key=lambda x: abs(x - midi))
        raw = 440 * 2 ** ((n - 69) / 12)
    return raw, NOTES[n % 12] + str(n // 12 - 1)


def color_for(freq):
    t = clamp(math.log2(freq / 90) / 3.4, 0, 1) * 2
    i = min(1, int(t))
    return tuple(round(a + (b - a) * (t - i)) for a, b in zip(METALS[i], METALS[i + 1]))


def seg_dist(q, a, b):
    d = b - a
    u = clamp((q - a).dot(d) / (d.length_squared() or 1), 0, 1)
    return q.distance_to(a + d * u)


def crossing(p, q, a, b):
    """Where the movement p->q crosses string a-b (0..1 along the string), or None."""
    r, s, w = q - p, b - a, a - p
    den = r.cross(s)
    if abs(den) < 1e-9: return None
    t, u = w.cross(s) / den, w.cross(r) / den
    return u if 0 <= t <= 1 and 0 <= u <= 1 else None


# ---------- Sound: Karplus-Strong plucked string ----------
class Synth:
    def __init__(self):
        self.cache = {}

    @staticmethod
    def render(freq, timbre):
        sr = 44100
        damp, t60 = TIMBRES[timbre]
        size = max(2, int(sr / freq))
        line = np.random.uniform(-1, 1, size)
        line -= line.mean()
        gain, prev, out = 10 ** (-3 / (freq * t60)), 0, []
        for _ in range(math.ceil(min(t60 * 1.1, 5) * sr / size)):
            out.append(line)
            shifted = np.concatenate(([prev], line[:-1]))
            prev = line[-1]
            line = gain * ((1 - damp) * line + damp * shifted)
        wave = np.concatenate(out)
        # the loop is a whole number of samples long, so resample to the exact pitch
        step = (size + damp) * freq / sr
        wave = np.interp(np.arange(0, len(wave) - 1, step), np.arange(len(wave)), wave)
        wave[-2000:] *= np.linspace(1, 0, 2000)
        mono = (wave / np.abs(wave).max() * 15000).astype(np.int16)
        return pygame.mixer.Sound(buffer=np.repeat(mono, 2).tobytes())

    def play(self, freq, timbre, velocity, pan):
        if not pygame.mixer.get_init(): return
        key = timbre, round(freq, 1)
        if key not in self.cache:
            if len(self.cache) >= 80: self.cache.pop(next(iter(self.cache)))
            self.cache[key] = self.render(freq, timbre)
        channel = self.cache[key].play()
        if channel:
            pan = clamp(pan, 0.15, 0.85)
            channel.set_volume(velocity * min(1, 2 * (1 - pan)), velocity * min(1, 2 * pan))


# ---------- Strings and hands ----------
class String:
    def __init__(self, a, b):
        self.a, self.b = V(a), V(b)
        self.freq, self.name = 220, ''
        self.vib = None          # (start time, mode amplitudes, height)
        self.disarmed = set()    # pointers that must move away before playing it again

    @property
    def length(self): return self.a.distance_to(self.b)


class Smooth:
    """One Euro filter: steady when the hand is still, quick when it moves."""
    def __init__(self, cutoff, beta):
        self.cutoff, self.beta, self.v, self.d = cutoff, beta, None, V()

    def next(self, x, dt):
        def k(fc):
            r = 2 * math.pi * fc * dt
            return r / (r + 1)
        if self.v is None:
            self.v = V(x)
        else:
            self.d += k(1.5) * ((x - self.v) / dt - self.d)
            self.v += k(self.cutoff + self.beta * self.d.length()) * (x - self.v)
        return V(self.v)


class Pointer:
    """The mouse or one hand."""
    def __init__(self, wrist=None, now=0):
        self.wrist, self.seen, self.quiet_until = wrist, now, now + .15
        self.tip = self.thumb = self.pinch = self.grab = None
        self.pinching = self.used = False
        self.open_since = 0
        self.tip_filter, self.pinch_filter = Smooth(4, 40), Smooth(1.6, 22)


# ---------- Camera: capture and hand tracking in the background ----------
class Camera(threading.Thread):
    def __init__(self, size, previous=None):
        super().__init__(daemon=True)
        self.size, self.previous = size, previous
        self.state, self.message = 'starting', 'Starting camera...'
        self.latest = None       # (size, RGB bytes, hands in window pixels)
        self.stopping = threading.Event()

    def stop(self): self.stopping.set()

    def fail(self, message): self.state, self.message = 'error', message

    def load_model(self):
        if not os.path.exists(MODEL):
            self.message = 'Downloading hand tracking (8 MB, only once)...'
            with urllib.request.urlopen(MODEL_URL, timeout=30) as response: data = response.read()
            with open(MODEL + '.part', 'wb') as f: f.write(data)
            os.replace(MODEL + '.part', MODEL)
        with open(MODEL, 'rb') as f: data = f.read()
        vision = mp.tasks.vision
        return vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_buffer=data),
            running_mode=vision.RunningMode.VIDEO, num_hands=2))

    def run(self):
        if self.previous: self.previous.join()     # wait until the camera is free again
        self.previous = None
        cap = tracker = None
        try:
            try:
                tracker = self.load_model()
            except Exception as error:
                print(error)
                return self.fail('Could not load hand tracking. Check your internet connection.')
            if self.stopping.is_set(): return
            self.message = 'Starting camera...'
            cap = cv2.VideoCapture(0)
            if not cap.isOpened():
                return self.fail('Could not open the camera. Is another app using it?')
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
            self.capture(cap, tracker)
        except Exception as error:
            print(error)
            self.fail('The camera stopped working. Try turning it on again.')
        finally:
            if cap: cap.release()
            if tracker: tracker.close()

    def capture(self, cap, tracker):
        stamp = misses = 0
        while not self.stopping.is_set():
            ok, frame = cap.read()
            if not ok:
                misses += 1
                if misses > 30: return self.fail('The camera was disconnected.')
                time.sleep(.03)
                continue
            misses = 0
            frame = cv2.cvtColor(cv2.flip(frame, 1), cv2.COLOR_BGR2RGB)
            stamp = max(stamp + 1, int(time.monotonic() * 1000))
            result = tracker.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=frame), stamp)
            # fill the whole window, cropping what does not fit
            (w, h), (fh, fw) = self.size, frame.shape[:2]
            scale = max(w / fw, h / fh)
            nw, nh = max(w, round(fw * scale)), max(h, round(fh * scale))
            ox, oy = (nw - w) // 2, (nh - h) // 2
            image = cv2.resize(frame, (nw, nh))[oy:oy + h, ox:ox + w]
            image = cv2.convertScaleAbs(image, alpha=.62)      # darker, so strings stand out
            hands = [[V(p.x * nw - ox, p.y * nh - oy) for p in lm] for lm in result.hand_landmarks]
            self.latest = (w, h), image.tobytes(), hands
            self.state = 'on'


# ---------- Application ----------
class App:
    def __init__(self):
        pygame.mixer.pre_init(44100, -16, 2, 512)
        pygame.init()
        if pygame.mixer.get_init(): pygame.mixer.set_num_channels(32)
        pygame.display.set_caption('Air Strings')
        self.size = 1200, 750
        self.screen = pygame.display.set_mode(self.size, pygame.RESIZABLE)
        self.font = pygame.font.SysFont('segoeui', 17)
        self.bold = pygame.font.SysFont('segoeuisemibold,segoeui', 19)
        self.big = pygame.font.SysFont('segoeuisemibold,segoeui', 78)
        self.synth = Synth()
        self.strings, self.history = [], []
        self.scale, self.timbre = 'Pentatonic', 'Nylon'
        self.mouse, self.hands, self.draft = Pointer(), [], None
        self.mouse_draft = None
        self.camera = self.seen_frame = self.backdrop = None
        self.error, self.intro, self.running = '', True, True
        self.plucks = 0
        self.lay_harp(.56, .93)

    @property
    def w(self): return self.size[0]

    @property
    def camera_on(self): return bool(self.camera and self.camera.state == 'on')

    def pointers(self): return [self.mouse, *self.hands]

    # ----- editing strings -----
    def retune(self, s): s.freq, s.name = pitch_for(s.length / self.w, self.scale)

    def remember(self):
        self.history.append([(V(s.a), V(s.b)) for s in self.strings])
        del self.history[:-50]

    def release_all(self):
        for p in self.pointers():
            p.grab = None
            p.used = p.pinching
        self.draft = self.mouse_draft = None

    def set_strings(self, ends):
        self.release_all()
        self.strings = [String(a, b) for a, b in ends]
        for s in self.strings: self.retune(s)

    def lay_harp(self, x0, x1):
        w, h = self.size
        lengths = [TONE / (440 * 2 ** ((m - 69) / 12)) * w for m in HARP]
        fit = min(1, h * .72 / lengths[0])      # on a wide, low window the longest strings are shortened
        ends = []
        for i, length in enumerate(lengths):
            x = w * (x0 + (x1 - x0) * i / 7)
            ends.append((V(x, h * .12 + i * 5), V(x, h * .12 + i * 5 + length * fit)))
        self.set_strings(ends)

    def add_string(self, a, b, now):
        if a.distance_to(b) < MIN_LENGTH * self.w: return
        self.remember()
        if len(self.strings) >= MAX_STRINGS:
            oldest = self.strings.pop(0)
            for p in self.pointers():
                if p.grab and p.grab[0] is oldest: p.grab = None
        s = String(a, b)
        self.retune(s)
        s.disarmed.update(self.pointers())
        self.strings.append(s)
        self.excite(s, .5, .3, now)

    def remove(self, s):
        self.strings = [x for x in self.strings if x is not s]
        for p in self.pointers():
            if p.grab and p.grab[0] is s: p.grab = None

    def undo(self):
        if self.history: self.set_strings(self.history.pop())

    def find(self, pos, end_radius, body_radius):
        """The string part under pos: (string, 'a' / 'b' / 'body') or None."""
        held = [p.grab[:2] for p in self.pointers() if p.grab]
        best, distance = None, end_radius
        for s in self.strings:
            for end in 'ab':
                d = pos.distance_to(getattr(s, end))
                if d < distance and (s, end) not in held and (s, 'body') not in held:
                    best, distance = (s, end), d
        if best: return best
        distance = body_radius
        for s in self.strings:
            d = seg_dist(pos, s.a, s.b)
            if d < distance and not any(s is x for x, _ in held): best, distance = (s, 'body'), d
        return best

    def start_grab(self, p, pos, end_radius, body_radius):
        hit = self.find(pos, end_radius, body_radius)
        if hit:
            self.remember()
            p.grab = (*hit, V(pos))
        return hit

    def move_grab(self, p, pos):
        s, part, last = p.grab
        if part == 'body':
            s.a += pos - last
            s.b += pos - last
        else:
            setattr(s, part, V(pos))
            self.retune(s)
        p.grab = s, part, V(pos)

    def end_grab(self, p):
        if not p.grab: return
        s, part, pos = p.grab
        p.grab = None
        s.disarmed.add(p)
        if s.length < MIN_LENGTH * self.w or part == 'body' and self.trash_rect().collidepoint(pos):
            self.remove(s)

    def trash_rect(self):
        return pygame.Rect(self.w // 2 - 170, 14, 340, 84)

    # ----- playing -----
    def excite(self, s, pos, velocity, now):
        p = clamp(pos, .08, .92)
        amps = [2 * math.sin(n * math.pi * p) / (n * n * math.pi ** 2 * p * (1 - p)) for n in range(1, 7)]
        s.vib = now, amps, min((.006 + .026 * velocity) * self.w, s.length * .12)
        self.synth.play(s.freq, self.timbre, velocity ** 1.5, (s.a.x + s.b.x) / 2 / self.w)

    def sweep(self, pointer, p, q, dt, now):
        speed = p.distance_to(q) / self.w / dt
        for s in self.strings:
            if pointer in s.disarmed:
                if seg_dist(p, s.a, s.b) <= REARM * self.w: continue
                s.disarmed.discard(pointer)
            u = crossing(p, q, s.a, s.b)
            if u is None or speed < MIN_SPEED: continue
            v = clamp((speed - MIN_SPEED) / (MAX_SPEED - MIN_SPEED), 0, 1)
            self.excite(s, u, .26 + .74 * v ** .7, now)
            s.disarmed.add(pointer)
            self.plucks += 1

    # ----- hands -----
    def finish_draft(self, hand, now):
        if self.draft and hand in self.draft:
            one, two = self.draft
            self.draft = None
            one.used = two.used = True      # both hands must open before the next string
            self.add_string(one.pinch, two.pinch, now)

    def release_hand(self, hand, now):
        self.finish_draft(hand, now)
        self.end_grab(hand)
        hand.pinching = hand.used = False
        hand.quiet_until = now + .3

    def process_hands(self, seen, now):
        """seen: list of hands, each 21 MediaPipe points in window pixels."""
        w = self.w
        pairs = sorted(((pts[0].distance_to(h.wrist), i, j) for i, pts in enumerate(seen)
                        for j, h in enumerate(self.hands)))
        match, taken = {}, set()
        for d, i, j in pairs:
            if i not in match and j not in taken and d < .4 * w:
                match[i] = self.hands[j]
                taken.add(j)
        for i, pts in enumerate(seen):
            hand = match.get(i)
            if not hand:
                hand = Pointer(pts[0], now)
                self.hands.append(hand)
            self.update_hand(hand, pts, now)
        for hand in self.hands:
            if now - hand.seen > HAND_LOST: self.release_hand(hand, now)
        self.hands = [h for h in self.hands if now - h.seen <= HAND_LOST]
        if not self.draft:
            free = [h for h in self.hands if h.pinching and not h.grab and not h.used]
            if len(free) == 2: self.draft = tuple(free)

    def update_hand(self, hand, pts, now):
        w = self.w
        elapsed = now - hand.seen
        dt, gap = max(elapsed, .004), elapsed > .16
        hand.wrist, hand.seen, hand.thumb = pts[0], now, pts[4]
        size = max(pts[0].distance_to(pts[9]), pts[5].distance_to(pts[17]) * 1.4, 1)
        ratio = pts[4].distance_to(pts[8]) / size
        started = not hand.pinching and ratio < PINCH_CLOSE
        if started:
            hand.pinching, hand.open_since, hand.pinch_filter = True, 0, Smooth(1.6, 22)
        elif hand.pinching and ratio > PINCH_OPEN:
            if not hand.open_since: hand.open_since = now
            elif now - hand.open_since >= .045: self.release_hand(hand, now)
        else:
            hand.open_since = 0
        # the pinch point freezes while fingers open, so letting go does not tug the string
        if hand.pinching and ratio < (PINCH_CLOSE + PINCH_OPEN) / 2:
            hand.pinch = hand.pinch_filter.next((pts[4] + pts[8]) / 2 / w, dt) * w
            if started: self.start_grab(hand, hand.pinch, GRAB_END * w, GRAB_BODY * w)
            elif hand.grab: self.move_grab(hand, hand.pinch)
        if gap: hand.tip_filter = Smooth(4, 40)
        old, hand.tip = hand.tip, hand.tip_filter.next(pts[8] / w, dt) * w
        if old and not gap and not hand.pinching and now > hand.quiet_until:
            self.sweep(hand, old, hand.tip, dt, now)

    # ----- camera -----
    def toggle_camera(self):
        self.error = ''
        if self.camera and self.camera.state != 'error':
            self.camera.stop()
            self.release_all()
            self.hands, self.backdrop = [], None
            self.stopped, self.camera = self.camera, None
        elif not (cv2 and mp):
            self.error = 'The camera needs: pip install opencv-python mediapipe'
        else:
            self.camera = Camera(self.size, self.camera or getattr(self, 'stopped', None))
            self.camera.start()

    def update_camera(self, now):
        if not self.camera: return
        if self.camera.state == 'error':
            self.error, self.stopped, self.camera = self.camera.message, self.camera, None
            self.release_all()
            self.hands, self.backdrop = [], None
            return
        self.camera.size = self.size
        latest = self.camera.latest
        if latest and latest is not self.seen_frame:
            self.seen_frame = latest
            size, data, hands = latest
            if size == self.size:
                self.backdrop = pygame.image.frombuffer(data, size, 'RGB').convert()
                self.process_hands(hands, now)

    # ----- buttons -----
    def buttons(self):
        """Visible buttons: (action, label, rectangle, highlighted)."""
        w, h = self.size
        if self.intro:
            x, y = max(30, w * .06), h * .56
            return [('start_camera', 'Play with camera', pygame.Rect(x, y, 190, 50), True),
                    ('start_mouse', 'Play with mouse', pygame.Rect(x + 204, y, 180, 50), False)]
        items = [('harp', 'Harp', 78), ('undo', 'Undo', 78), ('clear', 'Clear', 78),
                 ('scale', 'Scale: ' + self.scale, 172), ('timbre', 'Sound: ' + self.timbre, 140),
                 ('camera', 'Turn camera off' if self.camera else 'Turn camera on', 150)]
        rows = [[]]
        for item in items:
            if rows[-1] and sum(i[2] + 8 for i in rows[-1]) + item[2] > w - 40: rows.append([])
            rows[-1].append(item)
        out = []
        for r, row in enumerate(rows):
            x = (w - sum(i[2] + 8 for i in row) + 8) / 2
            for action, label, width in row:
                rect = pygame.Rect(x, h - 62 - 50 * (len(rows) - 1 - r), width, 42)
                out.append((action, label, rect, action == 'camera' and bool(self.camera)))
                x += width + 8
        return out

    def press(self, action):
        def following(options, current):
            names = list(options)
            return names[(names.index(current) + 1) % len(names)]
        if action in ('start_camera', 'start_mouse'):
            self.intro = False
            self.lay_harp(.3, .7)
            if action == 'start_camera': self.toggle_camera()
        elif action == 'harp':
            self.remember()
            self.lay_harp(.3, .7)
        elif action == 'undo': self.undo()
        elif action == 'clear':
            if self.strings: self.remember()
            self.set_strings([])
        elif action == 'scale':
            self.scale = following(SCALES, self.scale)
            for s in self.strings: self.retune(s)
        elif action == 'timbre': self.timbre = following(TIMBRES, self.timbre)
        elif action == 'camera': self.toggle_camera()

    # ----- events -----
    def resize(self, size):
        old, self.size = self.size, (max(1, size[0]), max(1, size[1]))
        self.screen = pygame.display.get_surface()
        if self.intro: return self.lay_harp(.56, .93)
        # keep the strings centred and in tune
        k = self.size[0] / old[0]
        def move(p): return (p - V(old) / 2) * k + V(self.size) / 2
        self.release_all()
        for s in self.strings: s.a, s.b = move(s.a), move(s.b)
        self.history = [[(move(a), move(b)) for a, b in state] for state in self.history]
        self.mouse.tip = None

    def handle(self, e, now):
        mouse = self.mouse
        if e.type == pygame.QUIT: self.running = False
        elif e.type == pygame.VIDEORESIZE: self.resize(e.size)
        elif e.type == pygame.KEYDOWN and not self.intro:
            if e.key == pygame.K_z and e.mod & pygame.KMOD_CTRL: self.undo()
            elif e.key == pygame.K_c: self.toggle_camera()
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            pos = V(e.pos)
            action = next((b[0] for b in self.buttons() if b[2].collidepoint(e.pos)), None)
            if action: self.press(action)
            elif not self.intro and not self.start_grab(mouse, pos, 18, 10): self.mouse_draft = pos, pos
        elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 3 and not self.intro:
            hit = self.find(V(e.pos), 18, 12)
            if hit:
                self.remember()
                self.remove(hit[0])
        elif e.type == pygame.MOUSEMOTION:
            pos = V(e.pos)
            if mouse.grab: self.move_grab(mouse, pos)
            elif self.mouse_draft: self.mouse_draft = self.mouse_draft[0], pos
        elif e.type == pygame.MOUSEBUTTONUP and e.button == 1:
            self.end_grab(mouse)
            if self.mouse_draft:
                a = self.mouse_draft[0]
                self.mouse_draft = None
                self.add_string(a, V(e.pos), now)

    def update_mouse(self, dt, now):
        pos, old = V(pygame.mouse.get_pos()), self.mouse.tip
        if old and pos != old and not self.intro and not self.mouse.grab and not self.mouse_draft:
            self.sweep(self.mouse, old, pos, dt, now)
        self.mouse.tip = pos

    # ----- drawing -----
    def text(self, font, text, color, **where):
        image = font.render(text, True, color)
        self.screen.blit(image, image.get_rect(**where))

    def panel(self, rect, fill, border, alpha=225, radius=12):
        layer = pygame.Surface(rect.size, pygame.SRCALPHA)
        pygame.draw.rect(layer, (*fill, alpha), layer.get_rect(), border_radius=radius)
        pygame.draw.rect(layer, border, layer.get_rect(), 1, border_radius=radius)
        self.screen.blit(layer, rect)

    def draw_string(self, glow, s, now, held=False, doomed=False):
        color = RED if doomed else color_for(s.freq)
        width = round(clamp(5.2 - math.log2(s.freq / 80) * 1.05, 2, 5))
        points, energy = [s.a, s.b], 0
        if s.vib:
            t0, amps, height = s.vib
            t = now - t0
            if t > 4: s.vib = None
            else:
                energy = math.exp(-1.5 * t)
                side = (s.b - s.a).normalize().rotate(90) if s.length else V()
                omega = 2 * math.pi * clamp(4 + s.freq / 55, 5, 13)      # slowed down so the eye can see it
                u = np.linspace(0, 1, 41)
                y = sum(a * math.cos(n * omega * t) * math.exp(-t * (1.5 + (n - 1) * 1.6)) * np.sin(n * math.pi * u)
                        for n, a in enumerate(amps, 1)) * height
                points = [s.a.lerp(s.b, float(k)) + side * float(d) for k, d in zip(u, y)]
        strength = 70 if held or doomed else 24 + 70 * energy
        pygame.draw.lines(glow, (*color, int(strength)), False, points, width + 10)
        self.solid.append((color, points, width, s, held or energy > .1))

    def draw_solid(self, color, points, width, s, show_name):
        side = (s.b - s.a).normalize().rotate(90) * (width / 2) if s.length else V()
        pygame.draw.lines(self.screen, color, False, points, width)
        for edge in (side, -side): pygame.draw.aalines(self.screen, color, False, [p + edge for p in points])
        for end in (s.a, s.b):
            pygame.draw.circle(self.screen, BG, end, 7)
            pygame.draw.circle(self.screen, color, end, 7, 2)
        if self.intro: return
        middle = (s.a + s.b) / 2
        side = (s.b - s.a).normalize().rotate(90) if s.length else V(0, -1)
        if side.y > .01 or abs(side.y) <= .01 and side.x < 0: side = -side
        spot = middle + side * 24
        self.text(self.bold, s.name, BG, center=spot + V(1, 1))
        self.text(self.bold, s.name, FG if show_name else MUTED, center=spot)

    def hint(self):
        if self.error: return self.error
        if self.camera and not self.camera_on: return self.camera.message
        if self.draft or self.mouse_draft: return 'Stretch the string, then let go'
        if self.camera_on:
            if not self.hands: return 'Show your hands to the camera'
            if self.plucks < 4 and self.strings: return 'Cross a string with your index finger to play it'
            return 'Pinch with both hands: new string  |  Pinch an end: tune  |  Pinch the middle: move or delete'
        if self.plucks < 4 and self.strings: return 'Move the cursor across the strings to play'
        return 'Drag: new string  |  Drag an end: tune  |  Drag the middle: move  |  Right-click: delete'

    def draw(self, now):
        screen, (w, h) = self.screen, self.size
        screen.fill(BG)
        if self.backdrop:
            screen.blit(self.backdrop if self.backdrop.get_size() == self.size
                        else pygame.transform.scale(self.backdrop, self.size), (0, 0))
        glow = pygame.Surface(self.size, pygame.SRCALPHA)
        self.solid = []
        grabs = [p.grab for p in self.pointers() if p.grab]
        carried = [g for g in grabs if g[1] == 'body']
        trash = self.trash_rect()
        doomed = [s for s, _, pos in carried if trash.collidepoint(pos)]
        for s in self.strings:
            self.draw_string(glow, s, now, any(s is g[0] for g in grabs), s in doomed)
        ends = self.mouse_draft or self.draft and (self.draft[0].pinch, self.draft[1].pinch)
        if ends and ends[0].distance_to(ends[1]) >= MIN_LENGTH * w:
            new = String(*ends)
            self.retune(new)
            self.draw_string(glow, new, now, True)
        screen.blit(glow, (0, 0))
        for item in self.solid: self.draw_solid(*item)
        for hand in self.hands: self.draw_hand(hand)

        if self.intro:
            x = max(30, w * .06)
            self.text(self.big, 'Air Strings', FG, topleft=(x - 4, h * .24))
            for i, line in enumerate(('A musical instrument made of air.',
                                      'Stretch strings between your hands and pluck them with a finger.')):
                self.text(self.font, line, MUTED, topleft=(x, h * .24 + 118 + i * 26))
            self.text(self.font, 'The camera image never leaves your computer.', MUTED, topleft=(x, h * .56 + 66))
        elif carried:
            color = RED if doomed else MUTED
            self.panel(trash, (70, 28, 24) if doomed else PANEL, color)
            self.text(self.bold, 'Let go to delete' if doomed else 'Drop here to delete', color, center=trash.center)
        else:
            text = self.hint()
            rect = pygame.Rect(0, 0, self.font.size(text)[0] + 36, 38)
            rect.midtop = w // 2, 16
            self.panel(rect, PANEL, RED if self.error else LINE, 205, 19)
            self.text(self.font, text, FG, center=rect.center)
        cursor = pygame.mouse.get_pos()
        for action, label, rect, active in self.buttons():
            hover = rect.collidepoint(cursor)
            disabled = action == 'undo' and not self.history or action == 'clear' and not self.strings
            fill = BRASS if active else (58, 50, 43) if hover and not disabled else PANEL
            self.panel(rect, fill, BRASS if active or hover and not disabled else LINE)
            self.text(self.font, label, (29, 21, 11) if active else LINE if disabled else FG, center=rect.center)

    def draw_hand(self, hand):
        if hand.pinching and hand.pinch:
            pygame.draw.circle(self.screen, BRASS, hand.pinch, 15, 3)
            if hand.grab: pygame.draw.circle(self.screen, BRASS, hand.pinch, 6)
        elif hand.tip:
            pygame.draw.aaline(self.screen, MUTED, hand.tip, hand.thumb)
            pygame.draw.circle(self.screen, MUTED, hand.thumb, 5)
            pygame.draw.circle(self.screen, BG, hand.tip, 11)
            pygame.draw.circle(self.screen, FG, hand.tip, 9)

    def run(self):
        clock, last = pygame.time.Clock(), time.perf_counter()
        while self.running:
            now = time.perf_counter()
            for e in pygame.event.get(): self.handle(e, now)
            self.update_camera(now)
            self.update_mouse(max(now - last, .004), now)
            self.draw(now)
            pygame.display.flip()
            last = now
            clock.tick(60)
        if self.camera:
            self.camera.stop()
            self.camera.join(3)
        pygame.quit()


if __name__ == '__main__':
    App().run()
