"""
v10: v9 content, rebuilt per the user's review:
  - slide 2 answers its title directly (the innovation, why it fits, what is unique); slide 6 answers its title
    (research we build on, findings as charts, reports via QR); the protocol walk-through moved to speaker notes;
  - the empty margins are gone: content runs x 18..942 and from under the headline down to the footer line;
  - bigger type: headline 20 pt, body 13 pt, nothing under 11.5 pt;
  - a "Sources" line on every content slide, in the footer to the right of the KPIT logo.
    python build_v10.py   (build_final.py assembles the deck)
"""
import os
import shutil
import sys

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR
from pptx.oxml.ns import qn
from pptx.util import Pt

import build_native as B
from build_native import (DEEP, GREY, INK, LIME, LINE, MUTED, RED, RTINT, TINT, VIOLET, VTINT, WHITE, box,
                          clear_body, find_slide, label_box, notes, picture, text)
from build_sample import line

OUT_FILE = os.path.join(B.OUT, "PACT_v10_review.pptx")
VIDEO = os.path.join(B.OUT, "pact_demo_60s.mp4")
SOFT = "F7F8F7"
SOFTRED, SOFTVIO, GREYBAR, DARK2 = "E0675D", "A884FF", "9AA0A6", "3A3634"
L, R = 18, 942            # content edges
W_ = R - L
TOP, BOT = 94, 484        # content band under the story rail, above the footer line (490)
LBL, BODY, H = 11.5, 13, 20
REPO = "https://github.com/MrNK2107/PACT"
VIDEO_URL = "https://drive.google.com/file/d/1qlPbHO_VTEOLMpG-KsM2Ratiawf_xRO6/view?usp=sharing"
DOCS_URL = "https://drive.google.com/drive/folders/1-udBn0FYfy1-YIIxnf0yAcD5kpeAF4en?usp=sharing"

STORY = [("18:40", "Leaves the depot", INK), ("18:41", "Hub goes dark", RED), ("18:43", "Radio splits", VIOLET),
         ("18:46", "Carrier lands", RED), ("18:52", "Delivered once", DEEP)]


# ------------------------------------------------------------------ furniture
def chip_colors(c):
    return (LIME, INK) if c == DEEP else (c, WHITE)


def header(s, ask, runs):
    text(s, L, 44, W_, 16, [[("KPIT asks  ", {"bold": True, "color": DEEP}), (ask, {"italic": True, "color": INK})]],
         size=LBL, anchor="m")
    text(s, L, 60, W_, 26, [runs], size=H, color=INK, bold=True, anchor="m")


def rail(s, active, caption="J-0142", y=88):
    return  # story bars removed in v10b (no slide sets the story up any more)
    text(s, L, y, 74, 22, [[(caption, {"bold": True})]], size=LBL, color=DEEP, anchor="m")
    x0, g = L + 76, 5
    w = (R - x0 - 4 * g) / 5
    line(s, x0 + 8, y + 11, R - 8, y + 11, color=LINE, w=1.5)
    for i, (t, name, c) in enumerate(STORY):
        x = x0 + i * (w + g)
        if i in active:
            f, tc = chip_colors(c)
            label_box(s, x, y, w, 22, [[(t + "  " + name, {"bold": True})]], f, tc, size=LBL, radius=11, inset=2)
        else:
            label_box(s, x, y, w, 22, t + "  " + name, WHITE, INK, size=LBL, radius=11, line=LINE, lw=0.75, inset=2)


def sources(s, txt):
    text(s, 204, 494, R - 204, 30, [[("Sources: ", {"bold": True, "color": DEEP}), (txt, {})]], size=11, color=INK,
         anchor="m", spacing=1.0)


def sec(s, x, y, w, t, color=DEEP, size=LBL):
    text(s, x, y, w, 16, [[(t.upper(), {"bold": True})]], size=size, color=color, anchor="m")


def hbar(s, x, y, w, lab, value, vmax, color, vtxt, lab_w=150, h=14, lab_color="E6E6E6"):
    text(s, x, y - 3, lab_w, h + 6, lab, size=LBL, color=lab_color, anchor="m")
    bx = x + lab_w + 6
    bw = w - lab_w - 6 - 60
    box(s, bx, y, bw, h, fill=DARK2, radius=3)
    if value > 0:
        box(s, bx, y, max(3, bw * value / vmax), h, fill=color, radius=3)
    text(s, bx + bw + 6, y - 3, 54, h + 6, [[(vtxt, {"bold": True})]], size=12.5, color=color if color != GREYBAR else "E6E6E6",
         anchor="m", align="r")


