"""
Shorty AI - Moteur de Sous-titres « Kinetic Stack » (Style Luke Belmar / Empilement Cumulatif).
Module dédié et indépendant du style editorial_hybrid :
- Uniquement 2 polices : SF Pro Display Bold (sans_bold, jamais d'italique) + Yellowtail Regular (script calligraphique)
- Aucune brillance (zéro glow / zéro halo lumineux) : couleurs franches et nettes en Rouge (#F20C1A), Orange (#F57E12) et Blanc (#FFFFFF)
- Empilement cumulatif multi-lignes (2 à 4 lignes) avec maintien des mots prononcés jusqu'à la fin de la scène
- Alternance avec des pulsations rythmiques rapides (1 ligne)
- Lignes hybrides multi-polices alignées sur la même ligne de base (ex: 'you' en SF Pro Bold + 'Think' en Yellowtail Script)
"""

import os
import json
import math
import threading
import subprocess
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from tools.ffmpeg import get_ffmpeg_exe

KINETIC_STYLE_PATH = Path(__file__).resolve().parents[1] / "styles" / "kinetic.json"
_KINETIC_STYLE_CACHE: Optional[Dict[str, Any]] = None
_KINETIC_STYLE_MTIME: Optional[float] = None


def load_kinetic_style(force_reload: bool = False) -> Dict[str, Any]:
    """Charge et met en cache la charte styles/kinetic.json."""
    global _KINETIC_STYLE_CACHE, _KINETIC_STYLE_MTIME
    try:
        mtime = KINETIC_STYLE_PATH.stat().st_mtime
    except OSError:
        mtime = None
    if force_reload or _KINETIC_STYLE_CACHE is None or mtime != _KINETIC_STYLE_MTIME:
        _KINETIC_STYLE_CACHE = json.loads(KINETIC_STYLE_PATH.read_text(encoding="utf-8"))
        _KINETIC_STYLE_MTIME = mtime
    return _KINETIC_STYLE_CACHE


# Polices officielles du style Kinetic Stack (strictement SF Pro Bold + Yellowtail Script, aucun italique)
FONT_KINETIC_SANS_BOLD = "assets/fonts/SF-Pro-Display-Bold.otf"
FONT_KINETIC_SANS_ITALIC = FONT_KINETIC_SANS_BOLD  # Redirigé vers SF Pro Bold (pas d'italique)
FONT_KINETIC_SCRIPT = "assets/fonts/Yellowtail-Regular.ttf"

# Couleurs officielles franches (aucune brillance / zéro glow)
COLOR_PURE_WHITE = (255, 255, 255, 255)
COLOR_NEON_RED = (242, 12, 26, 255)      # #F20C1A
COLOR_WARM_ORANGE = (245, 126, 18, 255)  # #F57E12

# Lexiques sémantiques pour la direction artistique automatique Kinetic Stack
COGNITIVE_EMPHASIS_WORDS = {
    "think", "know", "believe", "feel", "realize", "understand", "remember", "decide", "choose", "focus"
}
IMPERATIVE_BRACKET_WORDS = {
    "control", "master", "protect", "build", "create", "guard", "own", "discipline", "train", "audit"
}
CONNECTOR_SCRIPT_WORDS = {
    "the", "of", "to", "in", "a", "an"
}
HERO_SCRIPT_VERBS = {
    "lead", "leads", "become", "becomes", "create", "creates", "shape", "shapes", "drive", "drives"
}
STOP_WORDS_BASIC = {
    "the", "a", "an", "to", "of", "in", "on", "at", "for", "with", "and", "or", "but",
    "is", "are", "was", "were", "be", "been", "so", "if", "that", "this", "it", "as"
}


def ease_out_cubic(t: float) -> float:
    """Décélération cubique douce (0.0 -> 1.0)."""
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


def validate_kinetic_plan(plan: Dict[str, Any]) -> Dict[str, Any]:
    """Valide la structure et la cohérence temporelle d'un plan Kinetic Stack."""
    if not isinstance(plan, dict) or not isinstance(plan.get("scenes"), list) or not plan["scenes"]:
        raise ValueError("Kinetic plan must contain non-empty scenes")

    previous_end = -1.0
    for idx, scene in enumerate(plan["scenes"]):
        label = f"Scene {idx + 1}"
        s_type = scene.get("type", "kinetic_stack")
        if s_type not in ("kinetic_stack", "kinetic_pulse"):
            raise ValueError(f"{label}: unsupported scene type '{s_type}'")

        start = float(scene.get("start", -1.0))
        end = float(scene.get("end", -1.0))
        if not math.isfinite(start) or not math.isfinite(end) or start < 0 or end <= start:
            raise ValueError(f"{label}: invalid time interval [{start}, {end}]")
        if start < previous_end - 0.001:
            raise ValueError(f"{label}: overlapping scene ({start} < {previous_end})")
        previous_end = end

        lines = scene.get("lines")
        if not lines and isinstance(scene.get("words"), list) and scene["words"]:
            lines = [{"align": "center", "words": [w]} for w in scene["words"]]
            scene["lines"] = lines

        if not isinstance(lines, list) or not lines:
            raise ValueError(f"{label}: missing non-empty 'lines'")

        for l_idx, line in enumerate(lines):
            if not isinstance(line, dict) or not isinstance(line.get("words"), list) or not line["words"]:
                raise ValueError(f"{label} line {l_idx + 1}: missing words")
            for w in line["words"]:
                if not isinstance(w, dict) or not str(w.get("text", "")).strip():
                    raise ValueError(f"{label} line {l_idx + 1}: empty word text")
                w_st = float(w.get("start", -1.0))
                w_en = float(w.get("end", -1.0))
                if not math.isfinite(w_st) or not math.isfinite(w_en) or not (start - 0.001 <= w_st < w_en <= end + 0.001):
                    raise ValueError(f"{label} line {l_idx + 1}: word '{w.get('text')}' [{w_st}, {w_en}] outside scene [{start}, {end}]")

    return plan


