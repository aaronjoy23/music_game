"""
Melody Maker - an interactive music game.

An original ~3 minute song ("Morning Lanterns", C major, 96 BPM, 72 bars) is
synthesized on the fly with numpy and played through pygame. Sheet music for
the melody scrolls along with the playback.

Controls
  Play / Pause / Stop buttons (or P = play/pause, S = stop)
  Bass slider        - drag to change the bass strength live
  Instrument buttons - switch the melody between Piano, Flute and Synth (or 1/2/3)
  SPACE              - tap along with each melody note to score points!

Requires:  pip install pygame numpy
"""
import sys
import numpy as np
import pygame

SR = 44100
BPM = 96
BEAT = 60.0 / BPM          # seconds per beat
BAR_BEATS = 4

# ---------------------------------------------------------------- the song
NOTE_INDEX = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
LETTERS = "CDEFGAB"


def midi(name):
    return 12 * (int(name[1]) + 1) + NOTE_INDEX[name[0]]


def freq(m):
    return 440.0 * 2 ** ((m - 69) / 12)


# Each bar is a list of (note, beats). Durations: 4 whole, 2 half, 3 dotted
# half, 1 quarter, 1.5 dotted quarter, 0.5 eighth.
VERSE = [
    [("E4", 1), ("G4", 1), ("C5", 2)],
    [("A4", 1), ("C5", 1), ("E5", 1), ("C5", 1)],
    [("A4", 2), ("F4", 1), ("A4", 1)],
    [("G4", 1.5), ("F4", .5), ("E4", 1), ("D4", 1)],
    [("E4", 1), ("G4", 1), ("C5", 1), ("E5", 1)],
    [("D5", 1), ("C5", 1), ("A4", 2)],
    [("F4", 1), ("A4", 1), ("C5", 1), ("A4", 1)],
    [("G4", 4)],
]
VERSE_CHORDS = ["C", "Am", "F", "G", "C", "Am", "F", "G"]

VERSE2 = VERSE[:7] + [[("G4", 1), ("B4", 1), ("D5", 1), ("G4", 1)]]

CHORUS = [
    [("C5", 1), ("A4", .5), ("C5", .5), ("F5", 2)],
    [("D5", 1), ("B4", .5), ("D5", .5), ("G5", 2)],
    [("E5", 1), ("D5", 1), ("B4", 1), ("G4", 1)],
    [("A4", 1.5), ("B4", .5), ("C5", 2)],
    [("F5", 1), ("E5", 1), ("D5", 1), ("C5", 1)],
    [("B4", 1), ("D5", 1), ("G5", 2)],
    [("E5", 1), ("D5", 1), ("C5", 1), ("G4", 1)],
    [("C5", 4)],
]
CHORUS_CHORDS = ["F", "G", "Em", "Am", "F", "G", "C", "C"]

CHORUS2 = CHORUS[:7] + [[("C5", 1), ("E5", 1), ("G5", 2)]]

BRIDGE = [
    [("A4", .5), ("C5", .5), ("E5", .5), ("A5", .5), ("G5", 2)],
    [("F5", 1), ("C5", 1), ("A4", 2)],
    [("G4", .5), ("C5", .5), ("E5", .5), ("G5", .5), ("E5", 2)],
    [("D5", 1.5), ("B4", .5), ("G4", 2)],
    [("F4", 1), ("A4", 1), ("D5", 2)],
    [("E5", 1), ("G5", 1), ("B4", 2)],
    [("A4", 1), ("C5", 1), ("F5", 1), ("E5", 1)],
    [("D5", 3), ("G4", 1)],
]
BRIDGE_CHORDS = ["Am", "F", "C", "G", "Dm", "Em", "F", "G"]

OUTRO = VERSE[:4] + [
    [("E5", 2), ("D5", 2)],
    [("C5", 2), ("G4", 2)],
    [("E4", 2), ("D4", 2)],
    [("C4", 4)],
]
OUTRO_CHORDS = ["C", "Am", "F", "G", "F", "G", "C", "C"]

FORM = [
    ("Verse 1", VERSE, VERSE_CHORDS),
    ("Verse 2", VERSE2, VERSE_CHORDS),
    ("Chorus", CHORUS, CHORUS_CHORDS),
    ("Verse 3", VERSE, VERSE_CHORDS),
    ("Chorus", CHORUS2, CHORUS_CHORDS),
    ("Bridge", BRIDGE, BRIDGE_CHORDS),
    ("Bridge", BRIDGE, BRIDGE_CHORDS),
    ("Chorus", CHORUS, CHORUS_CHORDS),
    ("Outro", OUTRO, OUTRO_CHORDS),
]

