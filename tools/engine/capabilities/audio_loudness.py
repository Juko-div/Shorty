from . import capability


@capability("audio.loudness")
class Loudness:
    """Even out the voice and bring the clip to -14 LUFS, the level of short video platforms."""

    def compile(self, graph):
        graph.sound(f"{graph.audio}highpass=f=80,acompressor=threshold=-18dB:ratio=2.5:attack=5:release=80,"
                    "loudnorm=I=-14:TP=-1.0:LRA=11", "a_norm")