class KineticSubtitleRenderer:
    """
    Moteur de rendu vectoriel FreeType pour le style Kinetic Stack :
    - SF Pro Display Bold + Yellowtail Regular uniquement (aucun italique)
    - Zéro brillance (aucun halo / glow)
    """

    def __init__(self, width: int = 1080, height: int = 1920, fps: int = 30, layout_mode: str = "card"):
        self.width = width
        self.height = height
        self.fps = fps
        self.layout_mode = (layout_mode or "card").lower()
        self.is_card = self.layout_mode in [
            "card", "crop_card_1to1", "rounded", "rounded_corners", "card_1to1", "rounded_card_1to1",
            "crop_card_title", "card_title", "crop_card_header", "card_header", "card_with_title", "rounded_card_title"
        ]
        self.font_cache: Dict[Tuple[str, int], ImageFont.FreeTypeFont] = {}
        self.ffmpeg_exe = get_ffmpeg_exe()
        self.root_dir = Path(__file__).resolve().parents[1]

    def _resolve_font_path(self, font_path: str) -> Optional[str]:
        if os.path.exists(font_path):
            return font_path
        alt = self.root_dir / font_path
        if alt.exists():
            return str(alt)
        lower_p = str(font_path).lower()
        if "yellowtail" in lower_p or "script" in lower_p:
            fallbacks = ["Caveat-Bold.ttf", "InstrumentSerif-Italic.ttf", "Inter-Bold.ttf"]
        else:
            fallbacks = ["Roboto-Bold.ttf", "Inter-Bold.ttf", "Helvetica-Bold.ttf", "GoogleSans-Bold.ttf"]
        for fb in fallbacks:
            cand = self.root_dir / "assets" / "fonts" / fb
            if cand.exists():
                return str(cand)
        return None

    def get_font(self, font_path: str, size: float) -> ImageFont.FreeTypeFont:
        size_int = max(10, int(round(size)))
        key = (font_path, size_int)
        if key not in self.font_cache:
            resolved = self._resolve_font_path(font_path)
            if resolved:
                try:
                    self.font_cache[key] = ImageFont.truetype(resolved, size_int)
                except OSError:
                    self.font_cache[key] = ImageFont.load_default()
            else:
                self.font_cache[key] = ImageFont.load_default()
        return self.font_cache[key]

    def measure_text_width(self, font: ImageFont.FreeTypeFont, text: str, letter_spacing: float = 0.0) -> int:
        if not text:
            return 0
        if abs(letter_spacing) < 0.01:
            bbox = font.getbbox(text)
            return max(1, bbox[2] - bbox[0])
        total = 0.0
        for ch in text:
            total += font.getlength(ch) + letter_spacing
        return max(1, int(math.ceil(total - letter_spacing)))

    def draw_text_spaced(
        self,
        draw: ImageDraw.ImageDraw,
        pos: Tuple[int, int],
        text: str,
        font: ImageFont.FreeTypeFont,
        fill: Any,
        letter_spacing: float = 0.0,
        stroke_width: int = 0,
        stroke_fill: Any = None,
    ):
        x, y = pos
        s_fill = stroke_fill if stroke_fill is not None else fill
        if abs(letter_spacing) < 0.01:
            if stroke_width > 0:
                draw.text((x, y), text, font=font, fill=fill, stroke_width=stroke_width, stroke_fill=s_fill)
            else:
                draw.text((x, y), text, font=font, fill=fill)
            return
        for ch in text:
            if stroke_width > 0:
                draw.text((x, y), ch, font=font, fill=fill, stroke_width=stroke_width, stroke_fill=s_fill)
            else:
                draw.text((x, y), ch, font=font, fill=fill)
            x += font.getlength(ch) + letter_spacing

    def _resolve_word_spec(self, w: Dict[str, Any], scale_factor: float = 1.0) -> Dict[str, Any]:
        """
        Résout police, taille, couleur et tracking d'un token.
        Uniquement SF Pro Display Bold ou Yellowtail Regular (jamais d'italique, jamais de brillance/glow).
        """
        raw_text = str(w.get("text", "")).strip()
        font_key = str(w.get("font", "sans_bold")).lower()

        if font_key in ("yellowtail", "script", "brush", "handwritten"):
            f_path = FONT_KINETIC_SCRIPT
            base_size = float(w.get("size", 114.0)) * scale_factor
            tracking_em = float(w.get("tracking_em", 0.0))
            stroke_w = int(w.get("stroke_width", 0))
        else:
            # Strictement SF Pro Display Bold (même si 'sans_italic' est passé dans un ancien plan)
            f_path = FONT_KINETIC_SANS_BOLD
            base_size = float(w.get("size", 82.0)) * scale_factor
            tracking_em = float(w.get("tracking_em", -0.05))
            stroke_w = int(w.get("stroke_width", 0))
            if w.get("uppercase", False):
                raw_text = raw_text.upper()

        color_key = str(w.get("color", "white")).lower().strip()

        if color_key in ("red", "neon_red", "crimson", "#f20c1a"):
            rgb = COLOR_NEON_RED[:3]
            has_shadow = False
        elif color_key in ("orange", "warm_orange", "amber", "#f57e12"):
            rgb = COLOR_WARM_ORANGE[:3]
            has_shadow = False
        elif color_key.startswith("#") and len(color_key) == 7:
            rgb = (int(color_key[1:3], 16), int(color_key[3:5], 16), int(color_key[5:7], 16))
            has_shadow = bool(w.get("shadow", False))
        else:
            rgb = COLOR_PURE_WHITE[:3]
            has_shadow = bool(w.get("shadow", True))

        font_obj = self.get_font(f_path, base_size)
        tracking_px = base_size * tracking_em
        width_px = self.measure_text_width(font_obj, raw_text, tracking_px)
        ascent, descent = font_obj.getmetrics()
        bbox = font_obj.getbbox(raw_text)

        return {
            "raw": w,
            "text": raw_text,
            "font_key": font_key,
            "font_path": f_path,
            "font_obj": font_obj,
            "size": base_size,
            "tracking": tracking_px,
            "width": width_px,
            "ascent": ascent,
            "descent": descent,
            "bbox": bbox,
            "ink_top_rel": bbox[1] - ascent,
            "ink_bottom_rel": bbox[3] - ascent,
            "rgb": rgb,
            "has_shadow": has_shadow,
            "stroke_width": stroke_w,
            "glow_spec": None,  # Zéro brillance
            "is_script": (f_path == FONT_KINETIC_SCRIPT),
        }

    def get_frame_elements(self, plan: Dict[str, Any], t: float) -> List[Tuple]:
        """
        Calcule la liste des éléments visibles à l'instant t (secondes).
        Chaque élément retourné est un tuple :
        (x, y, text, font_path, size, rgba_fill, tracking, has_shadow, stroke_width, glow_spec)
        """
        elements: List[Tuple] = []
        scenes = plan.get("scenes", [])
        is_title_card = self.layout_mode in [
            "crop_card_title", "card_title", "crop_card_header", "card_header", "card_with_title", "rounded_card_title"
        ]
        max_safe_w = 880 if self.is_card else 960
        min_margin_x = 95 if self.is_card else 50
        default_y_center = (1095 if is_title_card else 1085) if self.is_card else 1030

        for scene in scenes:
            s_start = float(scene.get("start", 0.0))
            s_end = float(scene.get("end", 0.0))
            if not (s_start <= t < s_end):
                continue

            raw_lines = scene.get("lines")
            if not raw_lines and scene.get("words"):
                raw_lines = [{"align": "center", "words": [w]} for w in scene["words"]]
            if not raw_lines:
                break

            # 1. Pré-mesure géométrique de toutes les lignes du bloc complet (stabilité totale)
            measured_lines = []
            for l_idx, line in enumerate(raw_lines):
                raw_words = line.get("words", [])
                if not raw_words:
                    continue

                specs = [self._resolve_word_spec(w, 1.0) for w in raw_words]
                avg_size = sum(sp["size"] for sp in specs) / len(specs)
                space_gap = int(round(avg_size * float(line.get("space_em", 0.25))))
                line_w = sum(sp["width"] for sp in specs) + space_gap * max(0, len(specs) - 1)

                # Safety clamp anti-débordement si une ligne est trop large
                if line_w > max_safe_w:
                    scale = max(0.45, (max_safe_w - space_gap * max(0, len(specs) - 1)) / max(1, sum(sp["width"] for sp in specs)))
                    specs = [self._resolve_word_spec(w, scale) for w in raw_words]
                    avg_size = sum(sp["size"] for sp in specs) / len(specs)
                    space_gap = int(round(avg_size * float(line.get("space_em", 0.25))))
                    line_w = sum(sp["width"] for sp in specs) + space_gap * max(0, len(specs) - 1)

                ink_top_rel = min(sp["ink_top_rel"] for sp in specs)
                ink_bottom_rel = max(sp["ink_bottom_rel"] for sp in specs)
                has_script = any(sp["is_script"] for sp in specs)

                measured_lines.append({
                    "line_dict": line,
                    "specs": specs,
                    "space_gap": space_gap,
                    "line_w": line_w,
                    "ink_top_rel": ink_top_rel,
                    "ink_bottom_rel": ink_bottom_rel,
                    "has_script": has_script,
                })

            if not measured_lines:
                break

            # 2. Empilement vertical serré ligne par ligne autour de y_center
            measured_lines[0]["baseline_y"] = 0.0
            for k in range(1, len(measured_lines)):
                prev_l = measured_lines[k - 1]
                curr_l = measured_lines[k]
                prev_ink_bottom = prev_l["baseline_y"] + prev_l["ink_bottom_rel"]

                explicit_gap = curr_l["line_dict"].get("gap_before")
                if explicit_gap is not None:
                    gap_px = float(explicit_gap)
                else:
                    if prev_l["has_script"] or curr_l["has_script"]:
                        gap_px = -14.0
                    else:
                        gap_px = 2.0

                target_ink_top = prev_ink_bottom + gap_px
                curr_l["baseline_y"] = target_ink_top - curr_l["ink_top_rel"]

            stack_top = min(ml["baseline_y"] + ml["ink_top_rel"] for ml in measured_lines)
            stack_bottom = max(ml["baseline_y"] + ml["ink_bottom_rel"] for ml in measured_lines)
            stack_mid = (stack_top + stack_bottom) / 2.0

            y_center = float(scene.get("y_center", default_y_center))
            y_shift = y_center - stack_mid

            # Garde-fou vertical dans la carte 1:1
            if self.is_card:
                card_top = 520 if is_title_card else 460
                min_y = card_top + 45
                max_y = card_top + 955
                if stack_top + y_shift < min_y:
                    y_shift += min_y - (stack_top + y_shift)
                elif stack_bottom + y_shift > max_y:
                    y_shift -= (stack_bottom + y_shift) - max_y

            for ml in measured_lines:
                ml["baseline_y"] += y_shift

            # 3. Alignement horizontal de la colonne d'empilement
            max_line_w = max(ml["line_w"] for ml in measured_lines)
            ref_col_w = min(max_safe_w, max(250, max_line_w))
            col_left = (self.width - ref_col_w) // 2
            col_right = col_left + ref_col_w

            for ml in measured_lines:
                ld = ml["line_dict"]
                align = str(ld.get("align", "center")).lower()
                offset_x = int(ld.get("offset_x", 0))
                lw = ml["line_w"]

                if align == "left":
                    line_x = col_left + offset_x
                elif align == "right":
                    line_x = col_right - lw + offset_x
                else:
                    line_x = (self.width - lw) // 2 + offset_x

                line_x = max(min_margin_x, min(self.width - min_margin_x - lw, line_x))
                cur_x = line_x
                base_y = ml["baseline_y"]

                for sp in ml["specs"]:
                    w_raw = sp["raw"]
                    w_st = float(w_raw.get("start", s_start))
                    w_en = float(w_raw.get("end", s_end))
                    word_x = int(round(cur_x + float(w_raw.get("offset_x", 0))))
                    word_y = int(round(base_y - sp["ascent"] + float(w_raw.get("offset_y", 0))))
                    cur_x += sp["width"] + ml["space_gap"]

                    if w_st <= t < w_en:
                        dt = max(0.0, t - w_st)
                        fade_in_dur = float(w_raw.get("fade_in", 0.15))
                        rise_px = float(w_raw.get("rise_px", 6.0))

                        if fade_in_dur > 0 and dt < fade_in_dur:
                            prog = ease_out_cubic(dt / fade_in_dur)
                            alpha = int(round(85 + 170 * prog))
                            dy = int(round(rise_px * (1.0 - prog)))
                        else:
                            alpha = 255
                            dy = 0

                        fade_out_dur = float(w_raw.get("fade_out_duration", 0.12))
                        if w_raw.get("fade_out", True) and fade_out_dur > 0 and (w_en - t) < fade_out_dur:
                            rem_prog = max(0.0, min(1.0, (w_en - t) / fade_out_dur))
                            alpha = int(round(alpha * rem_prog))

                        alpha = max(0, min(255, alpha))
                        if alpha > 0:
                            rgba_fill = (sp["rgb"][0], sp["rgb"][1], sp["rgb"][2], alpha)
                            elements.append((
                                word_x,
                                word_y + dy,
                                sp["text"],
                                sp["font_path"],
                                sp["size"],
                                rgba_fill,
                                sp["tracking"],
                                sp["has_shadow"],
                                sp["stroke_width"],
                                None,  # Aucune brillance (zéro glow)
                            ))

            break

        return elements

    def render_elements(
        self,
        elements: List[Tuple],
        shadow_blur: int = 5,
        shadow_alpha: float = 0.72,
    ) -> Image.Image:
        """
        Rend une liste d'éléments Kinetic Stack sur un calque RGBA :
        1. Calque d'ombre portée douce uniquement sous les mots blancs
        2. Calque vectoriel net des glyphes au premier plan (zéro brillance / zéro glow)
        """
        img = Image.new("RGBA", (self.width, self.height), (0, 0, 0, 0))
        if not elements:
            return img

        shadow_mask = Image.new("L", (self.width, self.height), 0)
        s_draw = ImageDraw.Draw(shadow_mask)
        has_any_shadow = False

        text_layer = Image.new("RGBA", (self.width, self.height), (0, 0, 0, 0))
        t_draw = ImageDraw.Draw(text_layer)

        for item in elements:
            ex, ey, etxt, font_path, size, efill, espacing, has_shadow, stroke_w = item[:9]
            v_font = self.get_font(font_path, size)
            word_alpha = efill[3]
            alpha_ratio = word_alpha / 255.0

            if has_shadow and word_alpha > 0:
                has_any_shadow = True
                s_val = max(1, int(round(255 * alpha_ratio)))
                self.draw_text_spaced(s_draw, (ex, ey + 3), etxt, v_font, s_val, espacing, stroke_width=stroke_w)

            self.draw_text_spaced(t_draw, (ex, ey), etxt, v_font, efill, espacing, stroke_width=stroke_w)

        if has_any_shadow:
            blurred_s = shadow_mask.filter(ImageFilter.GaussianBlur(shadow_blur))
            s_layer = Image.new("RGBA", (self.width, self.height), (0, 0, 0, 0))
            s_layer.putalpha(blurred_s.point(lambda p: int(p * shadow_alpha)))
            img = Image.alpha_composite(img, s_layer)

        img = Image.alpha_composite(img, text_layer)

        if self.is_card:
            from PIL import ImageChops
            safe = Image.new("L", (self.width, self.height), 0)
            is_title_card = self.layout_mode in [
                "crop_card_title", "card_title", "crop_card_header", "card_header", "card_with_title", "rounded_card_title"
            ]
            card_top = 520 if is_title_card else 460
            ImageDraw.Draw(safe).rectangle((60, card_top + 16, 1020, card_top + 984), fill=255)
            img.putalpha(ImageChops.multiply(img.getchannel("A"), safe))

        return img

    def render_overlay(
        self,
        input_video: str,
        output_video: str,
        plan: Dict[str, Any],
        start: float = 0.0,
        duration: Optional[float] = None,
        reframe: bool = False,
        excluded_intervals=(),
        preferred_encoder: str = "auto",
    ) -> bool:
        """
        Rend le flux RGBA Kinetic Stack directement vers FFmpeg via stdin rawvideo (zéro PNG sur disque).
        """
        from tools.ffmpeg import get_optimal_encoder, get_video_metadata

        validate_kinetic_plan(plan)

        if duration is None:
            scenes = plan.get("scenes", [])
            duration = max((float(s.get("end", 0.0)) for s in scenes), default=15.0)

        if duration <= 0 or not math.isfinite(duration) or start < 0:
            raise ValueError("Expected positive duration and non-negative start")

        total_frames = math.ceil(duration * self.fps)
        os.makedirs(os.path.dirname(os.path.abspath(output_video)), exist_ok=True)

        filter_complex = "[0:v]setpts=PTS-STARTPTS[base];[base][1:v]overlay=0:0:shortest=1,format=yuv420p[v_out]"

        cmd = [
            self.ffmpeg_exe, "-y",
            "-ss", f"{start:.3f}", "-t", f"{duration:.3f}", "-i", input_video,
            "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{self.width}x{self.height}", "-r", str(self.fps), "-i", "pipe:0",
            "-filter_complex", filter_complex,
            "-map", "[v_out]",
            "-map", "0:a?",
            "-c:v", "libx264", "-preset", "fast", "-crf", "18",
            "-c:a", "aac", "-b:a", "192k",
            output_video,
        ]

        try:
            if reframe:
                from tools.reframer import get_smart_reframing_filter
                metadata = get_video_metadata(input_video)
                graph, strategy = get_smart_reframing_filter(
                    input_video, start, start + duration,
                    metadata["width"], metadata["height"],
                    mode=self.layout_mode, duo_mode="speaker"
                )
                graph = "[0:v]setpts=PTS-STARTPTS[source];" + graph.replace("[0:v]", "[source]").replace("[v]", "[framed]")
                graph_index = cmd.index("-filter_complex") + 1
                cmd[graph_index] = graph + ";" + cmd[graph_index].replace("[0:v]", "[framed]")
                print(f"[Kinetic Renderer] Cadrage: {strategy}", flush=True)

            encoder, flags = get_optimal_encoder(preferred_encoder)
            video_flag_index = cmd.index("-c:v")
            cmd[video_flag_index:video_flag_index + 6] = ["-c:v", encoder] + flags
            cmd[-1:-1] = ["-t", f"{duration:.3f}", "-r", str(self.fps), "-movflags", "+faststart"]
            if get_video_metadata(input_video).get("has_audio"):
                cmd[-1:-1] = ["-af", "asetpts=PTS-STARTPTS"]

            def _stream_frames(command_list: List[str]) -> Tuple[int, str]:
                stderr_lines: List[str] = []

                def _drain(pipe):
                    try:
                        for line in iter(pipe.readline, b""):
                            stderr_lines.append(line.decode("utf-8", errors="ignore"))
                    except Exception:
                        pass

                proc = subprocess.Popen(
                    command_list,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                )
                t_err = threading.Thread(target=_drain, args=(proc.stderr,), daemon=True)
                t_err.start()

                raw_cache: Dict[Tuple, bytes] = {}
                empty_bytes = Image.new("RGBA", (self.width, self.height), (0, 0, 0, 0)).tobytes()

                try:
                    for i in range(total_frames):
                        t = i / self.fps
                        elements = (
                            [] if any(left <= t < right for left, right in excluded_intervals)
                            else self.get_frame_elements(plan, t)
                        )
                        if not elements:
                            raw_bytes = empty_bytes
                        else:
                            key = tuple(elements)
                            if key in raw_cache:
                                raw_bytes = raw_cache[key]
                            else:
                                frame_img = self.render_elements(elements)
                                raw_bytes = frame_img.tobytes()
                                if len(raw_cache) < 48:
                                    raw_cache[key] = raw_bytes
                        proc.stdin.write(raw_bytes)
                    proc.stdin.close()
                except (BrokenPipeError, OSError):
                    pass
                finally:
                    proc.wait()
                    t_err.join(timeout=2.0)
                    try:
                        proc.stderr.close()
                    except Exception:
                        pass

                return proc.returncode, "".join(stderr_lines)

            print(f"[Kinetic Renderer] Streaming mémoire direct ({total_frames} frames vectorielles vers FFmpeg)...", flush=True)
            returncode, err = _stream_frames(cmd)
            if returncode != 0 and encoder != "libx264":
                fallback_cmd = list(cmd)
                v_idx = fallback_cmd.index("-c:v")
                fallback_cmd[v_idx:v_idx + 2 + len(flags)] = ["-c:v", "libx264", "-preset", "fast", "-crf", "18"]
                returncode, err = _stream_frames(fallback_cmd)

            if returncode != 0:
                print(f"[Kinetic Renderer Error] FFmpeg code {returncode} : {err[-400:]}", flush=True)
                return False

            print(f"[Kinetic Renderer] Export réussi : {output_video}", flush=True)
            return True
        except Exception as e:
            print(f"[Kinetic Renderer Exception] Erreur : {e}", flush=True)
            return False


