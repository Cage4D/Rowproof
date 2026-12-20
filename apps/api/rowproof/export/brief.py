"""Build the desk copy from a fresh, independently replayed analysis."""

from __future__ import annotations

import io
import json
from pathlib import Path
from threading import Lock
from xml.sax.saxutils import escape

import reportlab
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table

from ..engine.checks import Analysis, analyze
from ..errors import unsupported
from ..schemas import Plan, ScenarioSpec
from .bundle import Bundle
from .templates import scenario_text

INK, BLUE, TEAL, MUTED = "#101b36", "#294bcc", "#116466", "#475670"
FONTS = Path(reportlab.__file__).parent / "fonts"
# ReportLab's dynamic font subsets have per-document state.
_RENDER = Lock()
for weight, file in (("Desk", "Vera.ttf"), ("DeskBold", "VeraBd.ttf")):
    pdfmetrics.registerFont(TTFont(weight, str(FONTS / file)))


def _text(text: str, size: float = 10, color: str = INK, *, bold: bool = False, after: int = 0) -> Paragraph:
    face = "DeskBold" if bold else "Desk"
    if any(ord(c) not in pdfmetrics.getFont(face).face.charWidths for c in text):
        raise unsupported("The PDF font cannot display a character in this table. Save the full Unicode evidence ZIP instead.",
                          "pdf_character")
    style = ParagraphStyle("desk", fontName=face, fontSize=size, leading=size * 1.38,
                           textColor=HexColor(color), spaceAfter=after, splitLongWords=True)
    return Paragraph(escape(text), style)


