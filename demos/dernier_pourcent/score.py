"""Original procedural score and foley. All cues are in output seconds."""

import numpy as np
from voice import OUT, wav

RATE = 48000
DURATION = 52
KEYS = [28.4 + 0.143 * i + 0.043 * (i % 3) for i in range(24)]


def generate(out=OUT):
    out.mkdir(exist_ok=True, parents=True)
    rng = np.random.default_rng(253)
    music = np.zeros((RATE * DURATION, 2), dtype=np.float32)
    fx = np.zeros_like(music)

    def put(bus, at, signal, pan=0.0):
        j = round(at * RATE)
        n = min(len(signal), len(bus) - j)
        if n > 0:
            bus[j : j + n] += signal[:n, None] * np.sqrt([1 - pan, 1 + pan])

    def tone(at, hz, dur, vol, decay, bus=music, pan=0.0, bend=0.0, attack=0.009):
        t = np.arange(int(RATE * dur)) / RATE
        a = 2 * np.pi * (hz * t + bend * (1 - np.exp(-12 * t)) / 12)
        sig = np.sin(a) + 0.24 * np.sin(2.001 * a) + 0.07 * np.sin(3.006 * a)
        env = (
            (1 - np.exp(-t / attack))
            * np.exp(-decay * t)
            * np.minimum(1, (dur - t) / 0.035)
        )
        put(bus, at, sig * env * vol, pan)
        if bus is music:
            put(bus, at + 0.13, sig * env * vol * 0.14, -pan)
            put(bus, at + 0.29, sig * env * vol * 0.09, pan)

    def note(at, midi, vol, dur=3.2):
        hz = 440 * 2 ** ((midi - 69) / 12)
        tone(at, hz, dur, vol, 1.08, pan=rng.uniform(-0.38, 0.38))
        tone(at + 0.012, hz * 1.0018, dur, vol * 0.3, 1.4, pan=0.32)

    def click(at, amp=0.09):
        t = np.arange(2400) / RATE
        n = rng.standard_normal(len(t))
        put(
            fx,
            at,
            (n - np.roll(n, 1)) * np.exp(-190 * t) * amp * 0.35,
            rng.uniform(-0.2, 0.2),
        )
        tone(at, rng.uniform(520, 700), 0.07, amp, 75, fx, bend=600, attack=0.001)

    def buzz(at):
        for j in [0, 0.19]:
            tone(at + j, 122, 0.142, 0.17, 4, fx, bend=28)
            tone(at + j, 248, 0.125, 0.054, 7, fx)

    for at in [0.08, 34.17, 41.82]:
        buzz(at)
    for at in KEYS:
        click(at)
    for at in [2.85, 8.19, 12.87, 17.9, 26.67, 32.18, 37.5, 42.32, 45.62]:
        click(at, 0.07)
    for i, hz in enumerate([896, 666]):
        tone(33.97 + i * 0.14, hz, 0.25, 0.083, 12, fx)
    for i, hz in enumerate([880, 1318.5]):
        tone(42.1 + i * 0.14, hz, 0.9, 0.08, 5, fx)
    # The pulse speeds up under the typing, then cuts to silence.
    for j, at in enumerate(
        np.r_[
            np.arange(2.8, 18, 1.5),
            np.arange(18.2, 32, 0.75),
            np.arange(32.13, 39.7, 0.53),
        ]
    ):
        tone(at, 58, 0.38, 0.095, 11, fx, bend=77)
        if j > 9:
            tone(at + 0.145, 78, 0.22, 0.046, 16, fx, bend=48)
    for i, chord in enumerate(
        [
            [38, 57, 64, 65],
            [34, 53, 57, 62],
            [41, 57, 60, 67],
            [36, 55, 60, 64],
            [38, 57, 64, 65],
            [34, 53, 57, 62],
            [33, 52, 58, 64],
            [38, 53, 57, 64],
            [34, 53, 60, 65],
        ]
    ):
        at = 2.85 + 4.06 * i
        for j, m in enumerate(chord):
            note(
                at + [0, 0.16, 0.49, 1.45][j],
                m,
                [0.078, 0.033, 0.038, 0.033][j],
                min(4, 40 - at),
            )
    for at, m in [
        (42.5, 41),
        (43.16, 60),
        (43.6, 65),
        (44.28, 69),
        (45.7, 72),
        (46.9, 64),
        (47.5, 57),
        (47.7, 60),
        (48.2, 65),
        (48.75, 69),
        (49.1, 77),
    ]:
        note(at, m, 0.071 if m < 50 else 0.052)
    for bus, name in [(music, "piano"), (fx, "gestes")]:
        bus[-RATE:] *= np.linspace(1, 0, RATE)[:, None]
        wav(out / (name + ".wav"), bus, RATE)


if __name__ == "__main__":
    generate()