CHORD_ROOTS = {"C": "C2", "Am": "A1", "F": "F1", "G": "G1", "Em": "E2", "Dm": "D2"}
CHORD_FIFTHS = {"C": "G2", "Am": "E2", "F": "C2", "G": "D2", "Em": "B2", "Dm": "A2"}


def build_song():
    """Flatten the form into melody notes, bass notes and bar info."""
    melody, bass, bars = [], [], []
    bar_no = 0
    for section, mel_bars, chords in FORM:
        for i, (bar, chord) in enumerate(zip(mel_bars, chords)):
            start = bar_no * BAR_BEATS
            notes, t = [], start
            for name, beats in bar:
                n = {"name": name, "midi": midi(name), "start": t, "beats": beats}
                melody.append(n)
                notes.append(n)
                t += beats
            assert abs(t - start - BAR_BEATS) < 1e-9, f"bar {bar_no + 1} length"
            r, f = midi(CHORD_ROOTS[chord]), midi(CHORD_FIFTHS[chord])
            for k, m in enumerate([r, f, r + 12, f]):
                bass.append({"midi": m, "start": start + k, "beats": 1})
            bars.append({"chord": chord, "notes": notes,
                         "section": section if i == 0 else None})
            bar_no += 1
    return melody, bass, bars


# ---------------------------------------------------------------- synthesis
def envelope(n, attack, decay_rate):
    t = np.arange(n) / SR
    env = np.exp(-t * decay_rate)
    a = max(1, int(attack * SR))
    env[:a] *= np.linspace(0, 1, a)
    r = min(n, int(0.03 * SR))                 # short release to avoid clicks
    env[-r:] *= np.linspace(1, 0, r)
    return env


def tone_piano(f, n):
    t = np.arange(n) / SR
    w = sum(np.sin(2 * np.pi * f * h * t) * a / h
            for h, a in [(1, 1.0), (2, .6), (3, .3), (4, .2), (5, .1)])
    return w * envelope(n, .005, 2.5)


def tone_flute(f, n):
    t = np.arange(n) / SR
    vib = 1 + 0.004 * np.sin(2 * np.pi * 5.5 * t) * np.clip(t * 3, 0, 1)
    ph = 2 * np.pi * f * np.cumsum(vib) / SR
    w = np.sin(ph) + .25 * np.sin(2 * ph) + .08 * np.sin(3 * ph)
    w += np.random.default_rng(0).normal(0, .02, n)      # breath
    return w * envelope(n, .06, .3)


def tone_synth(f, n):
    t = np.arange(n) / SR
    saw = sum(np.sin(2 * np.pi * f * h * t) / h for h in range(1, 12))
    saw2 = sum(np.sin(2 * np.pi * f * 1.006 * h * t) / h for h in range(1, 12))
    return .55 * (saw + saw2) * envelope(n, .01, 1.2)


def tone_bass(f, n):
    t = np.arange(n) / SR
    w = np.sin(2 * np.pi * f * t) + .35 * np.sin(4 * np.pi * f * t)
    return np.tanh(1.5 * w) * envelope(n, .008, 3.0)


def render(notes, tone, total, gain, legato=1.0):
    out = np.zeros(total)
    for nt in notes:
        s = int(nt["start"] * BEAT * SR)
        n = int(nt["beats"] * BEAT * SR * legato)
        seg = tone(freq(nt["midi"]), n)
        out[s:s + n] += seg[:max(0, total - s)]
    return out * gain


def render_drums(total_beats, total):
    out = np.zeros(total)
    rng = np.random.default_rng(1)
    kn, hn = int(.25 * SR), int(.06 * SR)
    t = np.arange(kn) / SR
    kick = np.sin(2 * np.pi * (50 + 90 * np.exp(-t * 30)) * t) * np.exp(-t * 14)
    hat = rng.normal(0, 1, hn) * np.exp(-np.arange(hn) / SR * 70)
    hat = np.diff(hat, prepend=0)                     # brighten
    for b in range(int(total_beats)):
        s = int(b * BEAT * SR)
        if b % 2 == 0:
            out[s:s + kn] += kick[:total - s] * .8
        for half in (0, .5):
            h = int((b + half) * BEAT * SR)
            out[h:h + hn] += hat[:total - h] * (.12 if half else .2)
    return out


