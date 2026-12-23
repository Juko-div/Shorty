from typing import Optional

from . import capability
from ..graph import escaped


def ass_filter(file, fonts):
    return f"ass='{escaped(file)}'" + (f":fontsdir='{escaped(fonts)}'" if fonts else "")


def shown_except(hidden):
    """Option that switches a filter off on some intervals."""
    inside = "+".join(f"gte(t,{start:.3f})*lt(t,{end:.3f})" for start, end in hidden)
    return f":enable='not({inside})'" if inside else ""


@capability("captions.ass")
class AssCaptions:
    """Write subtitle files over the picture, except where the source already shows its own."""
    files: tuple
    fonts: Optional[str] = None
    hidden: tuple = ()

    def compile(self, graph):
        under, filters = graph.video, ",".join(ass_filter(file, self.fonts) for file in self.files)
        if not self.hidden:
            graph.picture(f"{under}{filters}", "with_captions")
            return
        # The ass filter cannot be switched off. The blend passes the clean picture instead.
        clean, copy, written = map(graph.label, ("clean", "to_write", "written"))
        graph.add(f"{under}split{clean}{copy}")
        graph.add(f"{copy}{filters}{written}")
        graph.picture(f"{clean}{written}blend=all_mode=normal:all_opacity=0{shown_except(self.hidden)}", "with_captions")