def still(s, img, x, y, w, h, focus=(0.5, 0.5)):
    box(s, x - 2, y - 2, w + 4, h + 4, fill=INK, radius=7)
    picture(s, img, x, y, w, h, focus=focus, radius=6)


# ================================================================== slide 2: innovation
def callout(s, ax, ay, lx, ly, w, h, head, body, color, fill=WHITE):
    """Dot on the image feature, leader line, and a large-type label card."""
    tx = lx if lx > ax else lx + w
    line(s, ax, ay, tx, ly + h / 2, color=color, w=1.5)
    box(s, ax - 5, ay - 5, 10, 10, fill=color, line=WHITE, lw=1.5, shape=MSO_SHAPE.OVAL)
    box(s, lx, ly, w, h, fill=fill, line=color, lw=1.2, radius=6)
    box(s, lx, ly, 4, h, fill=color)
    text(s, lx + 10, ly + 2, w - 14, h - 4, [[(head, {"bold": True, "color": color, "size": 12.5})],
                                             [(body, {"size": LBL, "color": INK})]], anchor="m", spacing=1.0)


def innovation(s):
    from build_v6 import state_graph
    header(s, "How is the idea innovative? Why is it best suited to the problem? What is unique in it?",
           [("Removing the hub is the easy part. ", {}),
            ("It also removes who owns each parcel.", {"color": DEEP})])
    top = 92
    # ---- left: hero with anchored callouts ---------------------------------------------------
    X, Y, W, H = L, top, 540, 222
    box(s, X - 1, Y - 1, W + 2, H + 2, fill=WHITE, line=LINE, radius=10)
    fy = 0.45
    picture(s, "hero.png", X, Y, W, H, focus=(0.5, fy), radius=9)
    iw, ih = 2752, 1536
    vis_h = iw * H / W               # box is wider than the image: it is cropped top and bottom
    ct = (ih - vis_h) * fy

    def P(px, py):
        return X + px / iw * W, Y + (py - ct) / vis_h * H

    callout(s, *P(1020, 420), X + 8, Y + 8, 170, 44, "Local auction", "neighbours only", DEEP)
    callout(s, *P(1520, 430), X + W - 178, Y + 8, 170, 44, "Radio shadow", "silence is planned", VIOLET)
    callout(s, *P(960, 650), X + 8, Y + H - 52, 170, 44, "Hub dark", "no brain to lose", RED)
    callout(s, *P(2030, 860), X + W - 178, Y + H - 52, 170, 44, "Depot = the lock", "newest claim only", DEEP, fill=TINT)
    # ---- left bottom: what most teams will build ------------------------------------------------
    sy = Y + H + 6
    sec(s, X, sy, W, "Why it is best suited · where the obvious designs break", RED)
    rivals = [("Elect a new leader", "its cut-off side stalls: 0 claims in a split (measured)"),
              ("Auction with no fencing", "double-delivers in a split: 3.7–17.8 per run"),
              ("Greedy nearest job", "no priorities or deadlines: 66.5% on time")]
    rh = (BOT - sy - 22 - 2 * 6) / 3
    for i, (t, d) in enumerate(rivals):
        y = sy + 20 + i * (rh + 6)
        box(s, X, y, W, rh, fill=RTINT, radius=6)
        text(s, X + 12, y, W - 24, rh, [[(t + "  ", {"bold": True, "color": RED}), (d, {})]], size=BODY, color=INK,
             anchor="m", spacing=1.0)
    # ---- right: what only PACT does -------------------------------------------------------------
    RX = X + W + 10
    RW = R - RX
    sec(s, RX, top, RW, "What PACT adds")
    inn = [("Depot lock at the hand-off", "Newest claim takes the parcel.",
            "frozen drone: 12 duplicates → 0", "vig1.png"),
           ("Planned silence", "Leases sized from a radio-shadow map.", "false failovers −56%", "vig2.png"),
           ("Layered ownership", "Cut-off owners stop themselves.",
            "0 duplicates in 180 split runs", "vig3.png"),
           ("Failure confirmed by peers", "Peers probe before declaring a loss.", "lost drone declared in 3.7 s",
            "vig4.png"),
           ("Formally model-checked", "TLA+ bounded: loss, splits, drift.", "201 M states, 0 errors", None)]
    gap = 5
    ch = (BOT - top - 20 - 4 * gap) / 5
    vw = 104
    for i, (t, d, m, vig) in enumerate(inn):
        y = top + 20 + i * (ch + gap)
        box(s, RX, y, RW, ch, fill=WHITE, line=LINE, radius=8)
        box(s, RX, y, 5, ch, fill=DEEP)
        tw = RW - vw - 26
        text(s, RX + 14, y + 4, tw, 18, [[(t, {"bold": True})]], size=13.5, color=INK, anchor="m")
        text(s, RX + 14, y + 22, tw, 18, d, size=LBL, color=INK, anchor="m")
        label_box(s, RX + 14, y + ch - 22, tw, 18, [[(m, {"bold": True})]], TINT, DEEP, size=LBL, radius=9, align="l", inset=7)
        if vig:
            picture(s, vig, RX + RW - vw - 8, y + 4, vw, ch - 8, radius=6)
        else:
            state_graph(s, RX + RW - vw - 8, y + 4, vw, ch - 8)
    sources(s, "github.com/MrNK2107/PACT/results (faults_lock, sweep_nofence, sweep_leader, radiomap) · illustrations AI-generated")
    notes(s, "Hook first: everyone will remove the hub; the hard part is ownership without a coordinator. Left: the city "
             "with the four ideas called out, then what most teams will build and where each breaks (all measured: a "
             "Raft-style leader vote's cut-off side makes 0 claims in a split; an unfenced auction double-delivers 3.7-17.8 "
             "times per run; greedy ignores priorities). Right: the five things only PACT does, each with its number. The "
             "depot lock never had to refuse anyone in normal runs (leases and the split rule do the work); when a drone "
             "stalls, it blocked 12 duplicates that occur without it. TLA+ is a bounded model (2 drones, 1 parcel).")


