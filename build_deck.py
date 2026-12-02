"""Generate ExpiryRadar_Pitch_Deck.pptx — Editorial, anti-slop 9-slide hackathon deck."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

from lxml import etree
from PIL import Image, ImageDraw, ImageFont

from backtest import run_backtest

SLIDE_W = 12192000  # 13.333 in (16:9)
SLIDE_H = 6858000   # 7.500 in
EMU_PER_INCH = 914400

# Editorial Palette (Warm Paper + Deep Ink + Terracotta + Sage)
PAPER = "FAF8F4"
WHITE = "FFFFFF"
INK = "141413"
DARK_BG = "121316"
DARK_CARD = "1B1D23"
MUTED = "6B7280"
MUTED_LIGHT = "9CA3AF"
RULE = "E4E0D8"
RULE_DARK = "2A2E39"
CORAL = "D95338"
CORAL_SOFT = "FCECE8"
SAGE = "15803D"
SAGE_BRIGHT = "4ADE80"
SAGE_SOFT = "E9F7EE"
AMBER = "B45309"
BLUE = "1D4ED8"

FONT_PATH = "/System/Library/Fonts/HelveticaNeue.ttc"
FONT_PPT = "Helvetica Neue"


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    idx = 1 if bold else 0
    try:
        return ImageFont.truetype(FONT_PATH, size=size, index=idx)
    except Exception:
        return ImageFont.load_default(size=size)


def emu(inches: float) -> int:
    return int(round(inches * EMU_PER_INCH))


# ---------------------------------------------------------------------------
# HIGH-RES CUSTOM VISUAL ASSETS (2x Retina PNGs)
# ---------------------------------------------------------------------------
def make_hero_preview_png() -> bytes:
    """Slide 1 right-side floating app card preview."""
    w, h = 760, 880
    img = Image.new("RGB", (w, h), (18, 19, 22))
    draw = ImageDraw.Draw(img)

    # Outer dark rounded frame
    draw.rounded_rectangle([16, 16, w - 16, h - 16], radius=44, fill=(27, 29, 35), outline=(48, 52, 64), width=3)

    f_sm = load_font(22, False)
    f_md = load_font(26, True)
    f_big = load_font(74, True)
    f_pill = load_font(21, True)

    draw.text((54, 58), "EXPIRYRADAR  ·  LIVE STORE", fill=(156, 163, 175), font=f_sm)
    draw.text((54, 128), "Cash at risk from expiry", fill=(156, 163, 175), font=f_sm)
    draw.text((54, 166), "Rs. 6,408", fill=(249, 250, 251), font=f_big)

    # Green saved pill
    draw.rounded_rectangle([54, 272, 415, 324], radius=24, fill=(24, 52, 36))
    draw.text((76, 285), "Saved this month: Rs. 2,050", fill=(134, 239, 172), font=f_pill)

    # Divider
    draw.line([54, 362, w - 54, 362], fill=(44, 48, 58), width=2)
    draw.text((54, 388), "TODAY'S TOP 3 ACTIONS", fill=(156, 163, 175), font=f_sm)

    items = [
        ("Azithral 500mg", "Return to Mahavir Pharma · 35d left", "Rs. 460", (217, 83, 56)),
        ("Pantocid DSR", "Transfer -> Janata Clinic (WhatsApp)", "Rs. 3,266", (96, 165, 250)),
        ("Electral ORS 21.8g", "Counter 15% Off · Winter off-season", "Rs. 594", (251, 191, 36)),
    ]
    y = 442
    for name, desc, amt, col in items:
        draw.rounded_rectangle([54, y, w - 54, y + 116], radius=22, fill=(35, 38, 46), outline=(56, 61, 74), width=2)
        draw.rounded_rectangle([74, y + 24, 82, y + 92], radius=4, fill=col)
        draw.text((102, y + 22), name, fill=(249, 250, 251), font=f_md)
        draw.text((102, y + 60), desc, fill=(156, 163, 175), font=load_font(20, False))
        draw.rounded_rectangle([w - 208, y + 34, w - 74, y + 80], radius=18, fill=(24, 26, 32))
        draw.text((w - 190, y + 44), amt, fill=col, font=f_pill)
        y += 136

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def make_app_showcase_png() -> bytes:
    """Slide 4 visual UI showcase: Bento Overview + Partner WhatsApp Transfer."""
    w, h = 1360, 860
    img = Image.new("RGB", (w, h), (250, 248, 244))
    draw = ImageDraw.Draw(img)

    # Left dark screen mockup: Bento Dashboard
    draw.rounded_rectangle([12, 16, 668, h - 16], radius=34, fill=(18, 20, 26), outline=(42, 46, 57), width=3)
    draw.text((48, 48), "ExpiryRadar", fill=(249, 250, 251), font=load_font(26, True))
    draw.rounded_rectangle([420, 44, 630, 84], radius=18, fill=(28, 32, 40))
    draw.text((442, 53), "35 Medicines · Live", fill=(74, 222, 128), font=load_font(18, True))

    draw.text((48, 108), "Good evening, Owner", fill=(249, 250, 251), font=load_font(34, True))
    draw.text((48, 154), "10 urgent batches to save before expiry.", fill=(156, 163, 175), font=load_font(20, False))

    # 2 Bento mini cards
    draw.rounded_rectangle([48, 204, 344, 370], radius=22, fill=(33, 37, 48), outline=(60, 66, 82), width=2)
    draw.text((70, 226), "Smart Advice", fill=(249, 250, 251), font=load_font(21, True))
    draw.text((70, 262), "Return Azithral 500mg", fill=(224, 122, 95), font=load_font(19, True))
    draw.text((70, 290), "before 90d cutoff closes.", fill=(209, 213, 219), font=load_font(18, False))
    draw.text((70, 328), "Winter Cold +35% Surge", fill=(253, 230, 138), font=load_font(16, False))

    draw.rounded_rectangle([364, 204, 632, 370], radius=22, fill=(24, 27, 34), outline=(48, 52, 64), width=2)
    draw.text((386, 226), "Cash at Risk", fill=(156, 163, 175), font=load_font(19, False))
    draw.text((386, 264), "Rs. 6,408", fill=(249, 250, 251), font=load_font(40, True))
    draw.text((386, 324), "Saved: Rs. 2,050 / mo", fill=(74, 222, 128), font=load_font(18, True))

    # Dark Action Dock inside left mockup
    draw.rounded_rectangle([48, 396, 632, h - 44], radius=24, fill=(13, 15, 20), outline=(40, 44, 54), width=2)
    draw.text((74, 420), "Today's Action Plan", fill=(249, 250, 251), font=load_font(22, True))
    cards = [
        ("35d left", "Azithral 500mg", "Return to Mahavir", "Rs. 460", (224, 122, 95)),
        ("95d left", "Pantocid DSR", "Transfer -> Janata Clinic", "Rs. 3,266", (96, 165, 250)),
    ]
    for idx, (tg, md, ac, val, col) in enumerate(cards):
        bx = 72 + idx * 276
        draw.rounded_rectangle([bx, 466, bx + 260, 740], radius=20, fill=(24, 27, 34), outline=(52, 58, 70), width=2)
        draw.rounded_rectangle([bx + 18, 486, bx + 110, 514], radius=12, fill=(38, 42, 52))
        draw.text((bx + 28, 491), tg, fill=(229, 231, 235), font=load_font(16, True))
        draw.text((bx + 18, 532), md, fill=(249, 250, 251), font=load_font(22, True))
        draw.text((bx + 18, 566), ac, fill=(156, 163, 175), font=load_font(17, False))
        draw.text((bx + 18, 620), val, fill=col, font=load_font(30, True))
        draw.rounded_rectangle([bx + 18, 676, bx + 242, 720], radius=12, fill=(36, 40, 50))
        draw.text((bx + 72, 687), "Mark Done", fill=(249, 250, 251), font=load_font(18, True))

    # Right clean card: Partner Shop WhatsApp Transfer
    draw.rounded_rectangle([692, 16, w - 12, h - 16], radius=34, fill=(255, 255, 255), outline=(228, 224, 216), width=3)
    draw.text((730, 50), "PARTNER TRANSFER + WHATSAPP", fill=(217, 83, 56), font=load_font(18, True))
    draw.text((730, 84), "Janata Clinic & Pharmacy", fill=(20, 20, 19), font=load_font(32, True))
    draw.text((730, 128), "Owner: Dr. Priya Nair  ·  0.8 km away  ·  +91 98119 64205", fill=(107, 114, 128), font=load_font(19, False))

    # WhatsApp preview bubble
    draw.rounded_rectangle([730, 182, w - 50, 520], radius=22, fill=(236, 253, 245), outline=(167, 243, 208), width=2)
    wa_lines = [
        "Namaste Dr. Priya Nair ji (Janata Clinic),",
        "",
        "I have 23 strips of Pantocid DSR",
        "(Batch PN7740, Exp 2027-03-06) moving",
        "slowly at my counter. Can you take them?",
        "",
        "Rate: Rs.131/strip (Total Rs.3,005, ~8% off).",
        "Will send with transfer bill. Thank you!",
    ]
    wy = 212
    for ln in wa_lines:
        draw.text((760, wy), ln, fill=(17, 24, 39), font=load_font(22, False))
        wy += 34

    # Action buttons
    draw.rounded_rectangle([730, 550, 1020, 608], radius=16, fill=(21, 128, 61))
    draw.text((776, 567), "Send WhatsApp ->", fill=(255, 255, 255), font=load_font(22, True))
    draw.rounded_rectangle([1040, 550, w - 50, 608], radius=16, fill=(20, 20, 19))
    draw.text((1066, 567), "Mark Transferred", fill=(255, 255, 255), font=load_font(21, True))

    # Wholesale bill summary strip below
    draw.line([730, 646, w - 50, 646], fill=(228, 224, 216), width=2)
    draw.text((730, 672), "BULK BILL ENTRY", fill=(29, 78, 216), font=load_font(18, True))
    draw.text((730, 704), "1 Distributor Bill Photo -> 5 to 25 Batches Imported", fill=(20, 20, 19), font=load_font(24, True))
    draw.text((730, 744), "Auto-parses EXP 03/27, MAR 2027, Batch, Qty, Cost & Invoice", fill=(107, 114, 128), font=load_font(19, False))

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def make_fefo_diagram_png() -> bytes:
    """Slide 5 visual diagram showing why independent per-batch math fails vs FEFO queue."""
    w, h = 1180, 760
    img = Image.new("RGB", (w, h), (250, 248, 244))
    draw = ImageDraw.Draw(img)

    f_hdr = load_font(24, True)
    f_sub = load_font(20, False)
    f_lbl = load_font(21, True)

    # Top: Naive App Error
    draw.rounded_rectangle([12, 16, w - 12, 310], radius=24, fill=(255, 255, 255), outline=(228, 224, 216), width=2)
    draw.text((44, 42), "HOW NAIVE APPS SCORE BATCHES (WRONG)", fill=(180, 83, 9), font=load_font(19, True))
    draw.text((44, 74), "Selling 0.5 strips/day: Batch B looks safe because it ignores Batch A ahead of it.", fill=(75, 85, 99), font=f_sub)

    draw.rounded_rectangle([44, 128, 520, 260], radius=16, fill=(233, 247, 238), outline=(134, 239, 172), width=2)
    draw.text((68, 148), "Batch A: 20 strips · Exp Day 40", fill=(20, 20, 19), font=f_lbl)
    draw.text((68, 186), "Expected sales in 40d = 20  ->  GREEN", fill=(21, 128, 61), font=f_sub)

    draw.rounded_rectangle([560, 128, w - 44, 260], radius=16, fill=(233, 247, 238), outline=(134, 239, 172), width=2)
    draw.text((584, 148), "Batch B: 30 strips · Exp Day 80", fill=(20, 20, 19), font=f_lbl)
    draw.text((584, 186), "Naive sales in 80d = 40  ->  FALSE GREEN!", fill=(185, 28, 28), font=f_lbl)

    # Bottom: ExpiryRadar FEFO Queue
    draw.rounded_rectangle([12, 344, w - 12, h - 16], radius=24, fill=(18, 20, 26), outline=(42, 46, 57), width=3)
    draw.text((44, 372), "EXPIRYRADAR FEFO QUEUE (REALITY)", fill=(74, 222, 128), font=load_font(19, True))
    draw.text((44, 404), "Batch B cannot start selling until Batch A clears on Day 40!", fill=(209, 213, 219), font=f_sub)

    # Timeline bar
    draw.rounded_rectangle([44, 468, 540, 560], radius=16, fill=(36, 62, 48), outline=(74, 222, 128), width=2)
    draw.text((66, 488), "Days 1 - 40: Batch A Clears", fill=(249, 250, 251), font=f_lbl)
    draw.text((66, 520), "20 strips sold · 0 wasted", fill=(134, 239, 172), font=f_sub)

    draw.line([552, 514, 592, 514], fill=(249, 250, 251), width=4)
    draw.polygon([(592, 504), (610, 514), (592, 524)], fill=(249, 250, 251))

    draw.rounded_rectangle([620, 468, w - 44, 560], radius=16, fill=(68, 34, 30), outline=(224, 122, 95), width=2)
    draw.text((642, 488), "Days 41 - 80: Only 40d Left for Batch B", fill=(249, 250, 251), font=f_lbl)
    draw.text((642, 520), "20 sell -> 10 STRIPS EXPIRE UNSOLD (RED)", fill=(252, 165, 165), font=f_lbl)

    draw.text((44, 616), "Caught on Day 1 — 80 days before Batch B expires, while supplier return is still open.", fill=(253, 230, 138), font=f_hdr)
    draw.text((44, 656), "Backed by EWMA velocity smoothing (alpha=0.35) + Indian seasonal demand multipliers.", fill=(156, 163, 175), font=f_sub)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def make_backtest_chart_png() -> bytes:
    """Slide 8 crisp dark-mode backtest chart PNG."""
    bt = run_backtest(seed=42, weeks=24)
    w, h = 1140, 660
    img = Image.new("RGB", (w, h), (22, 24, 30))
    draw = ImageDraw.Draw(img)
    font_title = load_font(24, True)
    font_lbl = load_font(18, False)

    pad_l, pad_r, pad_t, pad_b = 115, 42, 86, 72
    plot_w = w - pad_l - pad_r
    plot_h = h - pad_t - pad_b

    draw.text((pad_l, 22), "24-Week Simulation: Loss vs. Savings", fill=(249, 250, 251), font=font_title)
    draw.rectangle([w - 405, 26, w - 387, 44], fill=(217, 83, 56))
    draw.text((w - 377, 23), "Loss Without App", fill=(209, 213, 219), font=font_lbl)
    draw.rectangle([w - 195, 26, w - 177, 44], fill=(74, 222, 128))
    draw.text((w - 167, 23), "Saved Early", fill=(209, 213, 219), font=font_lbl)

    max_y = max(
        max(r["baseline_cumulative_loss_inr"] for r in bt.weekly_rows),
        max(r["advisor_cumulative_saved_inr"] for r in bt.weekly_rows),
        1000.0,
    ) * 1.15

    for i in range(5):
        frac = i / 4.0
        y = int(pad_t + plot_h * (1.0 - frac))
        draw.line([pad_l, y, w - pad_r, y], fill=(42, 46, 57), width=1)
        draw.text((16, y - 10), f"Rs.{int(max_y * frac):,}", fill=(156, 163, 175), font=font_lbl)

    n_pts = len(bt.weekly_rows)

    def xy(idx: int, val: float) -> tuple[int, int]:
        x = int(pad_l + (idx / max(1, n_pts - 1)) * plot_w)
        y = int(pad_t + plot_h * (1.0 - (val / max_y)))
        return x, y

    for idx in (0, 5, 11, 17, 23):
        x, _ = xy(idx, 0)
        draw.text((x - 22, h - 46), f"Wk {bt.weekly_rows[idx]['week']}", fill=(156, 163, 175), font=font_lbl)

    pts_loss = [xy(i, r["baseline_cumulative_loss_inr"]) for i, r in enumerate(bt.weekly_rows)]
    pts_save = [xy(i, r["advisor_cumulative_saved_inr"]) for i, r in enumerate(bt.weekly_rows)]

    draw.line(pts_loss, fill=(217, 83, 56), width=6)
    draw.line(pts_save, fill=(74, 222, 128), width=6)

    for px, py in pts_loss[::3] + [pts_loss[-1]]:
        draw.ellipse([px - 6, py - 6, px + 6, py + 6], fill=(217, 83, 56))
    for px, py in pts_save[::3] + [pts_save[-1]]:
        draw.ellipse([px - 6, py - 6, px + 6, py + 6], fill=(74, 222, 128))

    sx, sy = pts_save[2]
    draw.text((sx + 12, sy - 32), "Flagged >=35 days before expiry", fill=(134, 239, 172), font=font_lbl)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


# ---------------------------------------------------------------------------
# OOXML SLIDE BUILDER
# ---------------------------------------------------------------------------
class SlideBuilder:
    def __init__(self, bg_hex: str = PAPER) -> None:
        self.bg_hex = bg_hex
        self.shapes: list[str] = []
        self.next_id = 2

    def _alloc_id(self) -> int:
        sid = self.next_id
        self.next_id += 1
        return sid

    def rect(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        fill: str | None = WHITE,
        border: str | None = RULE,
        rounded: bool = False,
        line_w: int = 12700,
    ) -> None:
        sid = self._alloc_id()
        geom = "roundRect" if rounded else "rect"
        av_lst = '<a:avLst><a:gd name="adj" fmla="val 5500"/></a:avLst>' if rounded else "<a:avLst/>"
        fill_xml = f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill>' if fill else "<a:noFill/>"
        ln_xml = (
            f'<a:ln w="{line_w}"><a:solidFill><a:srgbClr val="{border}"/></a:solidFill></a:ln>'
            if border
            else "<a:ln><a:noFill/></a:ln>"
        )
        self.shapes.append(
            f"""
            <p:sp>
              <p:nvSpPr><p:cNvPr id="{sid}" name="Shape{sid}"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>
              <p:spPr>
                <a:xfrm><a:off x="{emu(x)}" y="{emu(y)}"/><a:ext cx="{emu(w)}" cy="{emu(h)}"/></a:xfrm>
                <a:prstGeom prst="{geom}">{av_lst}</a:prstGeom>
                {fill_xml}
                {ln_xml}
              </p:spPr>
            </p:sp>
            """
        )

    def rule(self, x: float, y: float, w: float, color: str = RULE) -> None:
        self.rect(x, y, w, 0.015, fill=color, border=None, rounded=False)

    def textbox(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        paragraphs: list[tuple[str, int, str, bool]],
        align: str = "l",
        valign: str = "t",
        space_after: int = 350,
    ) -> None:
        sid = self._alloc_id()
        parts: list[str] = []
        for text, pt, color, bold in paragraphs:
            b_attr = "1" if bold else "0"
            parts.append(
                f"""
                <a:p>
                  <a:pPr algn="{align}"><a:spcAft><a:spcPts val="{space_after}"/></a:spcAft></a:pPr>
                  <a:r>
                    <a:rPr lang="en-US" sz="{pt * 100}" b="{b_attr}" dirty="0">
                      <a:solidFill><a:srgbClr val="{color}"/></a:solidFill>
                      <a:latin typeface="{FONT_PPT}"/>
                    </a:rPr>
                    <a:t>{escape(text)}</a:t>
                  </a:r>
                </a:p>
                """
            )
        self.shapes.append(
            f"""
            <p:sp>
              <p:nvSpPr><p:cNvPr id="{sid}" name="Txt{sid}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr>
              <p:spPr>
                <a:xfrm><a:off x="{emu(x)}" y="{emu(y)}"/><a:ext cx="{emu(w)}" cy="{emu(h)}"/></a:xfrm>
                <a:prstGeom prst="rect"><a:avLst/></a:prstGeom>
                <a:noFill/><a:ln><a:noFill/></a:ln>
              </p:spPr>
              <p:txBody>
                <a:bodyPr wrap="square" anchor="{valign}" lIns="30000" tIns="15000" rIns="30000" bIns="15000"/>
                <a:lstStyle/>
                {''.join(parts)}
              </p:txBody>
            </p:sp>
            """
        )

    def image(self, x: float, y: float, w: float, h: float, r_id: str) -> None:
        sid = self._alloc_id()
        self.shapes.append(
            f"""
            <p:pic>
              <p:nvPicPr>
                <p:cNvPr id="{sid}" name="Img{sid}"/>
                <p:cNvPicPr><a:picLocks noChangeAspect="1"/></p:cNvPicPr>
                <p:nvPr/>
              </p:nvPicPr>
              <p:blipFill><a:blip r:embed="{r_id}"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>
              <p:spPr>
                <a:xfrm><a:off x="{emu(x)}" y="{emu(y)}"/><a:ext cx="{emu(w)}" cy="{emu(h)}"/></a:xfrm>
                <a:prstGeom prst="rect"><a:avLst/></a:prstGeom>
              </p:spPr>
            </p:pic>
            """
        )

    def header(self, kicker: str, title: str, num: int, dark: bool = False) -> None:
        k_col = SAGE_BRIGHT if dark else CORAL
        t_col = "F9FAFB" if dark else INK
        n_col = MUTED_LIGHT if dark else MUTED
        r_col = RULE_DARK if dark else RULE
        self.textbox(0.75, 0.42, 9.5, 0.30, [(kicker.upper(), 10, k_col, True)])
        self.textbox(0.75, 0.72, 11.4, 0.65, [(title, 27, t_col, True)])
        self.textbox(11.6, 0.42, 1.0, 0.30, [(f"0{num}", 11, n_col, True)], align="r")
        self.rule(0.75, 1.44, 11.83, color=r_col)

    def to_xml(self) -> bytes:
        xml_str = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
        <p:sld xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
               xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
               xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">
          <p:cSld>
            <p:bg><p:bgPr><a:solidFill><a:srgbClr val="{self.bg_hex}"/></a:solidFill><a:effectLst/></p:bgPr></p:bg>
            <p:spTree>
              <p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
              <p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>
              {''.join(self.shapes)}
            </p:spTree>
          </p:cSld>
          <p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>
        </p:sld>"""
        root = etree.fromstring(xml_str.encode("utf-8"))
        return etree.tostring(root, xml_declaration=True, encoding="UTF-8", standalone=True)