def render(bundle: Bundle, selected: Analysis) -> bytes:
    """The checked sentence belongs to the original scope, even after exploring a different floor or exclusion."""
    top = json.loads(bundle.files["manifest.json"])
    scenario = json.loads(bundle.files["scenario.json"])
    spec = ScenarioSpec.model_validate(scenario["spec"])
    original = analyze(selected.dataset, Plan.model_validate_json(bundle.files["plan.json"])) if spec.kind != "observed" else selected
    clauses = json.loads(bundle.files["clauses.json"])["clauses"]
    m, plan = original.manifest, original.plan
    a, b = (m.group.by_value(g).label for g in (plan.group_a, plan.group_b))
    verdict = original.verdict()
    data_id, copy_id = top["analysis_digest"][:16], top["editorial_digest"][:16]
    output = io.BytesIO()
    width, height = A4
    doc = SimpleDocTemplate(output, pagesize=A4, leftMargin=36, rightMargin=36, topMargin=66, bottomMargin=64,
                            author="Rowproof", title="Editorial review", creator="Rowproof")
    usable = doc.width - 12

    def frame(c, _doc):
        c.saveState()
        # Vector version of the workspace mark.
        c.saveState()
        c.setFillColor(HexColor(INK))
        c.translate(42, height - 29)
        c.scale(.52, -.52)
        mark = c.beginPath()
        mark.moveTo(0, 33)
        mark.lineTo(4, 18)
        mark.curveTo(4.7, 15.4, 7, 14, 10.5, 14)
        mark.lineTo(24.5, 14)
        mark.curveTo(29, 14, 30.4, 9, 25.8, 9)
        mark.lineTo(5.8, 9)
        mark.curveTo(7.5, 3.2, 11, 1, 17.2, 1)
        mark.lineTo(30.5, 1)
        mark.curveTo(44.5, 1, 41, 18.6, 28.8, 21)
        mark.lineTo(37.8, 33)
        mark.lineTo(29.7, 33)
        mark.curveTo(26.6, 33, 24.7, 31.9, 23.1, 29.7)
        mark.lineTo(17.8, 22)
        mark.lineTo(13.2, 22)
        mark.lineTo(11.8, 27.2)
        mark.curveTo(10.6, 31.7, 6.8, 33, 2.7, 33)
        mark.close()
        c.drawPath(mark, stroke=0, fill=1)
        c.restoreState()
        c.setFont("DeskBold", 15)
        c.setFillColor(HexColor(INK))
        c.drawString(68, height - 45, "Rowproof")
        c.setFont("DeskBold", 8)
        c.setFillColor(HexColor(MUTED))
        c.drawRightString(width - 42, height - 43, "EDITORIAL REVIEW    /    " + str(c.getPageNumber()).zfill(2))
        c.setStrokeColor(HexColor("#dbe2ef"))
        for y in [height - 58, 55]:
            c.line(42, y, width - 42, y)
        c.setFont("Desk", 7.5)
        selection = top["computation_digest"][:16]
        c.drawString(42, 37, f"Selection  {selection}     Analysis  {data_id}     Wording  {copy_id}")
        c.setFillColor(HexColor(BLUE))
        c.drawRightString(width - 42, 37, "userowproof.xyz/verify")
        c.linkURL("https://userowproof.xyz/verify", (width - 145, 33, width - 42, 48), relative=0)
        c.restoreState()

    with _RENDER:
        story = [_text("ORIGINAL COMPARISON", 8, MUTED, bold=True, after=4),
                 _text(verdict["normalized_claim"], 14, bold=True, after=6),
                 _text(" ".join(filter(None, [verdict["headline"], verdict["qualification"] or verdict["claim"]["reason"]])),
                       10, MUTED, after=12)]
        copy = [_text("CHECKED WORDING   /   ORIGINAL SELECTION", 8, TEAL, bold=True, after=5),
                _text(" ".join(c["text"] for c in clauses), 13, TEAL, bold=True)]
        highlight = Table([[copy]], colWidths=[usable], style=[
            ("BACKGROUND", (0, 0), (-1, -1), HexColor("#e0f5f3")),
            ("LEFTPADDING", (0, 0), (0, 0), 14), ("RIGHTPADDING", (0, 0), (0, 0), 14),
            ("TOPPADDING", (0, 0), (0, 0), 12), ("BOTTOMPADDING", (0, 0), (0, 0), 12)])
        story.extend([highlight, Spacer(1, 16), _text(original.metric.label.capitalize(), 12, bold=True, after=4)])
        is_rate = original.metric.kind == "rate"

        def pair(key):
            def measure(side):
                base = f"{key}.{side}."
                value = original.facts[base + original.leaf].display
                if is_rate:
                    value += f"   ({original.facts[base + 'events'].display} / {original.facts[base + 'eligible'].display})"
                return value
            return [measure("a"), measure("b"), original.facts[key + ".gap"].display]

        data = [[_text(x, 8, MUTED, bold=True) for x in (m.stratum.noun.capitalize(), a, b, "Gap")],
                [_text(x, 9, BLUE, bold=True) for x in ["Overall", *pair("observed")]]]
        for group in original.scope_strata:
            key = f"{original.by}.{group.key}"
            if key + ".gap" in original.facts:
                data.append([_text(x, 8.5) for x in [group.label, *pair(key)]])
            elif len(original.scope_strata) > 1:
                data.append([_text(group.label, 8.5), _text("Incomplete comparison", 8.5, MUTED), "", ""])
        table = Table(data, colWidths=[usable * r for r in (.22, .31, .31, .16)], repeatRows=1, style=[
            ("BACKGROUND", (0, 0), (-1, 0), HexColor("#f0f4fc")),
            ("LINEBELOW", (0, 0), (-1, -1), .5, HexColor("#dbe2ef")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)])
        note = f"Gap = {a} minus {b}."
        if is_rate:
            note += f"  Counts show {original.metric.numerator} / {original.metric.denominator}.  pp = percentage points."
        story.extend([table, Spacer(1, 6), _text(note, 8, MUTED, after=12)])
        if spec.kind != "observed":
            view = scenario["view"]
            detail = scenario_text(selected.dataset, spec)
            if view == "bounds" and selected.bounds:
                detail += f" Gap range from {selected.facts['bounds.lower.gap'].display} to {selected.facts['bounds.upper.gap'].display}."
            elif view + ".gap" in selected.facts:
                detail += f" Gap under this assumption is {selected.facts[view + '.gap'].display}."
            story += [_text("SEPARATE SCENARIO", 8, BLUE, bold=True, after=3), _text(detail, 10, after=12)]
        for notice in dict.fromkeys(n for r in original.results.values() for n in r.notices):
            story.append(_text(notice, 9, "#804508", after=5))
        origin = {"user_supplied": "User-supplied counts. Check the original source.", "synthetic": "Synthetic example."}.get(m.origin, m.publisher)
        story += [_text("SOURCE AND LIMITS", 8, MUTED, bold=True, after=4),
                  _text(f"{m.title} · {m.source_period}", 9, bold=True, after=3),
                  _text(origin + "  ·  " + " · ".join(s.label for s in m.sources[:1]), 9, MUTED, after=4)]
        if m.origin == "bundled" and m.sources and m.sources[0].url:
            story.append(_text(m.sources[0].url, 8, BLUE, after=4))
        if m.imported:
            story.append(_text(f"Sheet {m.imported['sheet'] or 'CSV/TSV'} · Header row {m.imported['header_row']}. "
                               "See the ZIP for column mapping and exclusions.", 8, MUTED, after=4))
        story.append(_text("Descriptive results only. A match confirms consistency with the included counts. Check the source, "
                            "assumptions and caveats in the evidence ZIP before publishing.", 8.5, MUTED))
        doc.build(story, onFirstPage=frame, onLaterPages=frame)
    return output.getvalue()