def to_sound(x):
    x = np.clip(x, -1, 1)
    pcm = (x * 32000).astype(np.int16)
    return pygame.sndarray.make_sound(np.column_stack([pcm, pcm]).copy())


# ---------------------------------------------------------------- UI pieces
BG = (245, 241, 230)
INK = (35, 35, 45)
ACCENT = (214, 90, 60)
SOFT = (200, 195, 180)
PANEL = (255, 252, 244)


class Button:
    def __init__(self, rect, label):
        self.rect = pygame.Rect(rect)
        self.label = label

    def draw(self, surf, font, active=False):
        hover = self.rect.collidepoint(pygame.mouse.get_pos())
        color = ACCENT if active else ((225, 218, 200) if hover else PANEL)
        pygame.draw.rect(surf, color, self.rect, border_radius=8)
        pygame.draw.rect(surf, INK, self.rect, 2, border_radius=8)
        txt = font.render(self.label, True, (255, 255, 255) if active else INK)
        surf.blit(txt, txt.get_rect(center=self.rect.center))

    def hit(self, pos):
        return self.rect.collidepoint(pos)


class Slider:
    def __init__(self, rect, value):
        self.rect = pygame.Rect(rect)
        self.value = value
        self.dragging = False

    def handle(self, ev):
        if ev.type == pygame.MOUSEBUTTONDOWN and self.rect.inflate(0, 20).collidepoint(ev.pos):
            self.dragging = True
        elif ev.type == pygame.MOUSEBUTTONUP:
            self.dragging = False
        if self.dragging and ev.type in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEMOTION):
            self.value = min(1, max(0, (ev.pos[0] - self.rect.x) / self.rect.w))

    def draw(self, surf):
        r = self.rect
        pygame.draw.rect(surf, SOFT, r, border_radius=5)
        pygame.draw.rect(surf, ACCENT, (r.x, r.y, r.w * self.value, r.h), border_radius=5)
        pygame.draw.circle(surf, INK, (int(r.x + r.w * self.value), r.centery), 11)


# ---------------------------------------------------------------- sheet music
class Sheet:
    BARS_PER_LINE = 4
    GAP = 12                      # distance between staff lines

    def __init__(self, bars, fonts):
        self.bars = bars
        self.f_small, self.f_clef = fonts

    @staticmethod
    def step(name):                # diatonic steps above E4 (bottom line)
        return (int(name[1]) - 4) * 7 + LETTERS.index(name[0]) - 2

    def draw_line(self, surf, first_bar, top, x0, width, beat_now):
        g = self.GAP
        bottom = top + 4 * g
        for i in range(5):
            pygame.draw.line(surf, INK, (x0, top + i * g), (x0 + width, top + i * g), 1)
        clef = self.f_clef.render("\U0001D11E", True, INK)
        surf.blit(clef, clef.get_rect(center=(x0 + 22, top + 2 * g + 4)))
        if first_bar == 0:
            for k, ch in enumerate("44"):
                d = self.f_small.render(ch, True, INK)
                surf.blit(d, d.get_rect(center=(x0 + 52, top + g + k * 2 * g)))
        start_x = x0 + 70
        bar_w = (x0 + width - start_x) / self.BARS_PER_LINE
        for j in range(self.BARS_PER_LINE):
            b = first_bar + j
            if b >= len(self.bars):
                break
            bx = start_x + j * bar_w
            bar = self.bars[b]
            end_x = bx + bar_w
            thick = 4 if b == len(self.bars) - 1 else 1
            pygame.draw.line(surf, INK, (end_x, top), (end_x, bottom), thick)
            num = self.f_small.render(str(b + 1), True, (130, 130, 130))
            surf.blit(num, (bx + 2, top - 34))
            ch = self.f_small.render(bar["chord"], True, ACCENT)
            surf.blit(ch, (bx + 24, top - 34))
            if bar["section"]:
                sec = self.f_small.render(bar["section"], True, INK)
                surf.blit(sec, (bx + 2, top - 56))
            # playhead
            bar_start = b * BAR_BEATS
            if bar_start <= beat_now < bar_start + BAR_BEATS:
                px = bx + 10 + (beat_now - bar_start) / BAR_BEATS * (bar_w - 20)
                pygame.draw.line(surf, ACCENT, (px, top - 14), (px, bottom + 14), 2)
            for nt in bar["notes"]:
                nx = bx + 16 + (nt["start"] - bar_start) / BAR_BEATS * (bar_w - 24)
                playing = nt["start"] <= beat_now < nt["start"] + nt["beats"]
                self.draw_note(surf, nt, nx, bottom, playing)

    def draw_note(self, surf, nt, x, bottom, playing):
        g = self.GAP
        s = self.step(nt["name"])
        y = bottom - s * g / 2
        color = ACCENT if playing else INK
        # ledger lines
        for ls in list(range(-2, s - 1, -2)) + list(range(10, s + 1, 2)):
            ly = bottom - ls * g / 2
            pygame.draw.line(surf, INK, (x - 11, ly), (x + 11, ly), 1)
        beats = nt["beats"]
        hollow = beats >= 2
        rect = pygame.Rect(0, 0, 15, 11)
        rect.center = (x, y)
        if hollow:
            pygame.draw.ellipse(surf, color, rect, 2)
        else:
            pygame.draw.ellipse(surf, color, rect)
        if beats in (1.5, 3):
            pygame.draw.circle(surf, color, (int(x + 12), int(y - (0 if s % 2 else 3))), 2)
        if beats < 4:
            if s >= 4:   # stem down
                pygame.draw.line(surf, color, (x - 7, y), (x - 7, y + 3.3 * g), 2)
                if beats == .5:
                    pygame.draw.line(surf, color, (x - 7, y + 3.3 * g), (x + 2, y + 2.3 * g), 2)
            else:        # stem up
                pygame.draw.line(surf, color, (x + 7, y), (x + 7, y - 3.3 * g), 2)
                if beats == .5:
                    pygame.draw.line(surf, color, (x + 7, y - 3.3 * g), (x + 15, y - 2.3 * g), 2)