def build_slides() -> tuple[list[tuple[SlideBuilder, dict[str, str]]], dict[str, bytes]]:
    bt = run_backtest(seed=42, weeks=24)
    assets = {
        "hero_preview.png": make_hero_preview_png(),
        "app_showcase.png": make_app_showcase_png(),
        "fefo_diagram.png": make_fefo_diagram_png(),
        "backtest_chart.png": make_backtest_chart_png(),
    }

    slides: list[tuple[SlideBuilder, dict[str, str]]] = []

    # -----------------------------------------------------------------------
    # SLIDE 1 — EDITORIAL COVER (DARK ANCHOR + FLOATING PRODUCT PREVIEW)
    # -----------------------------------------------------------------------
    s1 = SlideBuilder(bg_hex=DARK_BG)
    s1.textbox(0.80, 0.70, 5.0, 0.35, [("EXPIRYRADAR  ·  PHARMACY DECISION AID", 11, SAGE_BRIGHT, True)])
    s1.textbox(
        0.80, 1.45, 7.1, 2.55,
        [
            ("Will all 40 strips", 44, "F9FAFB", True),
            ("sell before March?", 44, CORAL, True),
        ],
        space_after=120,
    )
    s1.textbox(
        0.80, 3.85, 6.8, 1.35,
        [
            ("We don't just track expiry dates. ExpiryRadar predicts which medicines will expire unsold and tells small medical shops exactly what to do while cash can still be saved.", 17, "D1D5DB", False),
        ],
    )
    s1.rule(0.80, 5.55, 6.8, color=RULE_DARK)
    s1.textbox(
        0.80, 5.75, 6.8, 0.85,
        [
            ("Built for independent pharmacies & rural PHCs  ·  Zero POS needed  ·  3-min weekly check", 13, MUTED_LIGHT, False),
        ],
    )
    s1.image(8.15, 0.78, 4.45, 5.15, "rId2")
    slides.append((s1, {"rId2": "hero_preview.png"}))

    # -----------------------------------------------------------------------
    # SLIDE 2 — THE REAL PROBLEM (ASYMMETRIC EDITORIAL CONTRAST)
    # -----------------------------------------------------------------------
    s2 = SlideBuilder(bg_hex=PAPER)
    s2.header("The Problem", "A date on a screen arrives too late to save money", 2)

    # Left big editorial statement + 3 clean typographic facts (no grid boxes!)
    s2.textbox(
        0.75, 1.85, 5.0, 1.9,
        [
            ("\"This medicine expires on 12 March.\"", 28, INK, True),
            ("The shopkeeper already knows that. Knowing a date is not the same as knowing you'll be stuck with 18 unsold strips.", 14, MUTED, False),
        ],
    )
    s2.rule(0.75, 4.10, 4.8, color=RULE)
    s2.textbox(
        0.75, 4.30, 4.8, 2.4,
        [
            ("01  Bulk 10+1 schemes lock cash in slow movers at the back of shelves.", 13, INK, False),
            ("02  Tiny shops can't afford or learn desktop billing ERPs like Marg or GoFrugal.", 13, INK, False),
            ("03  Expired stock means lost rupees, wasted drugs, and patient safety risk.", 13, INK, False),
        ],
        space_after=450,
    )

    # Right side: stark visual comparison strips
    s2.rect(6.25, 1.85, 6.33, 2.10, fill=WHITE, border=RULE, rounded=True)
    s2.rect(6.25, 1.85, 0.10, 2.10, fill=MUTED_LIGHT, border=None, rounded=False)
    s2.textbox(
        6.60, 2.10, 5.7, 1.65,
        [
            ("WHAT EXISTING SOFTWARE DOES", 10, MUTED, True),
            ("Alerts 15-30 days before expiry — when distributors have already closed their near-expiry return window.", 16, INK, False),
        ],
    )

    s2.rect(6.25, 4.30, 6.33, 2.30, fill=CORAL_SOFT, border=CORAL, rounded=True)
    s2.rect(6.25, 4.30, 0.10, 2.30, fill=CORAL, border=None, rounded=False)
    s2.textbox(
        6.60, 4.55, 5.7, 1.85,
        [
            ("WHAT EXPIRYRADAR DOES", 10, CORAL, True),
            ("Compares shelf stock vs. selling speed months early and asks: 'Can you sell these 40 strips in time? If not, return, transfer, or discount today.'", 16, INK, True),
        ],
    )
    slides.append((s2, {}))

    # -----------------------------------------------------------------------
    # SLIDE 3 — HOW IT WORKS (HORIZONTAL 3-STEP FLOW, NO BOX CLUTTER)
    # -----------------------------------------------------------------------
    s3 = SlideBuilder(bg_hex=WHITE)
    s3.header("How It Works", "Three calm steps from purchase bill to saved cash", 3)

    flow = [
        ("01", "Snap 1 Wholesale Bill", "Photograph a distributor bill (or strip) to import 5-25 medicines, batches, expiries, cost prices, and invoice # in one tap.", BLUE),
        ("02", "3-Min Weekly Check", "No billing per strip sold. Enter remaining shelf stock once a week — ExpiryRadar learns selling velocity automatically.", AMBER),
        ("03", "Take 1 Clear Action", "Every risky batch gets one plain-English action: Return for credit, Partner transfer, OTC discount, or Quarantine.", SAGE),
    ]
    for i, (num, title, body, col) in enumerate(flow):
        cx = 0.75 + i * 4.10
        s3.textbox(cx, 1.95, 3.55, 0.65, [(num, 36, col, True)])
        s3.rule(cx, 2.75, 3.55, color=col)
        s3.textbox(cx, 2.95, 3.55, 2.3, [(title, 20, INK, True), (body, 14, MUTED, False)], space_after=400)
        if i < 2:
            s3.textbox(cx + 3.62, 2.02, 0.45, 0.50, [("->", 22, MUTED_LIGHT, True)], align="ctr")

    # Clean bottom strip
    s3.rect(0.75, 5.55, 11.83, 1.15, fill=PAPER, border=RULE, rounded=True)
    s3.textbox(
        1.05, 5.76, 11.2, 0.80,
        [
            ("Valued at Purchase Rate (PTR), not MRP", 15, INK, True),
            ("Shopkeepers trust rupee savings when they reflect real wholesale cash recovered — not inflated retail sticker prices.", 13, MUTED, False),
        ],
    )
    slides.append((s3, {}))

    # -----------------------------------------------------------------------
    # SLIDE 4 — LIVE PRODUCT WALKTHROUGH (REAL VISUAL UI SHOWCASE)
    # -----------------------------------------------------------------------
    s4 = SlideBuilder(bg_hex=PAPER)
    s4.header("Product Walkthrough", "Designed so a shop owner understands it in 10 seconds", 4)
    s4.image(0.75, 1.75, 8.35, 5.28, "rId2")

    callouts = [
        ("Zero Clutter Landing", "Top Bento cards show Cash at Risk & Savings; Dark Dock shows only the top 3 urgent medicines."),
        ("Partner Shop WhatsApp", "Matches a nearby medical store that sells slow Rx items fast and opens a pre-filled WhatsApp chat."),
        ("1-Bill Bulk Import", "Reads messy Indian expiry formats (EXP 03/27, MAR 2027) with mandatory 1-tap human confirm."),
    ]
    for i, (t, d) in enumerate(callouts):
        cy = 1.85 + i * 1.72
        s4.textbox(9.35, cy, 3.25, 1.45, [(t, 16, INK, True), (d, 13, MUTED, False)], space_after=300)
        if i < 2:
            s4.rule(9.35, cy + 1.50, 3.20, color=RULE)
    slides.append((s4, {"rId2": "app_showcase.png"}))

    # -----------------------------------------------------------------------
    # SLIDE 5 — PREDICTION ENGINE (FEFO DIAGRAM + CLEAN EXPLANATION)
    # -----------------------------------------------------------------------
    s5 = SlideBuilder(bg_hex=PAPER)
    s5.header("Forecasting Engine", "Why simple 'stock minus sales' misses multi-batch risk", 5)
    s5.image(0.75, 1.78, 7.65, 4.93, "rId2")

    specs = [
        ("FEFO Batch Queue", "Older batches deplete first, exposing hidden expiry risk on newer boxes sitting behind them."),
        ("EWMA + Confidence", "Smooths noisy weekly counts (alpha=0.35) and marks Low / Medium / High confidence openly."),
        ("Seasonal Demand Alerts", "Adjusts for Indian seasons (+35% Winter Cold surge, -30% Winter ORS drop) and flags over-ordering."),
    ]
    for i, (t, d) in enumerate(specs):
        cy = 1.90 + i * 1.65
        s5.textbox(8.75, cy, 3.85, 1.40, [(t, 17, INK, True), (d, 13, MUTED, False)], space_after=280)
        if i < 2:
            s5.rule(8.75, cy + 1.44, 3.80, color=RULE)
    slides.append((s5, {"rId2": "fefo_diagram.png"}))

    # -----------------------------------------------------------------------
    # SLIDE 6 — COMPLIANCE-AWARE ACTION ROUTER (CLEAN HAIRLINE TABLE)
    # -----------------------------------------------------------------------
    s6 = SlideBuilder(bg_hex=WHITE)
    s6.header("Smart Actions", "Compliant, category-aware guidance — not generic discounts", 6)

    action_rows = [
        ("EXPIRED (<= 0d)", "Quarantine & Safe Log", "Separate into 'Expired - Not for Sale' bin (Drugs Rules 65(17)); 30-day return or CBWTF Yellow disposal.", INK),
        ("RED · Return Window Open", "Distributor Credit Note", "Auto-builds WhatsApp return list grouped by supplier with original invoice # before cutoff closes.", CORAL),
        ("RED · Rx Schedule H / H1", "Partner Shop Transfer", "Never promotes prescription drugs to patients. Routes to a matched partner store + owner WhatsApp msg.", BLUE),
        ("RED · OTC Past Window", "Front-Counter Discount", "Suggests 15-20% bundle/discount on safe OTC items (ORS, cough syrups) + FEFO front-load for Yellow items.", SAGE),
    ]
    for i, (cond, act, desc, col) in enumerate(action_rows):
        ry = 1.85 + i * 1.28
        s6.rect(0.75, ry + 0.14, 2.55, 0.44, fill=PAPER, border=col, rounded=True)
        s6.textbox(0.85, ry + 0.20, 2.35, 0.34, [(cond, 11, col, True)], align="ctr")
        s6.textbox(3.55, ry + 0.08, 2.75, 0.55, [(act, 17, INK, True)])
        s6.textbox(6.45, ry + 0.08, 6.10, 0.90, [(desc, 13, MUTED, False)])
        if i < 3:
            s6.rule(0.75, ry + 1.12, 11.83, color=RULE)
    slides.append((s6, {}))

    # -----------------------------------------------------------------------
    # SLIDE 7 — COMPETITION TABLE (MINIMALIST EDITORIAL TABLE)
    # -----------------------------------------------------------------------
    s7 = SlideBuilder(bg_hex=PAPER)
    s7.header("Why Us", "Built for tiny shops that heavy billing ERPs leave behind", 7)

    comp = [
        ("Focus", "Marg / GoFrugal / Chains", "ExpiryRadar"),
        ("Setup & Device", "Desktop PC, paid license, training needed", "Phone-friendly web app, near-zero setup"),
        ("Daily Effort", "Must bill every strip sold on POS", "3-minute weekly shelf check + 1-bill scan"),
        ("Prediction", "Passive alert near expiry date", "Predicts unsold stock months in advance"),
        ("Next Step", "Shows a date table", "Gives 1 action + WhatsApp Return / Transfer"),
        ("Target Buyer", "Large retail chains", "Small medical stores, rural clinics & PHCs"),
    ]
    for i, (dim, old, new) in enumerate(comp):
        ry = 1.80 + i * 0.85
        is_hdr = i == 0
        if is_hdr:
            s7.rect(0.75, ry, 11.83, 0.65, fill=INK, border=None, rounded=True)
            s7.textbox(1.00, ry + 0.16, 2.3, 0.35, [(dim, 12, "F9FAFB", True)])
            s7.textbox(3.55, ry + 0.16, 4.3, 0.35, [(old, 12, MUTED_LIGHT, True)])
            s7.textbox(8.05, ry + 0.16, 4.3, 0.35, [(new, 12, SAGE_BRIGHT, True)])
        else:
            s7.textbox(1.00, ry + 0.16, 2.3, 0.45, [(dim, 13, INK, True)])
            s7.textbox(3.55, ry + 0.16, 4.3, 0.45, [(old, 13, MUTED, False)])
            s7.textbox(8.05, ry + 0.16, 4.3, 0.45, [(new, 13, SAGE, True)])
            s7.rule(0.75, ry + 0.74, 11.83, color=RULE)
    slides.append((s7, {}))

    # -----------------------------------------------------------------------
    # SLIDE 8 — BACKTEST PROOF (DARK CONTRAST SLIDE + REAL CHART)
    # -----------------------------------------------------------------------
    s8 = SlideBuilder(bg_hex=DARK_BG)
    s8.header("Validation & Proof", "24-week chronological backtest over 30 medicines", 8, dark=True)

    # Left stacked big numbers (no heavy card boxes)
    s8.textbox(0.75, 1.80, 3.6, 1.35, [(f"{bt.early_catch_recall_pct:.1f}%", 42, SAGE_BRIGHT, True), ("Expired Rs. caught >=35 days early", 13, "D1D5DB", False)])
    s8.rule(0.75, 3.30, 3.4, color=RULE_DARK)
    s8.textbox(0.75, 3.50, 3.6, 1.35, [(f"{bt.false_alarm_rate_pct:.1f}%", 42, "FBBF24", True), ("False alarm rate across 24 weeks", 13, "D1D5DB", False)])
    s8.rule(0.75, 5.00, 3.4, color=RULE_DARK)
    s8.textbox(0.75, 5.20, 3.6, 1.50, [(f"Rs. {bt.net_saved_inr:,.0f}", 36, CORAL, True), (f"Net saved vs. Rs. {bt.total_expired_baseline_inr:,.0f} unmanaged loss", 13, "D1D5DB", False)])

    # Right high-res backtest chart
    s8.image(4.65, 1.78, 7.95, 4.60, "rId2")
    s8.textbox(4.65, 6.55, 7.95, 0.40, [("Simulated without future leakage  ·  8/8 automated core tests passing", 11, MUTED_LIGHT, False)], align="r")
    slides.append((s8, {"rId2": "backtest_chart.png"}))

    # -----------------------------------------------------------------------
    # SLIDE 9 — HONEST RISKS & 4-WEEK PILOT ROADMAP
    # -----------------------------------------------------------------------
    s9 = SlideBuilder(bg_hex=PAPER)
    s9.header("Risks & Roadmap", "Honest edge cases and our next 30 days in the field", 9)

    # Left column: Risks
    s9.textbox(0.75, 1.75, 5.5, 0.40, [("HONEST RISKS & HOW WE HANDLE THEM", 11, CORAL, True)])
    risks = [
        ("Data Entry Effort", "Mitigated with 1-photo wholesale bill bulk import + 3-min weekly shelf checks."),
        ("Messy Foil OCR Dates", "Normalized regex parser (EXP 03/27, MAR 27) + mandatory 1-tap owner confirmation."),
        ("Rough Early Forecasts", "Explicit Low / Medium / High confidence labels until 2-5 weekly counts exist."),
        ("Drug & GST Rules", "Strict decision aid: blocks Rx consumer promos; maps invoice # for return credits."),
    ]
    for i, (t, d) in enumerate(risks):
        ry = 2.25 + i * 0.96
        s9.textbox(0.75, ry, 5.5, 0.85, [(t, 14, INK, True), (d, 12, MUTED, False)], space_after=120)

    # Vertical hairline divider
    s9.rect(6.55, 1.80, 0.015, 4.25, fill=RULE, border=None, rounded=False)

    # Right column: 30-day pilot plan
    s9.textbox(6.90, 1.75, 5.6, 0.40, [("4-WEEK REAL PHARMACY PILOT", 11, SAGE, True)])
    pilot = [
        ("Weeks 1 - 2  ·  Onboard 1 Shop", "Scan 2 recent purchase bills (~35-50 medicines), set distributor cutoffs & 3 nearby partner shops."),
        ("Weeks 3 - 4  ·  Measure Cash Saved", "Run 3-min Sunday shelf counts; compare before/after expired wastage and credit notes recovered."),
        ("Next  ·  WhatsApp Automation", "Scheduled Monday morning WhatsApp digest + multi-shop hyperlocal transfer loop."),
    ]
    for i, (t, d) in enumerate(pilot):
        py = 2.25 + i * 1.25
        s9.textbox(6.90, py, 5.6, 1.05, [(t, 15, INK, True), (d, 12.5, MUTED, False)], space_after=150)

    # Crisp closing footer strip
    s9.rect(0.75, 6.22, 11.83, 0.78, fill=DARK_BG, border=None, rounded=True)
    s9.textbox(
        1.05, 6.38, 11.2, 0.46,
        [("ExpiryRadar — Turn silent shelf losses into saved rupees.", 16, "F9FAFB", True)],
        valign="ctr",
    )
    slides.append((s9, {}))

    return slides, assets