# ================================================================== slide 3: differentiators
def _cell(s, tbl, i, j, paras, fill, align="c"):
    c = tbl.cell(i, j)
    c.fill.solid()
    c.fill.fore_color.rgb = B.rgb(fill)
    c.margin_left = c.margin_right = Pt(6)
    c.margin_top = c.margin_bottom = Pt(1)
    c.vertical_anchor = MSO_ANCHOR.MIDDLE
    text(s, 0, 0, 0, 0, paras, size=BODY, color=INK, align=align, spacing=1.0, shape=c)
    tcPr = c._tc.get_or_add_tcPr()
    for k, tag in enumerate(("a:lnL", "a:lnR", "a:lnT", "a:lnB")):
        ln = tcPr.makeelement(qn(tag), {"w": "9525"})
        sf = ln.makeelement(qn("a:solidFill"), {})
        clr = sf.makeelement(qn("a:srgbClr"), {"val": "D5D8DB"})
        sf.append(clr); ln.append(sf); tcPr.insert(k, ln)


def diff(s):
    header(s, "What unique features and advantages set the idea apart from similar solutions?",
           [("Four designs, same faults. ", {}), ("Only PACT keeps both sides of a split working.", {"color": DEEP})])
    rail(s, {1, 2, 3})
    cols = [("Central hub", "no standby"), ("Leader vote", "drones elect a hub"), ("Neighbour", "auction, no fence"),
            ("PACT", "ours")]
    rows = [("On time, hub dies", [("N", "44.7%"), ("Y", "71.4%"), ("Y", "73.1%"), ("Y", "72.5%")]),
            ("Duplicates, radio split", [("-", "not run"), ("-", "0, shared board*"), ("N", "3.7–17.8"), ("Y", "0 / 180 runs")]),
            ("Cut-off side keeps working", [("-", "no hub"), ("N", "0 claims"), ("Y", ""), ("Y", "STRICT / OPT.")]),
            ("Delivered / on time, split", [("-", "not run"), ("-", "25.4 / 86%"), ("-", "28.8 + dups"), ("Y", "28.8–31.4 / 77–81%")]),
            ("Duplicates, 48 drones", [("-", "stalled"), ("-", "not run"), ("N", "10.4 / run"), ("Y", "0")])]
    costs = [("one server, one outage", RED, RTINT), ("stalls in a split", RED, RTINT), ("correctness", RED, RTINT),
             ("radio traffic", VIOLET, VTINT)]
    TW = 648
    cw0 = 190
    cw = (TW - cw0) / 4
    rh = 48
    tbl = s.shapes.add_table(len(rows) + 2, 5, Pt(L), Pt(TOP), Pt(TW), Pt(rh * (len(rows) + 2))).table
    tp = tbl._tbl.tblPr
    for a in ("firstRow", "bandRow"):
        tp.set(a, "0")
    st = tp.find(qn("a:tableStyleId"))
    if st is not None:
        tp.remove(st)
    tbl.columns[0].width = Pt(cw0)
    for j in range(1, 5):
        tbl.columns[j].width = Pt(cw)
    for i in range(len(rows) + 2):
        tbl.rows[i].height = Pt(rh)
    _cell(s, tbl, 0, 0, [[("Same maps and faults", {"size": LBL})]], WHITE, "l")
    for j, (n, sub) in enumerate(cols, start=1):
        _cell(s, tbl, 0, j, [[(n, {"bold": True, "size": 14})], [(sub, {"size": LBL})]], LIME if n == "PACT" else WHITE)
    sym = {"Y": ("✓", DEEP), "N": ("✗", RED), "-": ("", INK)}
    for i, (lab, vals) in enumerate(rows, start=1):
        band = WHITE if i % 2 else SOFT
        _cell(s, tbl, i, 0, [[(lab, {"bold": True, "size": BODY})]], band, "l")
        for j, (k, note) in enumerate(vals, start=1):
            g, c = sym[k]
            if k == "-":
                paras = [[(note, {"size": LBL, "italic": True})]]
            else:
                paras = [[((g + " " + note).strip(), {"bold": True, "size": 14 if note else 17, "color": c})]]
            _cell(s, tbl, i, j, paras, TINT if j == 4 else band)
    last = len(rows) + 1
    _cell(s, tbl, last, 0, [[("What it costs", {"bold": True, "size": BODY})]], WHITE, "l")
    for j, (g, c, f) in enumerate(costs, start=1):
        _cell(s, tbl, last, j, [[(g, {"bold": True, "size": LBL, "color": c})]], f)
    text(s, L, TOP + rh * (len(rows) + 2) + 4, TW, 34, "*Leader vote claims through one board both sides can reach, so its 0 "
                                                     "is by construction. Leader vote is on time more often, but only its majority side delivers. PACT figures: STRICT and OPT. policies.",
         size=LBL, color=INK, spacing=1.0)
    RX, RW = L + TW + 10, R - (L + TW + 10)
    box(s, RX, TOP, RW, 196, fill=VTINT, radius=8)
    sec(s, RX + 12, TOP + 6, RW - 24, "The price we pay", VIOLET)
    text(s, RX + 12, TOP + 24, RW - 24, 44, [[("77–122", {"bold": True, "size": 34, "color": VIOLET})]], anchor="m")
    text(s, RX + 12, TOP + 68, RW - 24, 18, [[("msgs / drone / min", {"bold": True})]], size=BODY, color=INK)
    text(s, RX + 12, TOP + 92, RW - 24, 100, [[("· bytes grow with fleet size", {})], [("· depots need a backhaul link", {})],
                                              [("· still 1.3–2.4× less than a leader vote", {})]],
         size=BODY, color=INK, spacing=1.1, after=3)
    y2 = TOP + 204
    ph = BOT - y2 - 62
    picture(s, "rl_phc.jpg", RX, y2, RW, ph, focus=(0.5, 0.55), radius=8)
    label_box(s, RX, y2 + ph + 6, RW, 56, [[("For an operator: no hub to run", {"bold": True, "color": DEEP})],
                                          [("saves about ₹73,400 a year; safety layer untouched", {})]], TINT, INK, size=LBL,
              radius=8, align="l", inset=10)
    sources(s, "github.com/MrNK2107/PACT/results (summary, sweep_leader, sweep_nofence, scale) · hub cost: AWS EC2 t3.medium ×2, Mumbai, "
               "$0.0448/h, ₹93.5/$")
    notes(s, "Read each row as one moment of the night. Leader vote (Raft-style hub election over the radio, ideal routing "
             "assumed in its favour) ties PACT when the hub dies (71.4% vs 72.5%) but its cut-off side makes 0 claims in a "
             "split and it delivers 25.4 vs PACT's 31.4 in the split run, at 1.3-2.4x the radio. The neighbour auction "
             "double-delivers in splits (3.7-17.8 per run) and as the fleet grows (10.4 per run at 48 drones). PACT's price: "
             "77-122 msgs/drone/min (beacons excluded); bytes per drone grow 1.2 -> 6.6 KB/s from 6 to 48 drones.")


