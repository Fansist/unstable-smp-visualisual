#!/usr/bin/env python3
"""make_audio.py - procedural score + SFX for the Unstable SMP war map (no voices).
Every cue is driven by the same BATTLE_EVENTS timeline as the picture."""
import sys, os, math, wave
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import generate_war_map as G

SR = 48000
N = int(G.DUR * SR)
rng = np.random.default_rng(7)
L = np.zeros(N); R = np.zeros(N)

def tt(n): return np.arange(n) / SR
def env(n, a=0.01, r=0.5):
    t = tt(n); e = np.minimum(1, t / max(a, 1e-4)) * np.exp(-t / max(r, 1e-4)); return e
def add(sig, t0, pan=0.0, gain=1.0):
    i = int(t0 * SR)
    if i >= N: return
    s = sig[: N - i] * gain
    L[i:i + len(s)] += s * math.sqrt((1 - pan) / 2) * 1.414 / 1.414
    R[i:i + len(s)] += s * math.sqrt((1 + pan) / 2)
def lowpass(x, cutoff):
    a = math.exp(-2 * math.pi * cutoff / SR); y = np.empty_like(x); acc = 0.0
    # vectorised one-pole via lfilter-like recursion
    from scipy.signal import lfilter
    return lfilter([1 - a], [1, -a], x)
def noise(n): return rng.standard_normal(n)

# ---------------------------------------------------------------- music bed
BPM = 92; beat = 60 / BPM
def note(f, dur, kind="saw", amp=0.2):
    n = int(dur * SR); t = tt(n)
    if kind == "saw": s = 2 * ((t * f) % 1) - 1
    elif kind == "sq": s = np.sign(np.sin(2 * np.pi * f * t))
    else: s = np.sin(2 * np.pi * f * t)
    return s * amp
def hz(m): return 440 * 2 ** ((m - 69) / 12)

# chord progressions per act (minor, darker as war spreads)
ACTS = [(0, 45, [50, 46, 43, 45], 0.8), (45, 90, [48, 44, 41, 43], 1.0), (90, 135, [47, 43, 40, 42], 1.1)]
for a0, a1, roots, inten in ACTS:
    t = a0; i = 0
    while t < a1:
        root = roots[i % 4]; dur = 4 * beat * 2
        dur_ = min(dur, a1 - t)
        pad = np.zeros(int(dur_ * SR))
        for m in (root, root + 3, root + 7, root + 12):
            for det in (-0.12, 0.12):
                pad += note(hz(m) * (1 + det / 100), dur_, "saw", 0.035)
        pad = lowpass(pad, 700 + 300 * inten)
        n = len(pad); fade = np.minimum(1, np.minimum(tt(n) / 0.8, (dur_ - tt(n)) / 0.8))
        add(pad * fade, t, -0.2, 0.9)
        bass = lowpass(note(hz(root - 12), dur_, "sq", 0.10), 260) * fade
        add(bass, t, 0.0, 1.0)
        t += dur; i += 1
# war drums: kick on beats, toms on offbeats, intensity rises inside battles
def kick():
    n = int(0.35 * SR); t = tt(n); f = 50 + 90 * np.exp(-t * 30)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 9) * 0.55
def tom(f0=110):
    n = int(0.3 * SR); t = tt(n); f = f0 * (1 + 0.5 * np.exp(-t * 20))
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t * 10) * 0.25 + lowpass(noise(n), 2000) * np.exp(-t * 30) * 0.05
K = kick(); TM = tom(); TM2 = tom(150)
def in_battle(t): return any(b["t0"] <= t <= b["t1"] for b in G.BATTLE_EVENTS)
k = 0; t = 0.6
while t < G.DUR - 1.2:
    bt = in_battle(t)
    act = 0 if t < 45 else 1 if t < 90 else 2
    if k % 2 == 0 or bt: add(K, t, 0, 0.9 if bt else 0.55)
    if bt and k % 4 == 3: add(TM, t + beat / 2, -0.4, 0.9)
    if bt and act >= 1 and k % 2 == 1: add(TM2, t + beat / 2, 0.4, 0.7)
    t += beat; k += 1
# ostinato strings in battles
for b in G.BATTLE_EVENTS:
    t = b["t0"]; j = 0
    root = 62 if b["act"] == 1 else 60 if b["act"] == 2 else 59
    while t < b["t1"] - 0.2:
        m = root + [0, 3, 7, 3][j % 4] + 12
        s = note(hz(m), beat / 2 * 0.9, "saw", 0.05); s = lowpass(s, 1800) * env(len(s), 0.005, 0.18)
        add(s, t, 0.3 if j % 2 else -0.3)
        t += beat / 2; j += 1

# ---------------------------------------------------------------- SFX library
def boom(size=1.0):
    n = int(1.6 * SR); t = tt(n)
    s = lowpass(noise(n), 900 * size) * np.exp(-t * 3.2) * 0.9
    s += np.sin(2 * np.pi * np.cumsum(60 * np.exp(-t * 2) + 30) / SR) * np.exp(-t * 4) * 0.7
    return s * size
def whoosh(dur=0.6, up=True):
    n = int(dur * SR); t = tt(n); x = noise(n)
    out = np.zeros(n); seg = 2048
    for i in range(0, n, seg):
        u = i / n; fc = 400 + 3500 * (u if up else 1 - u)
        out[i:i + seg] = lowpass(x[i:i + seg], fc)
    return out * np.sin(np.pi * t / dur) * 0.35
