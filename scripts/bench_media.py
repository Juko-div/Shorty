"""Fingerprint of the decoded pictures and sound of a file, for the benchmarks."""
import hashlib

import av


def inspect_media(path):
    result = {}
    for kind in ("video", "audio"):
        digest = hashlib.sha256()
        count = 0
        with av.open(str(path)) as src:
            for frame in src.decode(**{kind: 0}):
                digest.update(str(frame.pts * frame.time_base).encode())
                digest.update(frame.to_ndarray().tobytes())
                count += getattr(frame, "samples", 1)
        result[kind] = [count, digest.hexdigest()]
    return result
