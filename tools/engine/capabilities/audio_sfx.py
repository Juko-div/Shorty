from . import capability
from ..errors import EngineError
from ..library import AUDIO, Sound, sounds
from ..settings import Instant, Number, Several

FORMAT = "aformat=sample_rates=48000:channel_layouts=stereo"  # Otherwise a mono or 44.1 kHz sound lowers the whole clip.
USUAL, LOUDEST = -18.0, -3.0  # Level of the loudest part of a sound, and highest peak, in dB. The voice is around -14.


@capability("audio.sfx")
class Sfx:
    """Play a sound of the library on a word. All sounds have a comparable loudness.

    The attack of the sound falls on the time, or its peak when it builds up: the file may start before.
    Use one effect for each different sound, and few of them.
    """
    sound: Sound("Name given by the command sounds, such as vine_boom.")
    times: Several(Instant(), least=1, help='Usually [{"word": "w12"}].')
    volume: Number(-30, 12, help="Decibels more or less than usual.") = 0
    length: Number(least=0.05, help="Seconds kept after the time. By default the whole sound.") = None

    def compile(self, graph):
        item = sounds()[self.sound]
        file, hit = AUDIO / item["file"], item["hit"]
        if not file.is_file():
            raise EngineError("missing_file", f"Sound not found: {file}", file=str(file))
        gain = min(USUAL + self.volume - item["level"], LOUDEST - item["peak"])
        voice, source, outputs = graph.audio, f"[{graph.input('-i', file)}:a]", []
        branches = [source]
        if len(self.times) > 1:
            branches = [graph.label("sfx_in") for _ in self.times]
            graph.add_sound(f"{source}asplit={len(branches)}{''.join(branches)}")
        for branch, time in zip(branches, self.times):
            skipped = max(0.0, hit - time)  # The clip starts after the sound.
            end = f":end={hit + self.length:.3f}" if self.length else ""
            fade = f",afade=t=out:st={max(0.0, hit + self.length - skipped - 0.04):.3f}:d=0.04" if self.length else ""
            outputs.append(graph.label("sfx"))
            graph.add_sound(f"{branch}atrim=start={skipped:.3f}{end},asetpts=PTS-STARTPTS,{FORMAT},volume={gain:.2f}dB{fade},"
                            f"adelay={round(max(0.0, time - hit) * 1000)}:all=1{outputs[-1]}")
        graph.sound(f"{voice}{''.join(outputs)}amix=inputs={len(outputs) + 1}:duration=first:dropout_transition=0:"
                    "normalize=0,alimiter=limit=0.89:level=0:latency=1", "a_sfx")
