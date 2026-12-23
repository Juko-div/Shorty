"""Short sounds placed on the timeline."""
from .graph import escaped


def place(graph, files, times, volume):
    """Play each file at its time, in seconds. Return the stream that mixes them all."""
    streams = []
    for file, time in zip(files, times):
        delay = max(0, round(time * 1000))
        streams.append(graph.label("placed"))
        graph.add_sound(f"amovie='{escaped(file)}',volume={volume:.2f},adelay=delays={delay}|{delay}{streams[-1]}")
    if len(streams) == 1:
        return streams[0]
    mixed = graph.label("placed_mix")
    graph.add_sound(f"{''.join(streams)}amix=inputs={len(streams)}:dropout_transition=0:normalize=0{mixed}")
    return mixed


def mix_over(graph, voice, stream, name):
    """Add a stream to the voice without lowering it."""
    graph.sound(f"{voice}{stream}amix=inputs=2:duration=first:dropout_transition=0:normalize=0", name)