class KineticPlanner:
    """
    Planificateur automatique et sémantique pour le style Kinetic Stack :
    - Utilise exclusivement SF Pro Display Bold ('sans_bold') et Yellowtail Regular ('yellowtail')
    - Zéro italique, zéro brillance (glow=False)
    """

    def __init__(self, api_key: Optional[str] = None, use_api: bool = False):
        self.api_key = api_key if use_api else None

    @staticmethod
    def _clean_token(word_str: str) -> str:
        return word_str.strip().strip("><.,!?:;\"'—-()[]{}").lower()

    @staticmethod
    def _sanitize_words(words: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        sanitized = []
        for w in words:
            w_copy = dict(w)
            w_text = str(w_copy.get("word") or w_copy.get("text") or "").strip().lstrip(">").lstrip("<").strip()
            if not w_text:
                continue
            w_st = round(float(w_copy["start"]), 3)
            w_en = round(float(w_copy["end"]), 3)
            if w_en <= w_st:
                w_en = round(w_st + 0.12, 3)
            w_copy["word"] = w_text
            w_copy["start"] = w_st
            w_copy["end"] = w_en
            sanitized.append(w_copy)

        for idx in range(len(sanitized) - 1):
            if sanitized[idx]["end"] > sanitized[idx + 1]["start"]:
                sanitized[idx]["end"] = max(sanitized[idx]["start"] + 0.04, sanitized[idx + 1]["start"])
        return sanitized

    def _build_stack_scene(
        self,
        chunk: List[Dict[str, Any]],
        accent_color: str,
        stack_idx: int,
    ) -> Dict[str, Any]:
        """
        Construit une scène 'kinetic_stack' de 2 à 4 lignes à partir d'un groupe de 2 à 6 mots.
        Tous les mots restent affichés jusqu'à s_end (empilement cumulatif), sans brillance ni italique.
        """
        s_start = chunk[0]["start"]
        s_end = chunk[-1]["end"]
        m = len(chunk)

        grouped_rows: List[List[Dict[str, Any]]] = []
        idx = 0
        while idx < m:
            remaining_words = m - idx
            remaining_rows_budget = 4 - len(grouped_rows)
            w_curr = chunk[idx]
            c_curr = self._clean_token(w_curr["word"])

            if remaining_words > remaining_rows_budget and idx + 1 < m:
                grouped_rows.append([chunk[idx], chunk[idx + 1]])
                idx += 2
            elif (
                m >= 4
                and len(grouped_rows) < 3
                and idx + 1 < m
                and c_curr in ("are", "you", "your", "in", "if", "can", "to")
                and len(w_curr["word"]) <= 4
                and (m - idx) >= 2
                and len(grouped_rows) >= 1
            ):
                grouped_rows.append([chunk[idx], chunk[idx + 1]])
                idx += 2
            else:
                grouped_rows.append([chunk[idx]])
                idx += 1

        num_lines = len(grouped_rows)
        lines_out: List[Dict[str, Any]] = []
        used_script_in_scene = False

        mid_script_row = -1
        if num_lines >= 3:
            for r_i in range(1, num_lines - 1):
                if len(grouped_rows[r_i]) == 1:
                    tok = self._clean_token(grouped_rows[r_i][0]["word"])
                    if tok in CONNECTOR_SCRIPT_WORDS or tok in HERO_SCRIPT_VERBS:
                        mid_script_row = r_i
                        break

        first_clean = self._clean_token(grouped_rows[0][0]["word"])
        is_imperative_start = (
            len(grouped_rows[0]) == 1
            and first_clean in IMPERATIVE_BRACKET_WORDS
            and stack_idx >= 3
        )

        align_patterns = {
            2: [("left", -10), ("right", 14)],
            3: [("left", -12), ("center", 16), ("left", 4)] if mid_script_row == 1 else [("left", -8), ("left", 6), ("right", 12)],
            4: [("left", -10), ("left", 4), ("left", 16), ("center", 12)],
        }
        pattern = align_patterns.get(num_lines, [("center", 0)] * num_lines)

        for r_i, row_words in enumerate(grouped_rows):
            align, off_x = pattern[min(r_i, len(pattern) - 1)]
            line_tokens = []

            for w_i, w_obj in enumerate(row_words):
                raw_txt = w_obj["word"].strip()
                clean_w = self._clean_token(raw_txt)
                font_choice = "sans_bold"
                color_choice = "white"
                size_choice = 82

                # Cas 1 : Verbe impératif d'ouverture entre crochets [Control] en SF Pro Bold orange
                if r_i == 0 and w_i == 0 and is_imperative_start:
                    raw_txt = f"[{raw_txt.strip('[]').capitalize()}]"
                    font_choice = "sans_bold"
                    color_choice = "orange"
                    size_choice = 84
                    used_script_in_scene = True

                # Cas 2 : Connecteur ou verbe central en Yellowtail Script
                elif r_i == mid_script_row and len(row_words) == 1:
                    font_choice = "yellowtail"
                    color_choice = accent_color
                    size_choice = 165 if clean_w in HERO_SCRIPT_VERBS else 90
                    used_script_in_scene = True

                # Cas 3 : Ligne hybride avec mot cognitif (ex: "you Think")
                elif len(row_words) == 2 and w_i == 1 and clean_w in COGNITIVE_EMPHASIS_WORDS:
                    raw_txt = raw_txt.capitalize()
                    font_choice = "yellowtail"
                    color_choice = accent_color
                    size_choice = 116
                    used_script_in_scene = True

                # Cas 4 : Mot cognitif seul sur sa ligne -> SF Pro Bold (pas d'italique) ou Yellowtail Script
                elif len(row_words) == 1 and clean_w in COGNITIVE_EMPHASIS_WORDS and r_i < num_lines - 1:
                    font_choice = "sans_bold"
                    color_choice = "white"
                    size_choice = 86
                    off_x = max(off_x, 22)

                # Cas 5 : Dernier mot de l'empilement (Climax / Payoff de la pile)
                elif r_i == num_lines - 1 and w_i == len(row_words) - 1 and not used_script_in_scene:
                    if clean_w not in STOP_WORDS_BASIC or raw_txt.endswith((".", "?", "!")):
                        font_choice = "yellowtail" if not raw_txt.endswith("?") else "sans_bold"
                        color_choice = accent_color
                        size_choice = 120 if font_choice == "yellowtail" else 82
                        used_script_in_scene = True

                if font_choice == "sans_bold" and color_choice == "white":
                    if clean_w in STOP_WORDS_BASIC and len(clean_w) <= 3:
                        size_choice = 70
                    elif len(clean_w) >= 9:
                        size_choice = 68
                    elif r_i == num_lines - 1 and len(row_words) == 1:
                        size_choice = 88
                    else:
                        size_choice = 82

                line_tokens.append({
                    "text": raw_txt,
                    "start": w_obj["start"],
                    "end": s_end,
                    "font": font_choice,
                    "color": color_choice,
                    "size": size_choice,
                    "glow": False,
                })

            has_script_here = any(t["font"] == "yellowtail" for t in line_tokens)
            has_script_prev = (r_i > 0 and any(t["font"] == "yellowtail" for t in lines_out[-1]["words"]))
            gap_before = -14 if (has_script_here or has_script_prev) else 2
            lines_out.append({
                "align": align,
                "offset_x": off_x,
                "gap_before": 0 if r_i == 0 else gap_before,
                "words": line_tokens,
            })

        # Garantir qu'au moins un mot-clé de chaque empilement reçoit l'accent Yellowtail Script (sans brillance)
        if not used_script_in_scene and lines_out:
            best_pos = None
            best_len = -1
            for r_i, l_obj in enumerate(lines_out):
                for w_i, tok_obj in enumerate(l_obj["words"]):
                    c_tok = self._clean_token(tok_obj["text"])
                    if c_tok not in STOP_WORDS_BASIC:
                        score = len(c_tok) + (3 if r_i == len(lines_out) - 1 else 0)
                        if score > best_len:
                            best_len = score
                            best_pos = (r_i, w_i)
            if best_pos is None:
                best_pos = (len(lines_out) - 1, len(lines_out[-1]["words"]) - 1)
            br, bw = best_pos
            target_tok = lines_out[br]["words"][bw]
            target_tok["font"] = "yellowtail"
            target_tok["color"] = accent_color
            target_tok["size"] = 116
            target_tok["glow"] = False
            if br > 0:
                lines_out[br]["gap_before"] = -14
            if br + 1 < len(lines_out):
                lines_out[br + 1]["gap_before"] = -14

        return {
            "type": "kinetic_stack",
            "start": s_start,
            "end": s_end,
            "y_center": 1085,
            "lines": lines_out,
        }

    def plan_from_words_deterministic(self, words: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Génère un plan Kinetic Stack complet et déterministe à partir des mots Whisper.
        """
        clean_words = self._sanitize_words(words)
        if not clean_words:
            return {"scenes": []}

        scenes: List[Dict[str, Any]] = []
        n = len(clean_words)
        i = 0
        stack_idx = 0

        while i < n:
            w_curr = clean_words[i]
            txt_curr = w_curr["word"]
            gap_after = (clean_words[i + 1]["start"] - w_curr["end"]) if (i + 1 < n) else 1.0

            if (txt_curr.endswith((".", "!", "?", ",")) or gap_after >= 0.28) and stack_idx > 0 and (i == n - 1 or stack_idx % 3 == 2):
                scenes.append({
                    "type": "kinetic_pulse",
                    "start": w_curr["start"],
                    "end": w_curr["end"],
                    "y_center": 1065,
                    "lines": [{
                        "align": "center",
                        "offset_x": 0,
                        "words": [{
                            "text": txt_curr,
                            "start": w_curr["start"],
                            "end": w_curr["end"],
                            "font": "sans_bold",
                            "color": "white",
                            "size": 82,
                            "glow": False,
                        }]
                    }]
                })
                i += 1
                stack_idx += 1
                continue

            chunk = [w_curr]
            j = i + 1
            while j < n and len(chunk) < 4:
                prev_w = clean_words[j - 1]
                curr_w = clean_words[j]
                pause = curr_w["start"] - prev_w["end"]

                if prev_w["word"].endswith((".", "?", "!", ";", ":")):
                    break
                if prev_w["word"].endswith(",") and (i > 0 or len(chunk) >= 3):
                    break
                if pause >= 0.24 and len(chunk) >= 2:
                    break

                chunk.append(curr_w)
                j += 1

            if j < n and len(chunk) == 4 and clean_words[j]["word"].endswith((".", "?", "!")) and (clean_words[j]["start"] - chunk[-1]["end"]) < 0.20:
                chunk.append(clean_words[j])
                j += 1

            accent = "red" if (stack_idx % 2 == 0) else "orange"
            if len(chunk) == 1:
                w0 = chunk[0]
                scenes.append({
                    "type": "kinetic_pulse",
                    "start": w0["start"],
                    "end": w0["end"],
                    "y_center": 1065,
                    "lines": [{
                        "align": "center",
                        "offset_x": 0,
                        "words": [{
                            "text": w0["word"],
                            "start": w0["start"],
                            "end": w0["end"],
                            "font": "sans_bold",
                            "color": "white",
                            "size": 82,
                            "glow": False,
                        }]
                    }]
                })
            else:
                scenes.append(self._build_stack_scene(chunk, accent_color=accent, stack_idx=stack_idx))

            i = j
            stack_idx += 1

        # Prolonger le maintien visuel (post-stack hold) de chaque scène dans la pause suivante (jusqu'à +0.55s)
        for s_idx, sc in enumerate(scenes):
            raw_end = float(sc["end"])
            if s_idx + 1 < len(scenes):
                next_start = float(scenes[s_idx + 1]["start"])
                avail_gap = next_start - raw_end
                if avail_gap > 0.05:
                    hold_end = round(min(raw_end + 0.55, next_start - 0.03), 3)
                else:
                    hold_end = raw_end
            else:
                hold_end = round(raw_end + 0.35, 3)

            if hold_end > raw_end:
                sc["end"] = hold_end
                for l_obj in sc.get("lines", []):
                    for w_obj in l_obj.get("words", []):
                        if abs(float(w_obj["end"]) - raw_end) < 0.02:
                            w_obj["end"] = hold_end

        return validate_kinetic_plan({
            "style": "kinetic_stack",
            "scenes": scenes,
        })

    def plan_from_words(self, words: List[Dict[str, Any]]) -> Dict[str, Any]:
        """Point d'entrée unifié de planification Kinetic Stack."""
        return self.plan_from_words_deterministic(words)


def render_kinetic_clip(
    input_video: str,
    output_video: str,
    words: Optional[List[Dict[str, Any]]] = None,
    plan: Optional[Dict[str, Any]] = None,
    start: float = 0.0,
    duration: Optional[float] = None,
    save_plan_path: Optional[str] = None,
    layout_mode: str = "card",
    reframe: bool = True,
) -> bool:
    """
    Fonction tout-en-un pour générer un clip vidéo avec le style Kinetic Stack.
    """
    if plan is None:
        if words is None:
            from tools.transcriber import transcribe_audio
            print(f"[Kinetic Clip] Transcription Whisper de {input_video}...")
            transcribe_result = transcribe_audio(input_video, gemini_refine=False)
            words = transcribe_result.get("words", [])
            if not words and "segments" in transcribe_result:
                for seg in transcribe_result["segments"]:
                    for w in seg.get("words", []):
                        words.append(w)

        clip_end = start + duration if duration is not None else float("inf")
        rel_words = [
            {
                **w,
                "start": max(0.0, float(w["start"]) - start),
                "end": min(clip_end, float(w["end"])) - start,
            }
            for w in words
            if float(w["start"]) >= start and float(w["start"]) < clip_end and float(w["end"]) > start
        ]
        planner = KineticPlanner()
        plan = planner.plan_from_words(rel_words)

        if save_plan_path:
            os.makedirs(os.path.dirname(os.path.abspath(save_plan_path)), exist_ok=True)
            with open(save_plan_path, "w", encoding="utf-8") as f:
                json.dump(plan, f, indent=2, ensure_ascii=False)
            print(f"[Kinetic Clip] Plan sauvegardé dans {save_plan_path}")

    from tools.ffmpeg import get_video_metadata
    meta = get_video_metadata(input_video)
    renderer = KineticSubtitleRenderer(layout_mode=layout_mode, fps=meta.get("fps") or 30)
    return renderer.render_overlay(
        input_video=input_video,
        output_video=output_video,
        plan=plan,
        start=start,
        duration=duration,
        reframe=reframe,
    )