# ---------------------------------------------------------------- game
def main():
    pygame.mixer.pre_init(SR, -16, 2, 1024)
    pygame.init()
    pygame.mixer.set_num_channels(8)
    W, H = 1100, 680
    screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption("Melody Maker - Morning Lanterns")
    font = pygame.font.SysFont("helvetica", 18)
    big = pygame.font.SysFont("helvetica", 34, bold=True)
    small = pygame.font.SysFont("helvetica", 15)
    clef_font = pygame.font.SysFont("applesymbols,segoeuisymbol,dejavusans", 64)

    # loading screen while synthesizing
    screen.fill(BG)
    msg = big.render("Composing & synthesizing the song...", True, INK)
    screen.blit(msg, msg.get_rect(center=(W // 2, H // 2)))
    pygame.display.flip()

    melody, bass, bars = build_song()
    total_beats = len(bars) * BAR_BEATS
    song_len = total_beats * BEAT
    total = int((song_len + 1.5) * SR)
    instruments = [("Piano", tone_piano, .30, .95), ("Flute", tone_flute, .32, .92),
                   ("Synth", tone_synth, .13, .85)]
    mel_sounds = []
    for name, fn, gain, legato in instruments:
        mel_sounds.append(to_sound(render(melody, fn, total, gain, legato)))
        pygame.event.pump()
    bass_sound = to_sound(render(bass, tone_bass, total, .55, .9))
    drum_sound = to_sound(render_drums(total_beats, total) * .45)
    sounds = mel_sounds + [bass_sound, drum_sound]
    channels = [pygame.mixer.Channel(i) for i in range(len(sounds))]

    sheet = Sheet(bars, (small, clef_font))
    btn_play = Button((40, 600, 120, 46), "Play")
    btn_stop = Button((175, 600, 100, 46), "Stop")
    inst_btns = [Button((330 + i * 115, 600, 105, 46), n) for i, (n, *_) in enumerate(instruments)]
    bass_slider = Slider((720, 618, 300, 10), .6)

    inst = 0
    state = "stopped"        # stopped | playing | paused
    start_ticks = 0
    paused_at = 0.0
    score, streak, judged = 0, 0, set()
    feedback, feedback_t = "", 0

    def song_time():
        if state == "playing":
            return (pygame.time.get_ticks() - start_ticks) / 1000
        return paused_at

    def apply_mix():
        for i, ch in enumerate(channels[:3]):
            ch.set_volume(1.0 if i == inst else 0.0)
        channels[3].set_volume(bass_slider.value)
        channels[4].set_volume(.8)

    def play_pause():
        nonlocal state, start_ticks, paused_at
        if state == "stopped":
            for ch, snd in zip(channels, sounds):
                ch.play(snd)
            start_ticks = pygame.time.get_ticks()
            state = "playing"
            judged.clear()
        elif state == "playing":
            pygame.mixer.pause()
            paused_at = song_time()
            state = "paused"
        else:
            pygame.mixer.unpause()
            start_ticks = pygame.time.get_ticks() - int(paused_at * 1000)
            state = "playing"
        apply_mix()

    def stop():
        nonlocal state, paused_at
        pygame.mixer.stop()
        state, paused_at = "stopped", 0.0

    def tap():
        nonlocal score, streak, feedback, feedback_t
        if state != "playing":
            return
        now = song_time() / BEAT
        cands = [(abs(n["start"] - now), i) for i, n in enumerate(melody)
                 if i not in judged and abs(n["start"] - now) < .5]
        if not cands:
            streak, feedback = 0, "Miss"
        else:
            d, i = min(cands)
            judged.add(i)
            if d < .12:
                streak += 1
                score += 100 + 10 * streak
                feedback = "Perfect!"
            elif d < .3:
                streak += 1
                score += 50
                feedback = "Good"
            else:
                streak, feedback = 0, "Late" if melody[i]["start"] < now else "Early"
        feedback_t = pygame.time.get_ticks()

    clock = pygame.time.Clock()
    while True:
        for ev in pygame.event.get():
            if ev.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            bass_slider.handle(ev)
            if ev.type == pygame.MOUSEBUTTONDOWN and ev.button == 1:
                if btn_play.hit(ev.pos):
                    play_pause()
                elif btn_stop.hit(ev.pos):
                    stop()
                for i, b in enumerate(inst_btns):
                    if b.hit(ev.pos):
                        inst = i
            if ev.type == pygame.KEYDOWN:
                if ev.key == pygame.K_SPACE:
                    tap()
                elif ev.key == pygame.K_p:
                    play_pause()
                elif ev.key == pygame.K_s:
                    stop()
                elif ev.key in (pygame.K_1, pygame.K_2, pygame.K_3):
                    inst = ev.key - pygame.K_1
        if state == "playing":
            apply_mix()
            if song_time() > song_len + 1:
                stop()

        t = song_time()
        beat_now = t / BEAT if state != "stopped" else -1

        # ---- draw
        screen.fill(BG)
        title = big.render("Morning Lanterns", True, INK)
        screen.blit(title, (40, 22))
        sub = small.render("Original song in C major  ·  96 BPM  ·  72 bars  ·  melody on treble staff",
                           True, (110, 110, 110))
        screen.blit(sub, (42, 64))

        pygame.draw.rect(screen, PANEL, (25, 95, W - 50, 470), border_radius=12)
        cur_bar = max(0, int(beat_now // BAR_BEATS))
        line0 = (cur_bar // Sheet.BARS_PER_LINE) * Sheet.BARS_PER_LINE
        for k in range(3):
            fb = line0 + k * Sheet.BARS_PER_LINE
            if fb < len(bars):
                sheet.draw_line(screen, fb, 170 + k * 140, 45, W - 90, beat_now)

        # status / score
        mm, ss = divmod(int(t), 60)
        lm, ls = divmod(int(song_len), 60)
        status = font.render(f"{mm}:{ss:02d} / {lm}:{ls:02d}   Bar {min(cur_bar + 1, len(bars))}/{len(bars)}",
                             True, INK)
        screen.blit(status, (W - 330, 30))
        sc = font.render(f"Score {score}   Streak {streak}", True, ACCENT)
        screen.blit(sc, (W - 330, 56))
        if feedback and pygame.time.get_ticks() - feedback_t < 600:
            fbt = big.render(feedback, True, ACCENT)
            screen.blit(fbt, fbt.get_rect(center=(W // 2, 40)))
        prog_w = (W - 50) * min(1, t / song_len)
        pygame.draw.rect(screen, ACCENT, (25, 568, prog_w, 4))

        btn_play.label = "Pause" if state == "playing" else "Play"
        btn_play.draw(screen, font)
        btn_stop.draw(screen, font)
        for i, b in enumerate(inst_btns):
            b.draw(screen, font, active=(i == inst))
        lbl = font.render(f"Bass strength: {int(bass_slider.value * 100)}%", True, INK)
        screen.blit(lbl, (720, 588))
        bass_slider.draw(screen)
        hint = small.render("SPACE: tap each melody note   P: play/pause   S: stop   1/2/3: instrument",
                            True, (120, 120, 120))
        screen.blit(hint, (40, 652))

        pygame.display.flip()
        clock.tick(60)


if __name__ == "__main__":
    main()