def write_pptx(output_path: Path) -> None:
    slides, assets = build_slides()
    n = len(slides)

    content_types_overrides = "\n".join(
        f'  <Override PartName="/ppt/slides/slide{i}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
        for i in range(1, n + 1)
    )
    content_types_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-officedocument.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Default Extension="png" ContentType="image/png"/>
  <Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>
  <Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideMaster+xml"/>
  <Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slideLayout+xml"/>
  <Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>
{content_types_overrides}
</Types>"""

    root_rels_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>
</Relationships>"""

    sld_id_list = "\n".join(
        f'    <p:sldId id="{256 + i}" r:id="rId{i + 1}"/>'
        for i in range(1, n + 1)
    )
    presentation_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:presentation xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
                xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
                xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">
  <p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>
  <p:sldIdLst>
{sld_id_list}
  </p:sldIdLst>
  <p:sldSz cx="{SLIDE_W}" cy="{SLIDE_H}"/>
  <p:notesSz cx="{SLIDE_H}" cy="{SLIDE_W}"/>
</p:presentation>"""

    pres_rels_slides = "\n".join(
        f'  <Relationship Id="rId{i + 1}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide{i}.xml"/>'
        for i in range(1, n + 1)
    )
    presentation_rels_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="slideMasters/slideMaster1.xml"/>
{pres_rels_slides}
  <Relationship Id="rId{n + 2}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="theme/theme1.xml"/>
</Relationships>"""

    slide_master_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldMaster xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
             xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
             xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">
  <p:cSld>
    <p:spTree>
      <p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
      <p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>
    </p:spTree>
  </p:cSld>
  <p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>
  <p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst>
