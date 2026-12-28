"""What a montage needs to know about a sound: its name, when it hits, how loud it is and what it is for.

`hit` is the moment of the file that falls on the word: the first attack, or the top of a sound that builds up.
`level` is the loudest part. It lets every sound play at a similar volume. The use comes from the name of the file.
"""
import json
import re
import subprocess

RATE = 48000
QUIET = 1e-5  # The level of silence: -100 dB, and not minus infinity.
RISING = ("riser", "reverse", "maximize", "open")
# First match wins. The words are looked for in the name of the file.
USES = (
    ("riser|reverse", "builds up, the peak falls on the word"), ("slam", "door slammed, for a refusal or an end"), ("shutdown", "power goes out, for a loss or a failure"),
    ("money|cash", "money or a sale"), ("shimmer", "light and warm, for a hopeful idea"), ("boom|impact|core", "deep boom or hit, on a punchline or a strong word"),
    ("shutter|camera|lens", "camera shutter, for a photo or a freeze"), ("typing", "keyboard, under a text that appears"),
    ("mouse_click|^click|/click|select|toggle|switch|tick", "small click, for a detail or a list"),
    ("cha_ching|register|coin", "money or a sale"), ("ding|bell|bong", "bell, for an idea or a right answer"),
    ("right|confirmation", "success or a right answer"), ("wrong|error", "failure or a wrong answer"),
    ("woosh|whoosh", "fast move, for a transition or a change of idea"), ("glitch|scratch", "digital fault"),
    ("pop|pluck|drop|glass", "light pop, for a word or an object that appears"), ("heartbeat|timer", "tension or waiting"),
    ("message|iphone", "phone"), ("knife", "threat or a sharp word"), ("among_us|fahhh|duck", "joke"),
    ("question", "doubt or a question"), ("maximize|open|pixel", "something opens or appears"),
    ("minimize|close|back", "something closes or leaves"), ("scroll|data|gear", "machine or data at work"),
)


def identifier(path, folder):
    """Name written in a montage: kenney/click_001, cha_ching."""
    name = re.sub(r"\(.*?\)", "", path.relative_to(folder).with_suffix("").as_posix()).lower()
    return re.sub(r"[^a-z0-9/]+", "_", name).strip("_")


def measure(path, folder):
    import numpy as np

    from tools.ffmpeg import get_ffmpeg_exe

    raw = subprocess.run([get_ffmpeg_exe(), "-v", "error", "-i", str(path), "-ac", "2", "-ar", str(RATE), "-f", "f32le", "-"],
                         capture_output=True, check=True, stdin=subprocess.DEVNULL).stdout
    both = np.frombuffer(raw, np.float32).astype(float).reshape(-1, 2)
    sound = np.sqrt((both ** 2).mean(1))  # As it is played: in stereo.

    def levels(seconds):
        size = round(RATE * seconds)
        padded = np.pad(sound, (0, -len(sound) % size))
        return np.sqrt((padded.reshape(-1, size) ** 2).mean(1))

    fine = levels(0.005)
    name = identifier(path, folder)
    rising = any(word in name for word in RISING)
    hit = int(fine.argmax()) if rising else int(np.argmax(fine > 0.35 * fine.max()))
    use = next((use for words, use in USES if re.search(words, name)), "short sound")
    return {"file": path.relative_to(folder).as_posix(), "duration": round(len(sound) / RATE, 2), "hit": round(hit * 0.005, 3),
            "level": round(20 * float(np.log10(max(QUIET, levels(0.05).max()))), 1), "peak": round(20 * float(np.log10(max(QUIET, np.abs(both).max()))), 1),
            "use": use}


def write(file, sounds):
    """One sound per line, in the order of the names. The list is replaced whole."""
    lines = ",\n".join(f" {json.dumps(name)}: {json.dumps(item)}" for name, item in sorted(sounds.items()))
    draft = file.with_name(file.name + ".part")
    draft.write_text("{\n" + lines + "\n}\n", encoding="utf-8", newline="\n")
    draft.replace(file)