def thunk():
    n = int(0.4 * SR); t = tt(n)
    return (np.sin(2 * np.pi * 70 * t) * np.exp(-t * 14) * 0.8 + lowpass(noise(n), 1500) * np.exp(-t * 40) * 0.3)
def tick():
    n = int(0.05 * SR); t = tt(n); return np.sin(2 * np.pi * 1800 * t) * np.exp(-t * 90) * 0.25
def horn(f=196, dur=1.6):
    n = int(dur * SR); t = tt(n)
    vib = 1 + 0.006 * np.sin(2 * np.pi * 5 * t)
    ph = 2 * np.pi * np.cumsum(f * vib) / SR
    s = sum(np.sin(k * ph) / k ** 1.2 for k in range(1, 8))
    e = np.minimum(1, t / 0.15) * np.minimum(1, (dur - t) / 0.4)
    return lowpass(s, 2200) * e * 0.28
def beam():
    n = int(2.2 * SR); t = tt(n); f = 300 + 1500 * np.minimum(1, t / 0.6)
    s = np.sign(np.sin(2 * np.pi * np.cumsum(f) / SR)) * 0.12 * np.exp(-np.maximum(0, t - 0.6) * 2)
    bb = np.concatenate([np.zeros(int(0.55 * SR)), boom(1.6), np.zeros(n)])[:n]
    return lowpass(s, 4000) + bb
def portal():
    n = int(2.5 * SR); t = tt(n)
    s = sum(np.sin(2 * np.pi * (f + 8 * np.sin(2 * np.pi * 0.7 * t)) * t) for f in (110, 164.8, 220.5)) * 0.08
    return (s + lowpass(noise(n), 900) * 0.08) * np.minimum(1, t / 0.4) * np.minimum(1, (2.5 - t) / 0.8)
def warden_thud():
    n = int(0.9 * SR); t = tt(n)
    s = np.sin(2 * np.pi * np.cumsum(45 + 40 * np.exp(-t * 8)) / SR) * np.exp(-t * 4) * 0.9
    ring = np.sin(2 * np.pi * 520 * t) * np.exp(-t * 6) * 0.08 * np.sin(2 * np.pi * 9 * t)
    return s + ring
def clash(dur):
    n = int(dur * SR); out = np.zeros(n)
    for i in range(int(dur * 9)):
        p = rng.integers(0, max(1, n - 4000)); m = int(0.05 * SR); t = tt(m)
        out[p:p + m] += np.sin(2 * np.pi * rng.uniform(2200, 3800) * t) * np.exp(-t * 70) * 0.10
    return out + lowpass(noise(n), 1200) * 0.035

# ---------------------------------------------------------------- place cues from the timeline
for T in G.TITLES: add(boom(0.8), T["t0"] + 0.1, 0, 0.6); add(whoosh(0.9), T["t0"] - 0.2, 0, 0.8)
for b in G.BATTLE_EVENTS:
    add(whoosh(0.5), b["t0"] - 0.1, 0.6, 0.7)                      # HUD slide-in
    add(clash(b["t1"] - b["t0"] - 1.0), b["t0"] + 0.4 * (b["t1"] - b["t0"]), 0.2, 0.9)
    for side, label, icon, tf in b["gear"]: add(tick(), tf, 0.6, 2.2); add(thunk(), tf, 0.5, 0.5)
    for loc, fk, tf in b["flips"]: add(boom(0.5), tf, -0.2, 0.55)
    st = b["t1"] - 0.24 * (b["t1"] - b["t0"]); add(thunk(), st + 0.3, 0.5, 1.0)  # victory stamp
    for a in b["arrows"]: add(whoosh(min(1.4, a["t1"] - a["t0"]), True), a["t0"], -0.3, 0.45)
    for fx in b["fx"]:
        k = fx["kind"]
        if k == "boom":
            for i in range(fx.get("n", 4)): add(boom(0.9), fx["t"] + i * 0.12, rng.uniform(-0.5, 0.5), 0.6)
        elif k == "beam": add(beam(), fx["t"] - 0.5, 0, 1.0)
        elif k == "portal": add(portal(), fx["t"], -0.5, 1.0)
        elif k == "horns":
            for i, f in enumerate((174.6, 196.0, 220.0)): add(horn(f, 2.2), fx["t"] + i * 0.45, (i - 1) * 0.6, 1.0)
        elif k == "wardens":
            for i in range(9): add(warden_thud(), fx["t"] + i * 0.18 + 0.7, rng.uniform(-0.6, 0.6), 0.8)
        elif k == "volley":
            for i in range(int(fx["dur"] * 10)): add(whoosh(0.18, False), fx["t"] + i * 0.1, rng.uniform(-0.8, 0.8), 0.25)
    if b.get("countdown"):
        for s_ in range(30):
            add(tick(), b["t0"] + 0.3 + s_ * (b["t1"] - 0.6 - b["t0"] - 0.3) / 30, 0.3, 1.6)
add(portal(), G.FINALE_T0 + 1.0, 0, 1.4)
add(horn(146.8, 3.0), G.FINALE_T0 + 1.8, 0, 0.8)
add(boom(1.2), G.ENDCARD_T0, 0, 0.7)

# ---------------------------------------------------------------- master
mix = np.stack([L, R], 1)
t = tt(N)
mix *= np.minimum(1, t / 0.8)[:, None] * np.minimum(1, (G.DUR - t) / 1.6)[:, None]
mix = np.tanh(mix * 1.1) / np.tanh(1.1)
mix /= max(1e-6, np.abs(mix).max()) / 0.89
out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "score.wav")
with wave.open(out, "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
    w.writeframes((mix * 32767).astype(np.int16).tobytes())
print("wrote", out)