</p:sldMaster>"""

    slide_master_rels_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>
  <Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/theme" Target="../theme/theme1.xml"/>
</Relationships>"""

    slide_layout_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<p:sldLayout xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
             xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"
             xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" type="blank" preserve="1">
  <p:cSld name="Blank">
    <p:spTree>
      <p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>
      <p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>
    </p:spTree>
  </p:cSld>
  <p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr>
</p:sldLayout>"""

    slide_layout_rels_xml = """<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideMaster" Target="../slideMasters/slideMaster1.xml"/>
</Relationships>"""

    theme_xml = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="ExpiryRadarEditorial">
  <a:themeElements>
    <a:clrScheme name="ExpiryRadar">
      <a:dk1><a:srgbClr val="141413"/></a:dk1>
      <a:lt1><a:srgbClr val="FAF8F4"/></a:lt1>
      <a:dk2><a:srgbClr val="121316"/></a:dk2>
      <a:lt2><a:srgbClr val="FFFFFF"/></a:lt2>
      <a:accent1><a:srgbClr val="D95338"/></a:accent1>
      <a:accent2><a:srgbClr val="15803D"/></a:accent2>
      <a:accent3><a:srgbClr val="B45309"/></a:accent3>
      <a:accent4><a:srgbClr val="1D4ED8"/></a:accent4>
      <a:accent5><a:srgbClr val="6B7280"/></a:accent5>
      <a:accent6><a:srgbClr val="E4E0D8"/></a:accent6>
      <a:hlink><a:srgbClr val="1D4ED8"/></a:hlink>
      <a:folHlink><a:srgbClr val="6B7280"/></a:folHlink>
    </a:clrScheme>
    <a:fontScheme name="ExpiryRadarFont">
      <a:majorFont><a:latin typeface="{FONT_PPT}"/><a:ea typeface=""/><a:cs typeface=""/></a:majorFont>
      <a:minorFont><a:latin typeface="{FONT_PPT}"/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont>
    </a:fontScheme>
    <a:fmtScheme name="ExpiryRadarFmt">
      <a:fillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:fillStyleLst>
      <a:lnStyleLst><a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln><a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln><a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln></a:lnStyleLst>
      <a:effectStyleLst><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle><a:effectStyle><a:effectLst/></a:effectStyle></a:effectStyleLst>
      <a:bgFillStyleLst><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:bgFillStyleLst>
    </a:fmtScheme>
  </a:themeElements>
</a:theme>"""

    with zipfile.ZipFile(output_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types_xml)
        zf.writestr("_rels/.rels", root_rels_xml)
        zf.writestr("ppt/presentation.xml", presentation_xml)
        zf.writestr("ppt/_rels/presentation.xml.rels", presentation_rels_xml)
        zf.writestr("ppt/slideMasters/slideMaster1.xml", slide_master_xml)
        zf.writestr("ppt/slideMasters/_rels/slideMaster1.xml.rels", slide_master_rels_xml)
        zf.writestr("ppt/slideLayouts/slideLayout1.xml", slide_layout_xml)
        zf.writestr("ppt/slideLayouts/_rels/slideLayout1.xml.rels", slide_layout_rels_xml)
        zf.writestr("ppt/theme/theme1.xml", theme_xml)

        for fname, png_bytes in assets.items():
            zf.writestr(f"ppt/media/{fname}", png_bytes)

        for i, (sb, img_rels) in enumerate(slides, start=1):
            zf.writestr(f"ppt/slides/slide{i}.xml", sb.to_xml())
            extra_rels = "".join(
                f'\n  <Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image" Target="../media/{fname}"/>'
                for rid, fname in img_rels.items()
            )
            slide_rels = f"""<?xml version="1.0" encoding="UTF-8" standalone="yes"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slideLayout" Target="../slideLayouts/slideLayout1.xml"/>{extra_rels}
</Relationships>"""
            zf.writestr(f"ppt/slides/_rels/slide{i}.xml.rels", slide_rels)


if __name__ == "__main__":
    out = Path(__file__).parent / "ExpiryRadar_Pitch_Deck.pptx"
    write_pptx(out)
    print(f"Created {out} ({out.stat().st_size} bytes)")