# ================================================================== slide 4: prototype
def proto(s):
    header(s, "Share a video of the prototype in operation, or pictures of its unique features.",
           [("It runs: ", {}), ("1,700+ simulator runs, a ROS 2 build and PX4 SITL.", {"color": DEEP})])
    rail(s, {1, 2, 3}, caption="TESTED")
    X, Y, VW = L, TOP, 452
    VH = VW * 9 / 16
    box(s, X - 3, Y - 3, VW + 6, VH + 6, fill=INK, radius=8)
    if os.path.exists(VIDEO):
        s.shapes.add_movie(VIDEO, Pt(X), Pt(Y), Pt(VW), Pt(VH), poster_frame_image=os.path.join(B.IMG, "pr_poster_hub.jpg"),
                           mime_type="video/mp4")
    else:
        picture(s, "pr_poster_hub.jpg", X, Y, VW, VH)
    cy = Y + VH + 8
    text(s, X, cy, VW, 18, [[("65 s demo · click to play", {"bold": True, "color": DEEP})]], size=BODY, anchor="m")
    cues = [("0:19", "Hub killed", RED), ("0:29", "PACT goes on", DEEP), ("0:40", "Split: 0 dup.", VIOLET)]
    cw = (VW - 2 * 8) / 3
    for i, (t, d, c) in enumerate(cues):
        x = X + i * (cw + 8)
        f, tc = chip_colors(c)
        label_box(s, x, cy + 24, 50, 24, [[(t, {"bold": True})]], f, tc, size=LBL, radius=12, inset=1)
        text(s, x + 54, cy + 24, cw - 54, 24, d, size=BODY, color=INK, anchor="m")
    text(s, X, cy + 54, VW, 20, [[("Code and full video: ", {}),
                                  ("github.com/MrNK2107/PACT", {"bold": True, "color": DEEP, "link": REPO})]], size=BODY,
         color=INK, anchor="m")
    RX = L + VW + 12
    RW = R - RX
    hA = 124
    still(s, "pr_hubkill.jpg", RX, Y, RW, hA)
    label_box(s, RX + 8, Y + hA - 30, 200, 24, [[("CENTRAL HUB · 7 delivered", {"bold": True})]], RED, WHITE, size=LBL, radius=12)
    label_box(s, RX + RW / 2 + 8, Y + hA - 30, 180, 24, [[("PACT · 18 delivered", {"bold": True})]], LIME, INK, size=LBL, radius=12)
    text(s, RX, Y + hA + 4, RW, 20, "Hub killed: 12 drones, same seed, side by side.", size=BODY, color=INK, anchor="m")
    yB = Y + hA + 30
    wB = (RW - 10) / 2
    hB = 138
    still(s, "pr_split_full.jpg", RX, yB, wB, hB, focus=(0.5, 0.3))
    label_box(s, RX + 6, yB + 6, 130, 24, [[("RADIO SPLIT", {"bold": True})]], VIOLET, WHITE, size=LBL, radius=12)
    text(s, RX, yB + hB + 4, wB, 36, "6 drones split 3 | 3: both sides work, 0 duplicates.", size=BODY, color=INK, spacing=1.0)
    ax = RX + wB + 10
    box(s, ax - 2, yB - 2, wB + 4, hB + 4, fill=INK, radius=7)
    text(s, ax + 10, yB + 6, wB - 20, 18, [[("AeroPACT · ROS 2, kinematic", {"bold": True})]], size=BODY, color=LIME)
    text(s, ax + 10, yB + 26, wB - 20, 16, "on time: healthy → hub dies", size=LBL, color="E6E6E6")
    hbar(s, ax + 10, yB + 54, wB - 20, "Central", 20, 100, SOFTRED, "59→20%", lab_w=62)
    hbar(s, ax + 10, yB + 80, wB - 20, "PACT", 67, 100, LIME, "70→67%", lab_w=62, lab_color=LIME)
    text(s, ax + 10, yB + 104, wB - 20, 30, "45 / 45 runs held every invariant", size=LBL, color=LIME)
    text(s, ax, yB + hB + 4, wB, 36, "PX4 SITL: 4 autopilots, 6 / 6 delivered.", size=BODY,
         color=INK, spacing=1.0)
    by = BOT - 36
    box(s, L, by, W_, 36, fill=TINT, radius=8)
    items = [("Simulator", "444 tests · 75 / 75 scenarios"), ("AeroPACT", "692 tests · 9 / 9 · 4 / 4 PX4"),
             ("Limit", "no real flights yet")]
    iw = W_ / 3
    for i, (t, d) in enumerate(items):
        text(s, L + i * iw, by, iw, 36, [[(t + "  ", {"bold": True, "color": RED if i == 2 else DEEP}), (d, {})]],
             size=BODY, color=INK, align="c", anchor="m")
    sources(s, "github.com/MrNK2107/PACT: results/summary.md, results/sweep · aeropact/README.md · demo video")
    notes(s, "Each moment of the slide 2 story is its own seeded scenario; no single run is that whole night. Video: hub "
             "killed at 0:19, radio split at 0:40. AeroPACT runs the full ROS 2 graph on a kinematic backend (6 drones, 5 "
             "seeds): central planner 59 -> 20% on time when the hub dies, PACT 70 -> 67%. PX4 v1.16 SITL with 4 x500 "
             "airframes: 6/6 delivered; a motor cut is declared failed before the job is re-offered.")


