"""
v9: the v8 story deck rebuilt for reading from the back of the room. Hard type floor: body >= 11 pt, labels >= 10 pt,
headlines ~17 pt (slide = 960 x 540 pt). Fewer words per slide; detail moved to speaker notes.
Same evidence as v8 (results/summary.md, results/sweep/sweep.md, results/sweep_nofence/, results/scale/summary.md,
results/radiomap/summary.md, docs/formal/RESULTS.md, aeropact/README.md).
    python build_v9.py   (writes out/PACT_v9_review.pptx; build_final.py assembles the deck)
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

OUT_FILE = os.path.join(B.OUT, "PACT_v9_review.pptx")
VIDEO = os.path.join(B.OUT, "pact_demo_60s.mp4")
SOFT = "F7F8F7"
SOFTRED, SOFTVIO, GREYBAR, DARK2 = "E0675D", "A884FF", "8E949A", "34302F"
LBL = 10      # smallest text anywhere
BODY = 11.5   # body text

STORY = [("18:40", "Leaves the depot", INK, "rl_depot.jpg"),
         ("18:41", "Hub goes dark", RED, "rl_hubdark.jpg"),
         ("18:43", "Radio splits", VIOLET, "rl_rain.jpg"),
         ("18:46", "Carrier lands", RED, "rl_fail.jpg"),
         ("18:52", "Delivered once", DEEP, "rl_phc.jpg")]


# ------------------------------------------------------------------ shared furniture (large type)
def guide(s, q):
    text(s, 42, 44, 876, 16, [[("KPIT asks  ", {"bold": True, "color": DEEP, "size": LBL}),
                               (q, {"italic": True, "color": MUTED, "size": LBL})]])


def answer(s, runs, size=17):
    text(s, 42, 60, 876, 26, [runs], size=size, color=INK, bold=True)


def chip_colors(c):
    return (LIME, INK) if c == DEEP else (c, WHITE)


def story_rail(s, active, y=90, caption="J-0142"):
    text(s, 42, y, 70, 20, [[(caption, {"bold": True})]], size=LBL, color=DEEP, anchor="m")
    x0, g = 112, 6
    w = (918 - x0 - 4 * g) / 5
    line(s, x0 + 8, y + 10, 918 - 8, y + 10, color=LINE, w=1.5)
    for i, (t, name, c, _) in enumerate(STORY):
        x = x0 + i * (w + g)
        if i in active:
            f, tc = chip_colors(c)
            label_box(s, x, y, w, 20, [[(t + "  " + name, {"bold": True})]], f, tc, size=LBL, radius=10, inset=2)
        else:
            label_box(s, x, y, w, 20, t + "  " + name, WHITE, MUTED, size=LBL, radius=10, line=LINE, lw=0.75, inset=2)


def hbar(s, x, y, w, lab, value, vmax, color, vtxt, lab_w=120, h=11, lab_color="D6D9DC"):
    text(s, x, y - 3, lab_w, h + 6, lab, size=LBL, color=lab_color, anchor="m")
    bx = x + lab_w + 4
    bw = w - lab_w - 4 - 48
    box(s, bx, y, bw, h, fill=DARK2, radius=2)
    if value > 0:
        box(s, bx, y, max(3, bw * value / vmax), h, fill=color, radius=2)
    text(s, bx + bw + 4, y - 3, 44, h + 6, [[(vtxt, {"bold": True})]], size=10.5, color=color if color != GREYBAR else "D6D9DC",
         anchor="m", align="r")


def section(s, x, y, w, t, color=DEEP):
    text(s, x, y, w, 14, [[(t.upper(), {"bold": True})]], size=LBL, color=color)


# ================================================================== slide 2: innovation
def innovation(s):
    guide(s, "How is the idea innovative? Why is it best suited to the problem? What is unique in it?")
    answer(s, [("Removing the hub is easy. ", {}),
               ("Keeping one owner per parcel when the radio splits is the hard part.", {"color": DEEP})], size=16.5)
    text(s, 42, 88, 876, 16, [[("ONE MONSOON NIGHT  ", {"bold": True, "color": DEEP}),
                               ("J-0142 · insulin · Chennai hospital → health centre, 4 km  ", {"bold": True, "color": INK}),
                               ("· AI-generated photos; numbers from our simulator", {"color": INK})]], size=LBL, anchor="m")
    caps = [("A01 wins the bid. No dispatcher.", "auction every 2 s"),
            ("Hub dies. Drones keep deciding.", "72.5% vs 44.7% on time"),
            ("A01 cut off. J-0142 re-opens for A04.", "0 duplicates · 180 runs"),
            ("A02 lands. Its parcel is re-ordered.", "declared lost in 3.7 s"),
            ("Delivered once. A01 stands down.", "TLA+ (bounded): 0 errors")]
    Y, H, g = 108, 86, 7
    W = (876 - 4 * g) / 5
    for i, ((t, name, c, img), (cap, m)) in enumerate(zip(STORY, caps)):
        x = 42 + i * (W + g)
        picture(s, img, x, Y, W, H, focus=(0.5, 0.5) if i else (0.35, 0.6), radius=6)
        f, tc = chip_colors(c)
        label_box(s, x + 5, Y + 5, W - 10, 17, [[(t + "  " + name.upper(), {"bold": True})]], f, tc, size=LBL, radius=8,
                  inset=2)
        text(s, x, Y + H + 3, W, 30, cap, size=BODY, color=INK, spacing=1.0)
        label_box(s, x, Y + H + 34, W, 18, [[(m, {"bold": True})]], TINT, DEEP, size=10.5, radius=9, inset=2)

    section(s, 42, 254, 600, "What we added · both measured in simulation")
    # card 1: layered ownership, as an epoch hand-off timeline
    CX, CY, CW, CH = 42, 270, 560, 182
    box(s, CX, CY, CW, CH, fill=WHITE, line=LINE, radius=8)
    box(s, CX, CY, 5, CH, fill=DEEP)
    text(s, CX + 14, CY + 6, CW - 28, 20, [[("1  Ownership that survives a split", {"bold": True})]], size=14, color=INK)
    text(s, CX + 14, CY + 27, CW - 28, 18, "Open jobs only · leases stop cut-off owners · a depot lock for stalled drones.", size=BODY, color=INK)
    lx, ly, lh, gap = CX + 14, CY + 52, 20, 26
    box(s, 204, ly - 3, 86, 3 * gap - 4, fill=VTINT, radius=4)
    for k, n in enumerate(["A01", "Depot", "A04"]):
        text(s, lx, ly + k * gap, 46, lh, [[(n, {"bold": True})]], size=BODY, color=INK, anchor="m")
    r0, r1, r2 = ly, ly + gap, ly + 2 * gap
    label_box(s, 104, r0, 96, lh, "epoch 1", TINT, DEEP, size=LBL, radius=4, inset=2)
    label_box(s, 208, r0, 78, lh, "silent", GREY, MUTED, size=LBL, radius=4, inset=1)
    label_box(s, 292, r0, 106, lh, "stops itself", RTINT, RED, size=LBL, radius=4, inset=1)
    label_box(s, 404, r0, 186, lh, [[("sees epoch 2, stands down", {"bold": True})]], GREY, INK, size=LBL, radius=4, inset=1)
    label_box(s, 104, r1, 96, lh, "parcel waits", GREY, INK, size=LBL, radius=4, inset=1)
    label_box(s, 208, r1, 190, lh, "re-opens at epoch 2", TINT, DEEP, size=LBL, radius=4, inset=1)
    label_box(s, 404, r1, 186, lh, [[("gives only to epoch 2 ✓", {"bold": True})]], LIME, INK, size=LBL, radius=4, inset=1)
    label_box(s, 292, r2, 106, lh, [[("claims epoch 2", {"bold": True})]], DEEP, WHITE, size=LBL, radius=4, inset=1)
    label_box(s, 404, r2, 186, lh, "collects and delivers", TINT, DEEP, size=LBL, radius=4, inset=1)
    text(s, 204, ly + 3 * gap - 6, 86, 14, [[("radio split", {"bold": True})]], size=LBL, color=VIOLET, align="c")
    label_box(s, CX + 14, CY + CH - 26, CW - 28, 20,
              [[("0 duplicates in 180 split runs", {"bold": True}), ("  ·  stalled drone: lock stops 12 duplicates", {})]],
              TINT, DEEP, size=BODY, radius=10, align="l", inset=8)

    # card 2: planned silence
    PX, PW = 612, 306
    box(s, PX, CY, PW, CH, fill=WHITE, line=LINE, radius=8)
    box(s, PX, CY, 5, CH, fill=VIOLET)
    text(s, PX + 14, CY + 6, PW - 28, 20, [[("2  Planned silence · new", {"bold": True})]], size=14, color=INK)
    text(s, PX + 14, CY + 27, PW - 28, 48, "Drones learn the radio dead zones and size each lease to cover the silence, "
                                           "so quiet is not mistaken for a crash.", size=BODY, color=INK, spacing=1.03)
    text(s, PX + 14, CY + 82, PW - 28, 40, [[("14.3 → 6.3", {"bold": True, "size": 26, "color": VIOLET})]], anchor="m")
    text(s, PX + 14, CY + 122, PW - 28, 30, "false failovers per run in radio canyons (−56%)", size=BODY, color=INK)
    text(s, 42, 458, 876, 20, [[("Built on: ", {"bold": True, "color": INK}),
                                ("auctions, CRDTs, leases, fencing tokens.  ", {"color": MUTED}),
                                ("Ours: ", {"bold": True, "color": DEEP}),
                                ("leases sized from a learned radio map, and layered ownership locked at the hand-off.", {})]],
         size=LBL, color=INK, anchor="m")
    notes(s, "Tell the night left to right: A01 is sent to collect J-0142 (18:40); the hub dies (18:41) and the fleet keeps "
             "deciding; the radio cuts A01 off before pickup (18:43), its lease runs out, the depot re-opens J-0142 at epoch 2 "
             "and A04 claims it; elsewhere A02 is lost with a different parcel, which is re-ordered (18:46); J-0142 is "
             "delivered once (18:52). Card 1: three layers. In 1,380 runs the depot never had to refuse a pickup, and a "
             "same-stack run with the lock off is identical, so leases and the split rule do the work; TLA+ shows the lock "
             "is still needed under clock drift and delayed messages (bounded model, 2 drones, 1 parcel: 201 M states, "
             "0 violations; without the lock a double hand-off in 9 steps). Fault injection (Decision 27): when a drone stalls "
             "(silent, its lease clock nearly stopped, 90-120 s), PACT without the lock double-delivered 12 times in 60 runs; "
             "with the lock 0, the depot refusing 4-5 stale pickups per run. Clock skew and 25 s message delays caused no "
             "duplicates either way. Photos are AI-generated illustrations.")


# ================================================================== slide 3: differentiators
def _cell(s, tbl, i, j, paras, fill, align="c"):
    c = tbl.cell(i, j)
    c.fill.solid()
    c.fill.fore_color.rgb = B.rgb(fill)
    c.margin_left = c.margin_right = Pt(5)
    c.margin_top = c.margin_bottom = Pt(1)
    c.vertical_anchor = MSO_ANCHOR.MIDDLE
    text(s, 0, 0, 0, 0, paras, size=BODY, color=INK, align=align, spacing=1.0, shape=c)
    tcPr = c._tc.get_or_add_tcPr()
    for k, tag in enumerate(("a:lnL", "a:lnR", "a:lnT", "a:lnB")):
        ln = tcPr.makeelement(qn(tag), {"w": "9525"})
        sf = ln.makeelement(qn("a:solidFill"), {})
        clr = sf.makeelement(qn("a:srgbClr"), {"val": "D5D8DB"})
        sf.append(clr); ln.append(sf); tcPr.insert(k, ln)


def matrix(s, x, y, w, rows, cols, costs):
    cw0 = 168
    cw = (w - cw0) / len(cols)
    rh, hh = 38, 38
    tbl = s.shapes.add_table(len(rows) + 2, len(cols) + 1, Pt(x), Pt(y), Pt(w), Pt(hh + rh * (len(rows) + 1))).table
    tp = tbl._tbl.tblPr
    for a in ("firstRow", "bandRow"):
        tp.set(a, "0")
    st = tp.find(qn("a:tableStyleId"))
    if st is not None:
        tp.remove(st)
    tbl.columns[0].width = Pt(cw0)
    for j in range(1, len(cols) + 1):
        tbl.columns[j].width = Pt(cw)
    for i in range(len(rows) + 2):
        tbl.rows[i].height = Pt(hh if i == 0 else rh)
    _cell(s, tbl, 0, 0, [[("Same maps and faults", {"size": LBL, "color": MUTED})]], WHITE, "l")
    for j, (n, sub) in enumerate(cols, start=1):
        pact = n == "PACT"
        _cell(s, tbl, 0, j, [[(n, {"bold": True, "size": BODY})], [(sub, {"size": LBL, "color": INK if pact else MUTED})]],
              LIME if pact else WHITE)
    sym = {"Y": ("✓", DEEP), "N": ("✗", RED), "-": ("", MUTED)}
    for i, (t, tc, lab, vals) in enumerate(rows, start=1):
        band = WHITE if i % 2 else SOFT
        _cell(s, tbl, i, 0, [[(t, {"bold": True, "size": LBL, "color": tc})], [(lab, {"bold": True, "size": BODY})]], band, "l")
        for j, (k, note) in enumerate(vals, start=1):
            g, c = sym[k]
            if k == "-":
                paras = [[(note, {"size": LBL, "color": MUTED, "italic": True})]]
            else:
                paras = [[((g + " " + note).strip(), {"bold": True, "size": BODY if note else 14, "color": c})]]
            _cell(s, tbl, i, j, paras, TINT if j == len(cols) else band)
    last = len(rows) + 1
    _cell(s, tbl, last, 0, [[("What it costs", {"bold": True, "size": BODY})]], WHITE, "l")
    for j, (g, c, f) in enumerate(costs, start=1):
        _cell(s, tbl, last, j, [[(g, {"bold": True, "size": LBL, "color": c})]], f)
    return hh + rh * (len(rows) + 1)


def diff(s):
    guide(s, "What unique features and advantages set the idea apart from similar solutions?")
    answer(s, [("Same night, four fleets. ", {}), (LEADER["headline"], {"color": DEEP})], size=17)
    story_rail(s, {1, 2, 3})
    cols = [("Central hub", "no standby"), ("Leader vote", "drones elect a hub"), ("Neighbour", "auction, no fence"),
            ("PACT", "ours")]
    rows = [("18:41", RED, "On time, hub dies", [("N", "44.7%"), ("Y", LEADER["hub_ontime"]), ("Y", "73.1%"), ("Y", "72.5%")]),
            ("18:43", VIOLET, "Duplicates in a split", [("-", "not run"), LEADER["split_dup_cell"], ("N", "3.7–17.8"), ("Y", "0 / 180 runs")]),
            ("18:43", VIOLET, "Cut-off side keeps working", [("-", "no hub"), LEADER["minority_cell"], ("Y", ""), ("Y", "STRICT / OPT.")]),
            ("18:43", VIOLET, "Delivered, split run", [("-", "not run"), ("N", "25.4"), ("-", "28.8 + dups"), ("Y", "31.4")]),
            ("× 4 fleet", INK, "Duplicates, 48 drones", [("-", "stalled"), ("-", "not run"), ("N", "10.4 / run"), ("Y", "0")])]
    costs = [("one server, one outage", RED, RTINT), (LEADER["cost"], RED, RTINT), ("correctness", RED, RTINT),
             ("radio traffic", VIOLET, VTINT)]
    h = matrix(s, 42, 118, 590, rows, cols, costs)
    text(s, 42, 118 + h + 6, 590, 34, "Simulator, 30 seeds. *Leader vote claims through one shared board both sides can reach, so its 0 is by "
                                      "construction. Neighbour auction: no shared board, no fence.", size=LBL, color=INK, spacing=1.02)
    RX, RW = 646, 272
    box(s, RX, 118, RW, 196, fill=VTINT, radius=8)
    section(s, RX + 12, 126, RW - 24, "The price we pay", VIOLET)
    text(s, RX + 12, 142, RW - 24, 36, [[("77–122", {"bold": True, "size": 28, "color": VIOLET})]], anchor="m")
    text(s, RX + 12, 178, RW - 24, 18, [[("msgs / drone / min", {"bold": True})]], size=BODY, color=INK)
    text(s, RX + 12, 200, RW - 24, 110, [[("· 1.8–2.5 KB/s per drone", {})], [("· bytes grow with fleet size", {})],
                                         [("· depots need a backhaul link", {})], [("· still 1.3–2.4× less than a leader vote", {})]],
         size=BODY, color=INK, spacing=1.1, after=2)
    box(s, RX, 322, RW, 156, fill=TINT, radius=8)
    section(s, RX + 12, 330, RW - 24, "Why an operator picks it")
    text(s, RX + 12, 348, RW - 24, 126, [[("No hub to run: ", {"bold": True}), ("a hot-standby hub costs ≈ ₹73,400 a year.", {})],
                                         [("Safety untouched: ", {"bold": True}), ("runs beside PX4; the safety layer never "
                                                                                    "imports coordination code.", {})]],
         size=BODY, color=INK, spacing=1.05, after=8)
    notes(s, "Read each row as one moment of the night. " + LEADER["notes"] + " The neighbour auction double-delivers in a split "
             "(3.7-17.8 per run) and more as the fleet grows (10.4 per run at 48 drones, no split). Every baseline waits a "
             "fixed 60 s before declaring a lost drone (our setting); after detection all re-claim in 5.6-11.5 s. A same-stack "
             "ablation (PACT with the depot lock off) gives identical runs. Price: 77-122 msgs/drone/min (beacons excluded), "
             "1.2 -> 6.6 KB/s per drone from 6 to 48 drones. Hub cost: 2 x AWS EC2 t3.medium Mumbai, $0.0448/h, Rs 93.5/$.")


# ================================================================== slide 4: prototype
def still(s, img, x, y, w, h, focus=(0.5, 0.5)):
    box(s, x - 2, y - 2, w + 4, h + 4, fill=INK, radius=7)
    picture(s, img, x, y, w, h, focus=focus, radius=6)


def proto(s):
    guide(s, "Share a video of the prototype in operation, or pictures of its unique features.")
    answer(s, [("It runs: ", {}), ("1,380 simulator runs, a ROS 2 build and PX4 SITL.", {"color": DEEP})], size=17)
    story_rail(s, {1, 2, 3}, caption="TESTED")
    X, Y, W = 42, 118, 400
    H = W * 9 / 16
    box(s, X - 3, Y - 3, W + 6, H + 6, fill=INK, radius=8)
    if os.path.exists(VIDEO):
        s.shapes.add_movie(VIDEO, Pt(X), Pt(Y), Pt(W), Pt(H), poster_frame_image=os.path.join(B.IMG, "pr_poster_hub.jpg"),
                           mime_type="video/mp4")
    else:
        picture(s, "pr_poster_hub.jpg", X, Y, W, H)
    text(s, X, Y + H + 8, W, 16, [[("65 s demo · click to play", {"bold": True, "color": DEEP})]], size=BODY)
    cues = [("0:19", "Hub killed", RED), ("0:29", "PACT keeps going", DEEP), ("0:40", "Split: 0 duplicates", VIOLET)]
    cw = (W - 2 * 8) / 3
    for i, (t, d, c) in enumerate(cues):
        x = X + i * (cw + 8)
        f, tc = chip_colors(c)
        label_box(s, x, Y + H + 28, 44, 20, [[(t, {"bold": True})]], f, tc, size=LBL, radius=10, inset=1)
        text(s, x + 48, Y + H + 26, cw - 48, 24, d, size=BODY, color=INK, anchor="m")
    text(s, X, Y + H + 56, W, 18, [[("Code and full video: ", {"color": MUTED}),
                                   ("github.com/MrNK2107/PACT", {"bold": True, "color": DEEP, "link": "https://github.com/MrNK2107/PACT"})]],
         size=BODY)
    RX, RW = 456, 462
    hA = 112
    still(s, "pr_hubkill.jpg", RX, Y, RW, hA)
    label_box(s, RX + 8, Y + hA - 26, 170, 20, [[("CENTRAL HUB · 7 delivered", {"bold": True})]], RED, WHITE, size=LBL, radius=10)
    label_box(s, RX + RW / 2 + 8, Y + hA - 26, 170, 20, [[("PACT · 18 delivered", {"bold": True})]], LIME, INK, size=LBL, radius=10)
    text(s, RX, Y + hA + 4, RW, 18, "Hub killed: 12 drones, same seed, side by side.", size=BODY, color=INK)
    yB = Y + hA + 28
    wB = (RW - 10) / 2
    hB = 120
    still(s, "pr_split_full.jpg", RX, yB, wB, hB, focus=(0.5, 0.3))
    label_box(s, RX + 6, yB + 6, 120, 20, [[("RADIO SPLIT", {"bold": True})]], VIOLET, WHITE, size=LBL, radius=10)
    text(s, RX, yB + hB + 4, wB, 34, "6 drones split 3 | 3: both sides work, 0 duplicates.", size=BODY, color=INK, spacing=1.0)
    ax = RX + wB + 10
    box(s, ax - 2, yB - 2, wB + 4, hB + 4, fill=INK, radius=7)
    text(s, ax + 10, yB + 6, wB - 20, 16, [[("AeroPACT · ROS 2, kinematic", {"bold": True})]], size=BODY, color=LIME)
    text(s, ax + 10, yB + 24, wB - 20, 14, "on time: healthy → hub dies", size=LBL, color="D6D9DC")
    hbar(s, ax + 10, yB + 48, wB - 20, "Central", 20, 100, SOFTRED, "59→20%", lab_w=60)
    hbar(s, ax + 10, yB + 70, wB - 20, "PACT", 67, 100, LIME, "70→67%", lab_w=60, lab_color=LIME)
    text(s, ax + 10, yB + 90, wB - 20, 26, "45 / 45 runs held every invariant", size=LBL, color=LIME)
    text(s, ax, yB + hB + 4, wB, 34, "PX4 SITL: 6 / 6 delivered. Its neighbour auction made no duplicates.", size=BODY, color=INK, spacing=1.0)
    box(s, 42, 440, 876, 36, fill=TINT, radius=8)
    items = [("Simulator", "422 tests · 75 / 75 scenarios"), ("AeroPACT", "692 tests · 9 / 9 · 4 / 4 PX4"), ("Limit", "no real flights yet")]
    iw = 876 / 3
    for i, (t, d) in enumerate(items):
        text(s, 42 + i * iw, 440, iw, 36, [[(t + "  ", {"bold": True, "color": RED if i == 2 else DEEP}), (d, {})]],
             size=BODY, color=INK, align="c", anchor="m")
    notes(s, "Each moment of the slide 2 story is its own seeded scenario; no single run is that whole night. Play the video: "
             "hub killed at 0:19, radio split at 0:40. AeroPACT runs the full ROS 2 graph on a kinematic backend (6 drones, "
             "5 seeds): central planner 59 -> 20% on time when the hub dies, PACT 70 -> 67%. PX4 v1.16 SITL with 4 x500 "
             "airframes: 6/6 delivered; a motor cut is declared failed before the job is re-offered. In AeroPACT the neighbour "
             "auction also avoided duplicates in its split; cause not yet isolated.")


# ================================================================== slide 5: future
def future(s):
    guide(s, "Future features or improvements, with measurable targets in a defined timeframe.")
    answer(s, [("Next: fly the J-0142 run for real, ", {}), ("one measured step at a time.", {"color": DEEP})], size=17)
    story_rail(s, {4}, caption="GOAL")
    phases = [("DONE · NOV 2026", "Software", "Two builds, 1,380 runs", "0 duplicates", True),
              ("DEC 2026 – FEB 2027", "Hardware in loop", "Pi 5 + ESP32 radios", "≤ 2.5 KB/s per drone", False),
              ("MAR – JUN 2027", "Indoor flights", "4–6 drones, live faults", "0 duplicates, 0 near-misses", False),
              ("JUL – DEC 2027", "Outdoor pilot", "4 km hospital route", "200 deliveries", False)]
    pw, g, y0, ph = (876 - 3 * 10) / 4, 10, 118, 108
    for i, (when, t, d, tgt, done) in enumerate(phases):
        x = 42 + i * (pw + g)
        box(s, x, y0, pw, ph, fill=TINT if done else WHITE, line=LIME if done else LINE, lw=1.2, radius=8)
        text(s, x + 10, y0 + 6, pw - 20, 14, [[(when, {"bold": True})]], size=LBL, color=DEEP)
        text(s, x + 10, y0 + 22, pw - 20, 20, [[(t, {"bold": True})]], size=14, color=INK)
        text(s, x + 10, y0 + 44, pw - 20, 18, d, size=BODY, color=INK)
        label_box(s, x + 8, y0 + ph - 30, pw - 16, 22, [[(tgt, {"bold": True})]], LIME if done else TINT, INK if done else DEEP,
                  size=BODY, radius=6, inset=4)
    X, Y, W, H = 42, 236, 500, 240
    picture(s, "rl_lab.jpg", X, Y, W, H, focus=(0.5, 0.55), radius=8)
    label_box(s, X + 8, Y + 8, 250, 20, [[("Phase 2 rig · AI-generated concept", {"bold": True})]], INK, LIME, size=LBL, radius=10)
    label_box(s, X + 8, Y + H - 34, 260, 26, [[("4–6 PX4 drones, each with a Pi 5 + ESP32", {"bold": True})]], WHITE, INK,
              size=LBL, radius=6, line=DEEP)
    RX, RW = 556, 362
    box(s, RX, Y, RW, 150, fill=WHITE, line=LINE, radius=8)
    section(s, RX + 12, Y + 8, RW - 24, "Kit added per drone · incl. GST, 20 Nov 2026")
    bom = [("Raspberry Pi 5, 4 GB", "13,409"), ("ESP32-S3 radio", "1,299"), ("microSD, regulator, cooler", "2,510")]
    for i, (it, pr) in enumerate(bom):
        yy = Y + 28 + i * 20
        text(s, RX + 12, yy, 240, 18, it, size=BODY, color=INK, anchor="m")
        text(s, RX + RW - 92, yy, 80, 18, [[("₹" + pr, {"bold": True})]], size=BODY, color=INK, align="r", anchor="m")
    box(s, RX + 12, Y + 92, RW - 24, 0.75, fill=LINE)
    text(s, RX + 12, Y + 96, 200, 26, [[("Per drone ", {"bold": True}), ("₹17,218", {"bold": True, "color": DEEP, "size": 15})]],
         size=BODY, color=INK, anchor="m")
    label_box(s, RX + RW - 146, Y + 98, 134, 22, [[("4 kits: ₹68,872", {"bold": True})]], LIME, INK, size=BODY, radius=6)
    text(s, RX + 12, Y + 126, RW - 24, 18, "Airframes and flight controllers not included.", size=LBL, color=INK, anchor="m")
    box(s, RX, Y + 158, RW, 82, fill=RTINT, radius=8)
    section(s, RX + 12, Y + 166, RW - 24, "Top risk: radio budget", RED)
    text(s, RX + 12, Y + 184, RW - 24, 54, "48 drones send ≈ 2.5 Mbit/s; ESP-NOW runs at 1 Mbit/s, ≈ 0.2 in open air "
                                            "(Espressif). Fix: delta gossip in Phase 1.", size=BODY, color=INK, spacing=1.03)
    notes(s, "Walk the four dates and targets. Phase 1 adds delta gossip (target <= 2.5 KB/s per drone at 48 drones; today "
             "6.6, measured in our 6-48 drone scaling run) and decision < 50 ms on a Pi 5. Phase 2: 4-6 quadcopters in a netted "
             "cage, hub killed and radio cut live, 50 missions, 0 duplicates, 0 loss of separation. Phase 3: a campus or "
             "hospital route of about 4 km with a partner under DGCA rules, 200 deliveries. Kit prices: robu.in, probots.co.in, "
             "computechstore.in, zbotic.in, indianhobbycenter.com (live listings incl. GST, 20 Nov 2026). The rig image is an "
             "AI-generated concept. ESP-NOW: default rate 1 Mbit/s (ESP-IDF guide, docs.espressif.com); Espressif FAQ "
             "measured about 214 kbit/s open-air throughput. Our fleet at 48 drones sends about 2.5 Mbit/s, so delta "
             "gossip and fewer drones per radio channel are required.")


# ================================================================== slide 6: technical
def stage(s, y, h, name, accent, when, tag, research, body):
    box(s, 42, y, 520, h, fill=WHITE, line=LINE, radius=7)
    box(s, 42, y, 5, h, fill=accent)
    text(s, 54, y + 5, 96, 18, [[(name, {"bold": True})]], size=13, color=INK)
    text(s, 54, y + 24, 96, 14, [[(when, {"bold": True})]], size=LBL, color=accent if accent != INK else MUTED)
    text(s, 54, y + 38, 96, 14, research, size=LBL, color=MUTED)
    label_box(s, 154, y + 5, 400, 17, [[(tag, {"bold": True})]], GREY, INK, size=LBL, radius=3, inset=4, align="l")
    text(s, 154, y + 25, 400, h - 27, body, size=BODY, color=INK, spacing=1.0)


def technical(s):
    guide(s, "The research behind the idea; the analysis, findings or insights, with charts.")
    answer(s, [("How J-0142 kept one owner: ", {}), ("known ideas, rebuilt for drones that lose radio.", {"color": DEEP})],
           size=17)
    story_rail(s, {0, 1, 2, 3, 4})
    ys, rh, gp = 118, 56, 5
    stage(s, ys, rh, "Decide", DEEP, "18:40", "aeropact_agent · auction every 2 s", "Choi 2009",
          "Bid on priority, deadline, distance, energy. Ties: lower drone ID wins.")
    stage(s, ys + (rh + gp), rh, "Own", DEEP, "18:43", "epoch + lease 20 s · renew 5 s", "Gray · Kleppmann",
          "A silent owner stops at lease end; the depot re-opens later (×1.02 + 2 s).")
    stage(s, ys + 2 * (rh + gp), rh, "Lock", INK, "18:43", "aeropact_depot · fence", "fencing tokens",
          LOCK_LINE)
    stage(s, ys + 3 * (rh + gp), rh, "Recover", RED, "18:46", "probe → re-open → re-order", "φ-accrual · SWIM",
          "Peers declare a silent drone lost in 3.7 s; its parcel is re-ordered.")
    stage(s, ys + 4 * (rh + gp), rh, "Fly safe", INK, "always", "aeropact_px4 · PX4 v1.16", "PX4 · Gazebo",
          "Safety layer (separation, geofence) never imports coordination code.")
    box(s, 42, 424, 520, 54, fill=VTINT, radius=6)
    text(s, 54, 424, 500, 54, [[("Under every stage: ", {"bold": True, "color": VIOLET}),
                                ("CRDT job board, gossip every 1 s, signed mesh radio, learned radio map. Depots also sync over "
                                 "a backhaul.", {})]], size=BODY, color=INK, anchor="m", spacing=1.03)

    PX, PW = 574, 344
    box(s, PX, 118, PW, 360, fill=INK, radius=10)
    cx, cw = PX + 14, PW - 28
    text(s, cx, 122, cw, 18, [[("FINDINGS", {"bold": True, "color": LIME}), ("   simulator · 30 seeds", {"color": "BFC3C7", "size": LBL})]],
         size=BODY, anchor="m")
    yy = 144
    text(s, cx, yy, cw, 16, [[("Duplicates per run, radio splits", {"bold": True})]], size=BODY, color=WHITE)
    for i, (n, v, c, t) in enumerate([("Neighbour, canyon", 17.8, SOFTRED, "17.8"), ("Neighbour, coastal", 3.7, SOFTRED, "3.7"),
                                      ("PACT, 180 runs", 0.0, LIME, "0")]):
        hbar(s, cx, yy + 22 + i * 17, cw, n, v, 18, c, t, lab_color=LIME if n.startswith("PACT") else "D6D9DC")
    yy += 78
    text(s, cx, yy, cw, 16, [[("On-time drop when the hub dies", {"bold": True})]], size=BODY, color=WHITE)
    hbar(s, cx, yy + 22, cw, "Central hub", 29.8, 30, SOFTRED, "−29.8")
    hbar(s, cx, yy + 39, cw, "PACT", 0.0, 30, LIME, "0", lab_color=LIME)
    yy += 62
    text(s, cx, yy, cw, 16, [[("Fleet 6 → 48 (one map, 10 seeds)", {"bold": True})]], size=BODY, color=WHITE)
    srows = [("Msgs / drone / min", "74 → 85", SOFTVIO), ("KB/s, whole fleet", "7 → 316", SOFTVIO),
             ("Neighbour duplicates", "0.3 → 10.4", SOFTRED), ("PACT duplicates", "0 → 0", LIME)]
    for k, (n, v, c) in enumerate(srows):
        text(s, cx, yy + 20 + k * 16, 180, 15, n, size=LBL, color="D6D9DC", anchor="m")
        text(s, cx + 180, yy + 20 + k * 16, cw - 180, 15, [[(v, {"bold": True})]], size=10.5, color=c, align="r", anchor="m")
    yy += 92
    text(s, cx, yy, cw / 2, 44, [[("3.7 s", {"bold": True, "size": 22, "color": LIME})], [("lost drone declared", {"size": LBL, "color": "D6D9DC"})]],
         spacing=1.0)
    text(s, cx + cw / 2, yy, cw / 2, 44, [[("201 M", {"bold": True, "size": 22, "color": WHITE})],
                                          [("TLA+ states, bounded, 0 errors", {"size": LBL, "color": "D6D9DC"})]], spacing=1.0)
    text(s, cx, yy + 48, cw, 30, [[("Limits: ", {"bold": True, "color": SOFTRED}), (LIMITS, {})]],
         size=LBL, color="E6E6E6")
    notes(s, "One parcel through the stack. Decide: auction every 2 s (score weighs priority, deadline, distance, energy, pad "
             "demand; bid only if energy for job + reach a pad + reserve fits; ties to the lower drone ID). Own: epoch + 20 s "
             "lease renewed every 5 s; a silent owner stops on its own clock; the depot re-opens only after lease x 1.02 + 2 s. "
             "Lock: the depot gives the parcel only to the newest epoch; never refused a pickup in 1,380 runs and a same-stack "
             "run with it off is identical; TLA+ (bounded: 2 drones, 1 parcel, stopped not exhausted) finds a double hand-off "
             "in 9 steps without it. Recover: peers probe; median 3.7 s to declare (baselines: fixed 60 s); re-claimed 5.6 s "
             "later; 1 of 30 runs not recovered. Findings: splits 17.8 / 3.7 vs 0; hub loss -29.8 pts vs 0 (12 drones); "
             "planned silence 14.3 -> 6.3 false failovers; scaling 6-48 drones on one 4 km map, depots 3-8, 10 seeds: "
             "msgs 74 -> 85, KB/s per drone 1.2 -> 6.6, fleet 7 -> 316, neighbour duplicates 0.3 -> 10.4, PACT 0. Limits: "
             "simulation and SITL only; 2 split runs logged one loss of separation each; on-time depends on depot layout.")


# ------------------------------------------------------------------ leader-election results (filled in when measured)
LIMITS = "simulation only · radio ~N² · 2 separation losses"
LOCK_LINE = "Newest epoch only. Idle in normal runs; a stalled drone: 12 duplicates without it, 0 with."

LEADER = {
    "headline": "Only PACT keeps both sides of a split delivering, once.",
    "hub_ontime": "71.4%",
    "split_dup_cell": ("-", "0, shared board*"),
    "minority_cell": ("N", "0 claims"),
    "cost": "stalls in a split",
    "notes": "Leader vote (Raft-style, with PreVote and CheckQuorum, ideal multi-hop routing assumed in its favour): after the "
             "hub dies it matches PACT (71.4% vs 72.5% on time, 19.0 delivered each; first leader in a median 4.4 s) but sends "
             "1.3-2.4x the messages (186 vs 77 msgs/drone/min). In a radio split the smaller side cannot elect: 0 claims in "
             "300 s on the 2|4 split; on the 4|4 canyon split neither side elects (0 claims, 53 elections per run). PACT "
             "STRICT/OPTIMISTIC kept about 8 claims per side. Delivered in the 2|4 split scenario: leader vote 25.4, PACT 31.4 "
             "(OPTIMISTIC). Its 0 duplicates come from a shared task board both sides can reach (an oracle), not from Raft.",
}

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
