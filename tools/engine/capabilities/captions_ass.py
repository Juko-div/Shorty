from dataclasses import replace

from . import capability
from ..graph import escaped
from ..settings import File, PassageSpan, Prepared, Several, Text

LAYOUT = Text("Layout of the clip, which sets the height of the text: full, blur, square, smart, card or crop_card_title.")
HIDDEN = Several(PassageSpan(), help="Moments when the source shows its own captions.")


def ass_filter(file, fonts):
    return f"ass='{escaped(file)}'" + (f":fontsdir='{escaped(fonts)}'" if fonts else "")


def shown_except(hidden):
    """Option that switches a filter off on some intervals."""
    inside = "+".join(f"gte(t,{start:.3f})*lt(t,{end:.3f})" for start, end in hidden)
    return f":enable='not({inside})'" if inside else ""


@capability("captions.ass")
class AssCaptions:
    """Write subtitle files over the picture, except where the source already shows its own."""
    files: Several(File(help="ASS files, timed from the start of the first cut."), least=1)
    fonts: File("Folder of the fonts.") = None
    hidden: HIDDEN = ()
    late: Prepared() = 0  # Seconds of the files that come before the clip.

    def arrange(self, clock):
        return replace(self, late=round(self.late - clock.shift, 6)) if clock.shift else self

    def compile(self, graph):
        under, filters = graph.video, ",".join(ass_filter(file, self.fonts) for file in self.files)
        if self.late:  # The subtitles are read on their own clock.
            filters = f"setpts=PTS+{self.late:.6f}/TB,{filters},setpts=PTS-{self.late:.6f}/TB"
        if not self.hidden:
            graph.picture(f"{under}{filters}", "with_captions")
            return
        # The ass filter cannot be switched off. The blend passes the clean picture instead.
        clean, copy, written = map(graph.label, ("clean", "to_write", "written"))
        graph.add(f"{under}split{clean}{copy}")
        graph.add(f"{copy}{filters}{written}")
        graph.picture(f"{clean}{written}blend=all_mode=normal:all_opacity=0{shown_except(self.hidden)}", "with_captions")