# ================================================================== slide 5: future
def future(s):
    header(s, "Future features or improvements, with measurable targets in a defined timeframe.",
           [("Next: from simulator to real drones, ", {}), ("each step with a number to hit.", {"color": DEEP})])
    phases = [("DONE · NOV 2026", "Software", "Two builds, 1,700+ runs", "0 duplicates", True),
              ("DEC 2026 – FEB 2027", "Hardware in loop", "PACT on Pi 5 + ESP32", "≤ 0.2 Mbit/s per channel", False),
              ("MAR – JUN 2027", "Indoor flights", "4–6 drones, live faults", "0 dup · 0 loss of sep.", False),
              ("JUL – DEC 2027", "Outdoor pilot", "4 km hospital route", "200 deliveries", False)]
    pw, g, ph = (W_ - 3 * 8) / 4, 8, 118
    for i, (when, t, d, tgt, done) in enumerate(phases):
        x = L + i * (pw + g)
        box(s, x, TOP, pw, ph, fill=TINT if done else WHITE, line=LIME if done else LINE, lw=1.2, radius=8)
        text(s, x + 12, TOP + 6, pw - 24, 16, [[(when, {"bold": True})]], size=LBL, color=DEEP, anchor="m")
        text(s, x + 12, TOP + 24, pw - 24, 24, [[(t, {"bold": True})]], size=16, color=INK, anchor="m")
        text(s, x + 12, TOP + 50, pw - 24, 20, d, size=BODY, color=INK, anchor="m")
        label_box(s, x + 10, TOP + ph - 34, pw - 20, 26, [[(tgt, {"bold": True})]], LIME if done else TINT,
                  INK if done else DEEP, size=BODY, radius=6, inset=4)
    Y = TOP + ph + 8
    PWd = 330
    picture(s, "rl_lab.jpg", L, Y, PWd, BOT - Y, focus=(0.55, 0.55), radius=8)
    label_box(s, L + 8, Y + 8, 250, 24, [[("Phase 2 rig · AI-generated concept", {"bold": True})]], INK, LIME, size=LBL, radius=12)
    label_box(s, L + 8, BOT - 60, PWd - 16, 52, [[("Kit per drone ₹17,218", {"bold": True, "color": DEEP, "size": 14})],
                                                 [("Pi 5 + ESP32-S3; airframes extra", {})]], WHITE, INK, size=LBL, radius=6,
              line=DEEP, align="l", inset=8)
    # features we will add, each with its phase and target
    RX, RW = L + PWd + 10, R - (L + PWd + 10)
    box(s, RX, Y, RW, BOT - Y, fill=WHITE, line=LINE, radius=8)
    sec(s, RX + 12, Y + 6, RW - 24, "Features we will add · each with a target")
    feats = [("Delta gossip", "PH 1", "send only changes to the job board", "≤ 0.2 Mbit/s per radio channel at 48 drones (today 2.5)"),
             ("Latency-tolerant leases", "PH 1", "renew leases by expected delay", "≥ 60% on time at 25 s latency (today 28%)"),
             ("Depot failover", "PH 1", "depots mirror their parcel locks", "0 parcels lost in a depot crash"),
             ("Relay drone", "PH 2", "an idle drone bridges a radio split", "heal splits within 60 s"),
             ("Wind-aware bids", "PH 3", "energy check uses live wind", "0 battery-reserve breaches")]
    fh = (BOT - Y - 30) / len(feats)
    for i, (t, ph_, d, tgt) in enumerate(feats):
        yy = Y + 26 + i * fh
        if i:
            box(s, RX + 12, yy - 2, RW - 24, 0.6, fill=LINE)
        label_box(s, RX + 12, yy + 6, 48, 20, [[(ph_, {"bold": True})]], DEEP, WHITE, size=LBL, radius=10, inset=1)
        text(s, RX + 68, yy, 220, fh - 2, [[(t, {"bold": True, "size": 14})]], color=INK, anchor="m")
        label_box(s, RX + 296, yy + 5, RW - 308, fh - 12, [[(tgt, {"bold": True})]], TINT, DEEP, size=LBL, radius=6,
                  align="l", inset=8)
    sources(s, "kit: robu.in · probots.co.in · computechstore.in · zbotic.in · indianhobbycenter.com (20 Nov 2026) · "
               "ESP-NOW: docs.espressif.com · github.com/MrNK2107/PACT/results")
    notes(s, "Four dated phases, each with one target; then the features we will build, each tied to a phase and a number. "
             "The radio target is per radio channel: ESP-NOW runs at 1 Mbit/s nominal and Espressif measured about 214 kbit/s "
             "open air, while our 48-drone fleet on one map sends about 2.5 Mbit/s today (results/scale), so delta gossip and "
             "splitting the fleet across channels/neighbourhoods are the Phase 1 work. Latency-tolerant leases answer our own "
             "finding that 25 s message delays drop on-time to 28% (results/faults_lock). Phase 2: 4-6 quadcopters in a netted "
             "cage, hub killed and radio cut live, 0 duplicates and 0 loss of separation. Phase 3: a 4 km campus or hospital "
             "route with a partner under DGCA rules. Companion kit per drone: Pi 5 Rs 13,409 + ESP32-S3 Rs 1,299 + microSD, "
             "regulator, cooler Rs 2,510 = Rs 17,218 (incl. GST, 20 Nov 2026); airframes and flight controllers extra. The rig "
             "image is an AI-generated concept.")


