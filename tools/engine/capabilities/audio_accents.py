from . import capability
from ..settings import Fields, File, Instant, Number, Several, Text

CUE = Fields({"file": File(), "times": Several(Instant(), least=1), "length": Number(least=0.05, help="Seconds kept from the file."),
              "gain": Number(help="Decibels. Between -18 and -10 under a voice.")},
             {"only_with": Text("Name of an effect. The sound is left out when the clip does not have it.")})


@capability("audio.accents")
class Accents:
    """Short sounds that underline what appears on screen."""
    cues: Several(CUE)

    def arrange(self, clock):
        return self if self.cues else None

    def compile(self, graph):
        voice, outputs = graph.audio, []
        for cue in self.cues:
            source = f"[{graph.input('-i', cue['file'])}:a]"
            branches = [source]
            if len(cue["times"]) > 1:  # Decode the file once even when it plays several times.
                branches = [graph.label("accent_in") for _ in cue["times"]]
                graph.add_sound(f"{source}asplit={len(branches)}{''.join(branches)}")
            for branch, time in zip(branches, cue["times"]):
                outputs.append(graph.label("accent"))
                graph.add_sound(
                    f"{branch}atrim=duration={cue['length']},asetpts=PTS-STARTPTS,highpass=f=110,"
                    f"volume={cue['gain']}dB,afade=t=out:st={cue['length'] - 0.04:.2f}:d=0.04,"
                    f"adelay={round(time * 1000)}:all=1{outputs[-1]}")
        graph.sound(f"{voice}{''.join(outputs)}amix=inputs={len(outputs) + 1}:duration=first:"
                    "dropout_transition=0:normalize=0,alimiter=limit=0.89:level=0:latency=1", "a_accented")
