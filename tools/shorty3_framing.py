"""Compile a tracked clip into one FFmpeg filter graph, keeping audio upstream."""


def _n(x):
    return f"{float(x):.9f}".rstrip("0").rstrip(".") or "0"


def _curve(points, axis):
    # Balanced tree avoids nested-if parser limits on long trajectories.
    def branch(lo, hi):
        if hi - lo > 1:
            mid = (lo + hi) // 2
            return f"if(lt(t,{_n(points[mid][0])}),{branch(lo,mid)},{branch(mid,hi)})"
        a, v = points[lo][0], points[lo][axis]
        if hi == len(points) or points[hi][axis] == v:
            return _n(v)
        b, u = points[hi][0], points[hi][axis]
        return f"({_n(v)}+({_n(u-v)})*(t-{_n(a)})/{_n(b-a)})"
    return branch(0, len(points))


def _crop(plan, subject, width, height, panel):
    def axis(k):
        value = _curve(plan["tracks"][subject], k)
        for a, b, x, y in plan["overrides"].get(subject, []):
            value = f"if(gte(t,{_n(a)})*lt(t,{_n(b)}),{_n(x if k == 1 else y)},{value})"
        return value

    # Cap each panel at half the source width. Derive both dimensions from
    # the same ratio, then bound its origin so no black padding is needed.
    extent = "iw/2" if panel else "iw"
    cw = f"max(2,trunc(min({extent},ih*{width}/{height})/2)*2)"
    ch = f"max(2,trunc(ow*{height}/{width}/2)*2)"
    x = f"clip(iw*({axis(1)})-ow/2,0,iw-ow)"
    y = f"clip(ih*({axis(2)})-oh*0.38,0,ih-oh)"
    return f"crop=w='{cw}':h='{ch}':x='{x}':y='{y}',scale={width}:{height}:flags=bicubic,setsar=1"


def compose(plan, width, height, index):
    layouts = plan["layouts"]
    modes = list(dict.fromkeys(mode for _, mode in layouts))
    prefix = f"fr{index}_"
    if modes == ["solo"]:
        return _crop(plan, "solo", width, height, False) + ",format=rgba"
    if len(modes) == 1 and modes[0] != "duo":
        return _crop(plan, modes[0], width, height, False) + ",format=rgba"
    branches, steps = [], []
    for mode in modes:
        if mode == "duo":
            half = height // 2
            for side in ("left", "right"):
                label = f"[{prefix}panel_{side}]"
                branches.append(label)
                steps.append(label + _crop(plan, side, width, half, True) + f"[{prefix}{side}_out]")
            steps.append(f"[{prefix}left_out][{prefix}right_out]vstack=inputs=2[{prefix}duo]")
        else:
            label = f"[{prefix}in_{mode}]"
            branches.append(label)
            steps.append(label + _crop(plan, mode, width, height, False) + f"[{prefix}{mode}]")
    steps.insert(0, f"split={len(branches)}" + "".join(branches))
    base = f"[{prefix}{modes[0]}]"
    for n, mode in enumerate(modes[1:]):
        ranges = []
        for j, (start, choice) in enumerate(layouts):
            if choice == mode:
                expr = f"gte(t,{_n(start)})"
                if j + 1 < len(layouts):
                    expr += f"*lt(t,{_n(layouts[j+1][0])})"
                ranges.append(expr)
        output = f"[{prefix}switch{n}]"
        steps.append(f"{base}[{prefix}{mode}]overlay=enable='{'+'.join(ranges)}'{output}")
        base = output
    steps.append(base + "format=rgba")
    return ";".join(steps)