# ================================================================== slide 6: technical
def technical(s):
    header(s, "The research behind the idea, then the analysis, findings or insights, with charts.",
           [("Proven research, rebuilt for drones, ", {}), ("tested in 1,700+ seeded runs.", {"color": DEEP})])
    rail(s, {0, 1, 2, 3, 4})
    # 1 research
    AW = 268
    box(s, L, TOP, AW, BOT - TOP, fill=WHITE, line=LINE, radius=8)
    sec(s, L + 12, TOP + 6, AW - 24, "1  Research we build on")
    refs = [("Market auctions", "Choi 2009", "drones bid for jobs"),
            ("Leases", "Gray & Cheriton 1989", "a silent owner stops itself"),
            ("Fencing tokens", "Kleppmann 2017", "the depot lock"),
            ("CRDTs", "Shapiro 2011", "one shared job board, no server"),
            ("φ-accrual + peer probes", "Hayashibara 2004", "a lost drone in 3.7 s"),
            ("TLA+ model check", "Lamport 2002", "201 M states, 0 errors (bounded)")]
    rh = (BOT - TOP - 30) / len(refs)
    for i, (n, who, gives) in enumerate(refs):
        yy = TOP + 26 + i * rh
        if i:
            box(s, L + 12, yy - 2, AW - 24, 0.6, fill=LINE)
        text(s, L + 12, yy, AW - 24, rh - 2, [[(n, {"bold": True, "size": BODY}), ("  " + who, {"size": LBL})],
                                             [("→ " + gives, {"bold": True, "color": DEEP, "size": LBL})]],
             color=INK, spacing=1.0, anchor="m")
    # 2 findings
    FX = L + AW + 8
    FW = 466
    box(s, FX, TOP, FW, BOT - TOP, fill=INK, radius=10)
    cx, cw = FX + 14, FW - 28
    text(s, cx, TOP + 4, cw, 20, [[("2  FINDINGS", {"bold": True, "color": LIME}), ("   simulator, 30 seeds", {"color": "E6E6E6"})]],
         size=LBL, anchor="m")
    charts = [("Duplicates per run, radio split", [("Neighbour auction", 17.8, 18, SOFTRED, "17.8"),
                                                   ("PACT, 180 runs", 0, 18, LIME, "0")]),
              ("On-time drop when the hub dies", [("Central hub", 29.8, 30, SOFTRED, "−29.8"),
                                                  ("Leader vote", 3.1, 30, GREYBAR, "−3.1"),
                                                  ("PACT", 0, 30, LIME, "0")]),
              ("Claims by the cut-off side, 4 | 4 split", [("Leader vote", 0, 8, SOFTRED, "0"),
                                                          ("PACT (STRICT)", 8.0, 8, LIME, "8")]),
              ("Frozen drone, 90–120 s pause: duplicates (60 runs)", [("Depot lock off", 12, 12, SOFTRED, "12"),
                                                           ("Depot lock on", 0, 12, LIME, "0")])]
    yy = TOP + 28
    for title, bars in charts:
        text(s, cx, yy, cw, 18, [[(title, {"bold": True})]], size=BODY, color=WHITE, anchor="m")
        for k, (lab, v, vm, c, t) in enumerate(bars):
            hbar(s, cx, yy + 22 + k * 19, cw, lab, v, vm, c, t, lab_color=LIME if c == LIME else "E6E6E6")
        yy += 22 + len(bars) * 19 + 6
    text(s, cx, yy - 4, cw, 16, "cost: 4.4 refused sorties/run · skew or delay: 0 dup.", size=LBL,
         color="E6E6E6", anchor="m")
    yy += 16
    text(s, cx, yy, cw, 18, [[("Fleet 6 → 48 drones (one map, 10 seeds)", {"bold": True})]], size=BODY, color=WHITE, anchor="m")
    text(s, cx, yy + 20, cw, 20, [[("radio, whole fleet  ", {}), ("7 → 316 KB/s", {"bold": True, "color": SOFTVIO}),
                                  ("   ·   PACT duplicates  ", {}), ("0", {"bold": True, "color": LIME})]],
         size=LBL, color="E6E6E6", anchor="m")
    # 3 reports
    QX = FX + FW + 8
    QW = R - QX
    box(s, QX, TOP, QW, BOT - TOP, fill=WHITE, line=LINE, radius=8)
    sec(s, QX + 10, TOP + 6, QW - 20, "3  Reports · scan")
    links = [("qr_repo.png", "Code", REPO), ("qr_video.png", "Demo video", VIDEO_URL), ("qr_docs.png", "Reports", DOCS_URL)]
    qs = 66
    for i, (img, t, url) in enumerate(links):
        yy = TOP + 26 + i * (qs + 24)
        q = picture(s, img, QX + (QW - qs) / 2, yy, qs, qs)
        q.click_action.hyperlink.address = url
        text(s, QX + 6, yy + qs + 2, QW - 12, 20, [[(t, {"bold": True, "link": url})]], size=BODY, color=DEEP, align="c",
             anchor="m")
    ly = TOP + 26 + 3 * (qs + 24)
    box(s, QX + 8, ly, QW - 16, BOT - ly - 8, fill=RTINT, radius=6)
    text(s, QX + 14, ly + 2, QW - 28, BOT - ly - 12, [[("Limits", {"bold": True, "color": RED})],
                                                      [("simulation only · radio ~N² · 2 near-misses · 28% on time at 25 s delay", {})]],
         size=LBL, color=INK, spacing=1.0, anchor="m")
    sources(s, "Choi 2009 (IEEE T-RO) · Gray & Cheriton 1989 (SOSP) · Kleppmann 2017 (DDIA) · Shapiro 2011 · Hayashibara 2004 · "
               "Lamport 2002 · github.com/MrNK2107/PACT/results")
    notes(s, "Three parts, in KPIT's order. 1 Research: each idea and what PACT uses it for. How it works, for questions: "
             "drones bid every 2 s (priority, deadline, distance, energy; ties to the lower drone ID); a claim is an epoch "
             "plus a 20 s lease renewed every 5 s; a silent owner stops at lease end and the depot re-opens only after "
             "lease x 1.02 + 2 s; the depot hands a parcel only to the newest epoch; peers probe and declare a silent drone "
             "lost in 3.7 s (median), and its parcel is re-ordered; a separate safety layer (separation, geofence) never "
             "imports coordination code. 2 Findings: splits 17.8 vs 0 duplicates; hub loss -29.8 pts for the central hub, "
             "-3.1 for a leader vote, 0 for PACT; in a 4|4 split the leader vote's sides make 0 claims, PACT's about 8; a "
             "stalled drone causes 12 duplicates without the lock, 0 with it; scaling to 48 drones keeps 0 duplicates but "
             "radio grows to 316 KB/s fleet-wide. TLA+: bounded (2 drones, 1 parcel), 201 M states, 0 violations. Limits: "
             "simulation and SITL only; 2 split runs logged one loss of separation each. 3 Reports: scan for code, video "
             "and the four reports.")


