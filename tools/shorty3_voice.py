"""Local French narration. No network or provider keys. Reuse WAV takes on revision."""

import hashlib
import json
import subprocess
import wave
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "temp/shorty3-tts/kokoro-int8-multi-lang-v1_0"


def wav(path, data, rate):
    with wave.open(str(path), "wb") as f:
        f.setparams((1 if data.ndim == 1 else data.shape[1], 2, rate, 0, "NONE", ""))
        f.writeframes((np.clip(data, -1, 1) * 32767).astype("<i2").tobytes())


def voice_engine():
    import sys

    compat = ROOT / "temp/shorty3-tts/compat"
    if compat.is_dir():
        sys.path.insert(0, str(compat))
    import sherpa_onnx as s

    model = s.OfflineTtsKokoroModelConfig(
        model=str(MODEL / "model.int8.onnx"),
        voices=str(MODEL / "voices.bin"),
        tokens=str(MODEL / "tokens.txt"),
        data_dir=str(MODEL / "espeak-ng-data"),
        lang="fr",
    )
    cfg = s.OfflineTtsConfig(model=s.OfflineTtsModelConfig(kokoro=model, num_threads=2))
    if not cfg.validate():
        raise RuntimeError("Vérifier les fichiers du modèle Kokoro dans " + str(MODEL))
    return s.OfflineTts(cfg)


def create(backend, takes, out):
    out.mkdir(exist_ok=True, parents=True)
    engine = None
    manifest = []
    for idx, (at, text) in enumerate(takes):
        key = hashlib.sha256((backend + text + "/v1").encode()).hexdigest()[:12]
        path = out / f"voix_{key}.wav"
        if not path.is_file():
            if backend == "kokoro":
                engine = engine or voice_engine()
                voice = engine.generate(text, sid=30, speed=1.02)
                data = np.asarray(voice.samples, dtype=np.float32)
                nz = np.flatnonzero(abs(data) > 0.003)
                if not len(nz):
                    raise ValueError("Prise muette")
                data = data[max(0, nz[0] - 1600) : nz[-1] + 3200]
                wav(path, data * (0.77 / max(0.1, abs(data).max())), voice.sample_rate)
            else:
                script = """$ErrorActionPreference='Stop'
$v=New-Object -ComObject SAPI.SpVoice
$voices=$v.GetVoices('Language=40C')
if($voices.Count -lt 1){throw 'Voix française absente'}
$v.Voice=$voices.Item(0)
$f=New-Object -ComObject SAPI.SpFileStream
$f.Format.Type=22
$f.Open($env:SHORTY_WAV,3,$false)
try{$v.AudioOutputStream=$f; $null=$v.Speak($env:SHORTY_LINE,0)} finally {$f.Close()}"""
                import os

                subprocess.run(
                    [
                        "powershell.exe",
                        "-NoProfile",
                        "-NonInteractive",
                        "-Command",
                        script,
                    ],
                    env=dict(os.environ, SHORTY_WAV=str(path), SHORTY_LINE=text),
                    check=True,
                )
        with wave.open(str(path)) as f:
            length = f.getnframes() / f.getframerate()
        manifest.append(
            {
                "path": path.name,
                "start": at,
                "duration": length,
                "text": text,
                "voice": backend,
            }
        )
        print(round(length, 2), text, flush=True)
    (out / "voix.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    return manifest
