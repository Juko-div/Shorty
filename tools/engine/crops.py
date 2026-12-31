"""Fixed or moving crops, written for FFmpeg."""


def _position(shot):
    """A shot holds one position (start, end, x), or slides to another one (start, end, x, x2)."""
    start, end, x = shot[:3]
    x, target = int(x), int(shot[3]) if len(shot) >= 4 else int(x)
    if target == x or end - start <= 1e-3:
        return str(x)
    since = f"t-{start:.3f}" if start >= 0 else f"t+{-start:.3f}"  # The shot can start before the clip.
    return f"({x}+({target - x})*({since})/{end - start:.3f})"


def position_at(value, time):
    """Where a crop stands at a moment. `value` is a number, or shots."""
    if not isinstance(value, tuple):
        return value
    shot = next((shot for shot in value if time < shot[1]), value[-1])
    if len(shot) == 3 or shot[1] - shot[0] <= 1e-3:
        return shot[2]
    return shot[2] + (shot[3] - shot[2]) * min(1.0, max(0.0, (time - shot[0]) / (shot[1] - shot[0])))


def moving(shots):
    """Position over time. Each shot lasts until its end, the last one until the end of the clip."""
    expression = _position(shots[-1])
    for shot in reversed(shots[:-1]):
        expression = f"if(lt(t,{shot[1]}),{_position(shot)},{expression})"
    return expression


def crop(width, height, x, y=0):
    """`x` and `y` are numbers, or shots when the frame moves."""
    if not isinstance(x, tuple) and not isinstance(y, tuple):
        return f"crop={width}:{height}:{x}:{y}"
    x, y = (f"'{moving(value)}'" if isinstance(value, tuple) else value for value in (x, y))
    return f"crop={width}:{height}:x={x}:y={y}"