def _plain(fn):
    def run(s):
        fn(s)
        def fix(tf):
            for para in tf.paragraphs:
                for r in para.runs:
                    x = r.text
                    if x.startswith("· "):
                        x = x[2:]
                    x = x.replace(" · ", ", ").replace("·", ",").replace("—", "-").replace("–", "-").replace("†", "")
                    r.text = x
        for sh in s.shapes:
            if sh.has_text_frame:
                fix(sh.text_frame)
            if sh.has_table:
                for row in sh.table.rows:
                    for c in row.cells:
                        fix(c.text_frame)
    return run


innovation, diff, proto, future, technical = map(_plain, (innovation, diff, proto, future, technical))

SLIDES = [("What is the innovation in your idea?", innovation),
          ("Key Differentiators:", diff),
          ("Prototype/Proof of concept", proto),
          ("Future Plans/potential next steps ", future),
          ("Technical Details and Reports ", technical)]


def main():
    template = sys.argv[1] if len(sys.argv) > 1 else B.TEMPLATE
    scratch = OUT_FILE + ".building.pptx"
    shutil.copyfile(template, scratch)
    prs = Presentation(scratch)
    keep = set()
    for title, build in SLIDES:
        sl = find_slide(prs, title)
        clear_body(sl)
        build(sl)
        keep.add(sl.part)
    for el in list(prs.slides._sldIdLst):
        if prs.part.related_part(el.get(qn("r:id"))) not in keep:
            prs.part.drop_rel(el.get(qn("r:id")))
            prs.slides._sldIdLst.remove(el)
    prs.save(scratch)
    os.replace(scratch, OUT_FILE)
    print("saved", OUT_FILE)


if __name__ == "__main__":
    main()
