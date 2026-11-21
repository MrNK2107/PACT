"""
v8: one story through slides 2-6. Parcel J-0142 (insulin, monsoon night, Chennai hospital depot -> rural health
centre) is the thread: every content slide carries the same five-beat story rail, the same colour code
(green = PACT, red = failure, violet = radio only), and its own beat of the story.

Also fixes the judges' evidence findings: 180 PACT split runs (not 240), failure detection 3.7 s vs a fixed 60 s
baseline timeout (not a 7x re-claim win), bounded TLA+ wording, an honest cost row instead of "gives up nothing",
fleet sizes, radio overhead, depot backhaul, and the companion-kit budget label.

Photos rl_*.jpg are Gemini illustrations of the scenario (cropped clear of the generator's corner mark); every
number comes from results/summary.md, results/sweep/sweep.md, results/radiomap/summary.md, docs/formal/RESULTS.md
or aeropact/README.md.
    python build_v8.py "<Sparkle Idea presentation template 2026-27.pptx>"   (writes out/PACT_v8_review.pptx)
"""
import os
import shutil
import sys

from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE
from pptx.oxml.ns import qn
from pptx.util import Pt

import build_native as B
from build_native import (DEEP, GREY, INK, LIME, LINE, MUTED, RED, RTINT, TINT, VIOLET, VTINT, WHITE, box,
                          clear_body, find_slide, label_box, notes, picture, text)
from build_sample import answer, guide, line
from build_v7 import down_arrow, hbar

OUT_FILE = os.path.join(B.OUT, "PACT_v8_review.pptx")
SOFT = "F7F8F7"
VIDEO = os.path.join(B.OUT, "pact_demo_60s.mp4")
GREYBAR = "8E949A"
SOFTRED = "E0675D"
SOFTVIO = "A884FF"

# the story: time, beat, colour, photo
STORY = [("18:40", "Leaves the depot", INK, "rl_depot.jpg"),
         ("18:41", "Hub goes dark", RED, "rl_hubdark.jpg"),
         ("18:43", "Radio splits", VIOLET, "rl_rain.jpg"),
         ("18:46", "Carrier lands", RED, "rl_fail.jpg"),
         ("18:52", "Delivered once", DEEP, "rl_phc.jpg")]
RADIO_COST = "77–122 msgs / drone / min"   # radiomap/summary.md, current PACT, by map (1.8–2.5 KB/s)


def label(s, x, y, w, t, color=DEEP, size=8):
    text(s, x, y, w, 12, [[(t.upper(), {"bold": True})]], size=size, color=color)


def chip_colors(c):
    return (LIME, INK) if c == DEEP else (c, WHITE)


def story_rail(s, active, y=86, caption="THE J-0142 RUN"):
    """The same five beats on every content slide; the beats this slide proves are filled."""
    text(s, 42, y, 92, 16, [[(caption, {"bold": True})]], size=7.4, color=DEEP, anchor="m")
    x0, g = 136, 6
    w = (918 - x0 - 4 * g) / 5
    line(s, x0 + 8, y + 8, 918 - 8, y + 8, color=LINE, w=1.5)
    for i, (t, name, c, _) in enumerate(STORY):
        x = x0 + i * (w + g)
        if i in active:
            f, tc = chip_colors(c)
            label_box(s, x, y, w, 16, [[(t + "  ", {"bold": True}), (name, {"bold": True})]], f, tc, size=7.4,
                      radius=8, inset=2)
        else:
            label_box(s, x, y, w, 16, [[(t + "  ", {}), (name, {})]], WHITE, MUTED, size=7.4, radius=8, line=LINE,
                      lw=0.75, inset=2)


# ================================================================== slide 2: innovation
def innovation(s):
    guide(s, "How is the idea innovative? Why is it best suited to the problem? What is unique in its "
             "functionality and performance?")
    answer(s, [("Removing the hub is the easy part. ", {}),
               ("It also removes the only thing that knew who owns each parcel.", {"color": DEEP})], size=16.5)

    text(s, 42, 85, 876, 14, [[("ONE PARCEL, ONE MONSOON NIGHT   ", {"bold": True, "color": DEEP, "size": 7.6}),
                               ("J-0142 · insulin · Chennai hospital depot → health centre on the city's edge, 4 km", {"bold": True, "color": INK}),
                               ("   AI-generated illustrations; every number is from the simulator", {"color": INK, "size": 7.4})]],
         size=8, anchor="m")
    beats = [("The depot posts J-0142 as priority 1. A01 wins the bid and flies to collect it.",
              "drones bid among themselves. No dispatcher.", "local auction every 2 s"),
             ("Power cut in the ops room. A central fleet stops here.", "every drone keeps its own copy of the job board "
              "and keeps deciding.", "72.5% on time vs 44.7% for the hub"),
             ("The tower goes dark before A01 reaches the depot. A01 is cut off; both halves could claim J-0142.",
              "A01's lease runs out; J-0142 re-opens at epoch 2 and A04 claims it.", "0 duplicates in 180 split runs"),
             ("Elsewhere, A02 lands on a terrace with a motor fault, carrying J-0139.",
              "peers declare it lost; J-0139 is re-ordered at a new epoch.", "declared lost in 3.7 s"),
             ("A04 delivers J-0142. A01 reconnects and sees epoch 2; had it asked, the depot would refuse.", "one owner at every moment of the night.",
              "TLA+ check: no double hand-off")]
    Y, H, g = 101, 92, 7
    W = (876 - 4 * g) / 5
    for i, ((t, name, c, img), (ev, pact, m)) in enumerate(zip(STORY, beats)):
        x = 42 + i * (W + g)
        picture(s, img, x, Y, W, H, focus=(0.5, 0.5) if i != 0 else (0.35, 0.6), radius=6)
        f, tc = chip_colors(c)
        label_box(s, x + 5, Y + 5, 9 + len(t + name) * 4.6, 15, [[(t + "  ", {"bold": True}), (name.upper(), {"bold": True})]],
                  f, tc, size=6.8, radius=7, inset=2)
        text(s, x, Y + H + 3, W, 36, ev, size=7.6, color=INK, spacing=1.0)
        text(s, x, Y + H + 39, W, 26, [[("PACT: ", {"bold": True, "color": DEEP}), (pact, {})]], size=7.6, color=INK,
             spacing=1.0)
        label_box(s, x, Y + H + 65, W, 14, [[(m, {"bold": True})]], TINT, DEEP, size=7.2, radius=7, inset=2)

    # ---- what is new ---------------------------------------------------------------------------
    label(s, 42, 278, 600, "What we added · two ideas, both measured")
    # card 1: the depot is the lock, as an epoch hand-off timeline
    CX, CY, CW, CH = 42, 292, 548, 158
    box(s, CX, CY, CW, CH, fill=WHITE, line=LINE, radius=8)
    box(s, CX, CY, 4, CH, fill=DEEP)
    text(s, CX + 12, CY + 6, CW - 24, 16, [[("1  Layered ownership, locked at the depot", {"bold": True})]], size=11.5, color=INK)
    text(s, CX + 12, CY + 23, CW - 24, 24, "Drones claim only open jobs, and a lease makes a cut-off owner stop itself. The depot is "
                                           "the last line: the parcel leaves only for the highest epoch, so a stale claim gets nothing.",
         size=8.2, color=INK, spacing=1.03)
    lx, ly, lh, gap = CX + 12, CY + 52, 15, 26
    box(s, 210, ly - 4, 92, 3 * gap - 6, fill=VTINT, radius=4)
    text(s, 210, ly + 3 * gap - 9, 92, 11, [[("radio split", {"bold": True})]], size=6.8, color=VIOLET, align="c")
    for k, n in enumerate(["A01", "Depot", "A04"]):
        text(s, lx, ly + k * gap, 44, lh, [[(n, {"bold": True})]], size=8, color=INK, anchor="m")
    r0, r1, r2 = ly, ly + gap, ly + 2 * gap
    label_box(s, 96, r0, 110, lh, "epoch 1 · flying to collect", TINT, DEEP, size=6.7, radius=4, inset=2)
    label_box(s, 214, r0, 40, lh, "silent", GREY, MUTED, size=6.7, radius=4, inset=1)
    label_box(s, 258, r0, 98, lh, "lease over: stops itself", RTINT, RED, size=6.7, radius=4, inset=1)
    label_box(s, 440, r0, 140, lh, [[("stale request: epoch 1 → refused ✗", {"bold": True})]], RTINT, RED, size=6.4,
              radius=4, inset=1)
    label_box(s, 96, r1, 110, lh, "J-0142 waits on the shelf", GREY, INK, size=6.7, radius=4, inset=1)
    label_box(s, 214, r1, 120, lh, "waits lease × 1.02 + 2 s", GREY, INK, size=6.7, radius=4, inset=1)
    label_box(s, 338, r1, 98, lh, "re-opens at epoch 2", TINT, DEEP, size=6.7, radius=4, inset=1)
    label_box(s, 440, r1, 140, lh, [[("hands over only to epoch 2 ✓", {"bold": True})]], LIME, INK, size=6.7, radius=4, inset=1)
    label_box(s, 338, r2, 98, lh, [[("claims epoch 2", {"bold": True})]], DEEP, WHITE, size=6.7, radius=4, inset=1)
    label_box(s, 440, r2, 140, lh, "collects J-0142 and delivers", TINT, DEEP, size=6.7, radius=4, inset=1)
    label_box(s, CX + 12, CY + CH - 22, CW - 24, 15,
              [[("0 double deliveries in 180 split runs", {"bold": True}),
                ("   ·   the depot never had to refuse anyone: leases stopped every second claimant first", {})]], TINT, DEEP, size=7.6, radius=7,
              align="l", inset=6)

    # card 2: planned silence
    PX, PW = 598, 320
    box(s, PX, CY, PW, CH, fill=WHITE, line=LINE, radius=8)
    box(s, PX, CY, 4, CH, fill=VIOLET)
    text(s, PX + 12, CY + 6, PW - 24, 16, [[("2  Planned silence", {"bold": True})]], size=11.5, color=INK)
    text(s, PX + 12, CY + 23, PW - 24, 36, "Drones share a map of radio dead zones. Before flying into one, a drone writes a "
                                           "lease long enough to cover the silence, so the fleet does not mistake quiet for a crash.",
         size=8.2, color=INK, spacing=1.03)
    dx0, dx1, dy = PX + 14, PX + PW - 14, CY + 74
    box(s, PX + 110, dy - 9, 92, 50, fill=VTINT, radius=4)
    text(s, PX + 110, dy - 8, 92, 10, [[("dark zone", {"bold": True})]], size=6.6, color=VIOLET, align="c")
    line(s, dx0, dy + 6, dx1, dy + 6, color=INK, w=1.5, dash=True)
    text(s, dx0, dy - 6, 80, 10, "route", size=6.5, color=MUTED)
    zx = PX + 110   # leases start where the drone enters the dark zone
    label_box(s, zx, dy + 13, 56, 11, "fixed 20 s", RTINT, RED, size=6.2, radius=3, inset=1)
    text(s, zx + 60, dy + 13, 90, 11, [[("ends inside → false alarm", {"bold": True})]], size=6.2, color=RED, anchor="m")
    label_box(s, zx, dy + 27, 150, 11, [[("planned: 1.25 × dark + 10 s", {"bold": True})]], TINT, DEEP, size=6.2,
              radius=3, inset=1)
    text(s, zx + 154, dy + 27, 60, 11, [[("→ no alarm", {"bold": True})]], size=6.2, color=DEEP, anchor="m")
    label_box(s, PX + 12, CY + CH - 22, PW - 24, 15, [[("false failovers 14.3 → 6.3 per run (−56%)", {"bold": True})]],
              TINT, DEEP, size=7.6, radius=7, align="l", inset=6)

    text(s, 42, 455, 876, 24, [[("Built on known ideas: ", {"bold": True, "color": INK}),
                                ("market auctions (CBBA), CRDTs, leases, fencing tokens. ", {"color": MUTED}),
                                ("Ours: ", {"bold": True, "color": DEEP}),
                                ("the fence sits at the physical hand-off, and lease length comes from a learned radio map. "
                                 "TLA+ bounded model (2 drones, 1 parcel; run stopped, not exhausted): 201 M states, 0 violations; "
                                 "remove the fence and the checker finds a double hand-off in 9 steps.", {})]], size=7.7,
         color=INK, spacing=1.04)
    notes(s, "Tell the night first, left to right: A01 is sent to collect J-0142, the hub dies, the radio cuts A01 off "
             "before pickup so the depot re-opens J-0142 for A04, another drone (A02) is lost with a different parcel and "
             "that parcel is re-ordered, and J-0142 is delivered once while A01 is refused. Under each photo is what PACT does at that moment and the measured number. "
             "Then the two ideas we added: the depot as the lock (walk the A01 / depot / A04 lanes) and planned silence. "
             "The photos are illustrations of the scenario; the numbers are from the simulator.")


# ================================================================== slide 3: differentiators
def _cell(s, tbl, i, j, paras, fill, align="c"):
    from pptx.enum.text import MSO_ANCHOR
    c = tbl.cell(i, j)
    c.fill.solid()
    c.fill.fore_color.rgb = B.rgb(fill)
    c.margin_left = c.margin_right = Pt(5)
    c.margin_top = c.margin_bottom = Pt(1)
    c.vertical_anchor = MSO_ANCHOR.MIDDLE
    text(s, 0, 0, 0, 0, paras, size=9, color=INK, align=align, spacing=1.0, shape=c)
    tcPr = c._tc.get_or_add_tcPr()
    for k, tag in enumerate(("a:lnL", "a:lnR", "a:lnT", "a:lnB")):
        ln = tcPr.makeelement(qn(tag), {"w": "9525"})
        sf = ln.makeelement(qn("a:solidFill"), {})
        clr = sf.makeelement(qn("a:srgbClr"), {"val": "D5D8DB"})
        sf.append(clr); ln.append(sf); tcPr.insert(k, ln)


def matrix(s, x, y, w):
    cols = [("Central hub", "no standby"), ("Greedy nearest", "simple swarm"), ("Neighbour auction", "no shared board, no fence"),
            ("PACT", "ours")]
    rows = [("fleet × 4", INK, "Double deliveries at 48 drones", [("-", "n/a (stalled)"), ("-", "not run"), ("N", "10.4 / run"),
                                                                    ("Y", "0")]),
            ("18:41", RED, "On time when the hub dies", [("N", "44.7%"), ("Y", "66.5%"), ("Y", "73.1%"), ("Y", "72.5%")]),
            ("18:43", VIOLET, "Double deliveries in a radio split", [("-", "not run"), ("-", "not run"),
                                                                     ("N", "3.7–17.8 / run"), ("Y", "0 in 180 runs")]),
            ("18:46", RED, "Declares a lost drone after", [("-", "fixed 60 s*"), ("-", "fixed 60 s*"), ("-", "fixed 60 s*"),
                                                           ("Y", "3.7 s")]),
            ("dark zone", VIOLET, "Sizes leases for radio shadows", [("N", ""), ("N", ""), ("N", ""), ("Y", "−56% false alarms")])]
    costs = [("one server, one outage", RED, RTINT), ("priorities", RED, RTINT), ("correctness in a split", RED, RTINT),
             ("radio: " + RADIO_COST, VIOLET, VTINT)]
    cw0 = 178
    cw = (w - cw0) / 4
    rh, hh = 39, 36
    tbl = s.shapes.add_table(len(rows) + 2, 5, Pt(x), Pt(y), Pt(w), Pt(hh + rh * (len(rows) + 1))).table
    tp = tbl._tbl.tblPr
    for a in ("firstRow", "bandRow"):
        tp.set(a, "0")
    st = tp.find(qn("a:tableStyleId"))
    if st is not None:
        tp.remove(st)
    tbl.columns[0].width = Pt(cw0)
    for j in range(1, 5):
        tbl.columns[j].width = Pt(cw)
    tbl.rows[0].height = Pt(hh)
    for i in range(1, len(rows) + 2):
        tbl.rows[i].height = Pt(rh)
    _cell(s, tbl, 0, 0, [[("Same maps, faults and seeds", {"size": 7.6, "color": MUTED})]], WHITE, "l")
    for j, (n, sub) in enumerate(cols, start=1):
        pact = n == "PACT"
        _cell(s, tbl, 0, j, [[(n, {"bold": True, "size": 10, "color": INK})],
                             [(sub, {"size": 7, "color": INK if pact else MUTED})]], LIME if pact else WHITE)
    sym = {"Y": ("✓", DEEP), "N": ("✗", RED), "-": ("–", MUTED)}
    for i, (t, tc, lab, vals) in enumerate(rows, start=1):
        band = WHITE if i % 2 else SOFT
        _cell(s, tbl, i, 0, [[(t, {"bold": True, "size": 7, "color": tc})], [(lab, {"bold": True, "size": 8.8})]], band, "l")
        for j, (k, note) in enumerate(vals, start=1):
            g, c = sym[k]
            if k == "-":
                paras = [[(note, {"size": 8, "color": MUTED, "italic": True})]]
            else:
                paras = [[(g + ("  " + note if note else ""), {"bold": True, "size": 9.2 if note else 12, "color": c})]]
            _cell(s, tbl, i, j, paras, TINT if j == 4 else band)
    last = len(rows) + 1
    _cell(s, tbl, last, 0, [[("What it costs", {"bold": True, "size": 9.5})]], WHITE, "l")
    for j, (g, c, f) in enumerate(costs, start=1):
        _cell(s, tbl, last, j, [[(g, {"bold": True, "size": 8.6, "color": c})]], f)
    return hh + rh * (len(rows) + 1)


def diff(s):
    guide(s, "What unique features and advantages set the idea apart from similar solutions? Highlight the key "
             "differentiators.")
    answer(s, [("Same night, four fleets. ", {}),
               ("Each alternative breaks at one moment; PACT pays in radio traffic instead.", {"color": DEEP})], size=15)
    story_rail(s, {1, 2, 3})

    X, W = 42, 580
    h = matrix(s, X, 110, W)
    text(s, X, 110 + h + 5, W, 44, [[("Browser simulator, 30 seeds per cell, 95% CIs. Hub test: 12 drones, 3 depots; split sweep: "
                                      "6–8 drones. PACT, greedy and auction on-time rates overlap within their CIs. ", {}),
                                     ("*The baselines' 60 s failure timeout is our setting, not a measurement; after detection "
                                      "every system re-claims in 5.6–11.5 s. ", {}),
                                     ("Neighbour auction: PACT's bid rules, but each drone sees only its radio neighbours: no shared job board, no gossip, "
                                      "no fence. Same-stack ablation (PACT, depot lock off): identical runs, 0 duplicates, so leases and the split rule do "
                                      "the work and the lock is the backstop. 48-drone row: hub loss, no split, 10 seeds.", {})]],
         size=7.2, color=MUTED, spacing=1.03)
    box(s, X, 446, W, 30, fill=WHITE, line=LINE, radius=6)
    text(s, X + 10, 446, W - 20, 30, [[("NOT YET COMPARED  ", {"bold": True, "color": RED, "size": 7.2}),
                                       ("a leader-election fleet (Raft-style) and a hub with hot standby: the two "
                                        "strongest alternatives, next on our benchmark list.", {})]], size=7.8, color=INK,
         anchor="m")

    RX, RW = 636, 282
    box(s, RX, 110, RW, 254, fill=VTINT, radius=8)
    text(s, RX + 12, 118, RW - 24, 12, [[("THE PRICE WE PAY", {"bold": True})]], size=7.8, color=VIOLET)
    text(s, RX + 12, 134, RW - 24, 30, [[("77–122", {"bold": True, "size": 22, "color": VIOLET}),
                                         ("  msgs / drone / min", {"bold": True, "size": 9, "color": INK})]], anchor="m")
    text(s, RX + 12, 166, RW - 24, 26, "1.8–2.5 KB/s of radio per drone, depending on the map, not counting 1 Hz "
                                       "heartbeat beacons. The neighbour auction keeps no shared board and logs 0.3.", size=7.8, color=INK, spacing=1.02)
    price = [("Depot backhaul. ", "Depots sync over wired or cellular links that drones never use (~143 copies per depot "
                                  "per minute)."),
             ("Throughput in a split. ", "77–89% on time against 84–99% for the neighbour auction: the cost of never "
                                          "delivering twice."),
             ("Bytes grow with the fleet. ", "6 → 48 drones on one 4 km map: 1.2 → 6.6 KB/s per drone, so the fleet total "
                                             "goes 7 → 316 KB/s. Delta gossip is Phase 1.")]
    for i, (t, d) in enumerate(price):
        text(s, RX + 12, 202 + i * 52, RW - 24, 48, [[(t, {"bold": True, "color": INK}), (d, {})]], size=8, color=INK,
             spacing=1.03)

    box(s, RX, 370, RW, 106, fill=TINT, radius=8)
    text(s, RX + 10, 376, RW - 20, 12, [[("WHY AN OPERATOR STILL PICKS IT", {"bold": True})]], size=7.6, color=DEEP)
    why = [("No hub to run. ", "A hot-standby hub costs about ₹73,400 a year (2 × AWS EC2 t3.medium, Mumbai, $0.0448/h, "
                               "₹93.5 per US$)."),
           ("Leaves safety alone. ", "Runs beside PX4; the safety supervisor never imports coordination code.")]
    for i, (t, d) in enumerate(why):
        text(s, RX + 10, 392 + i * 40, RW - 20, 38, [[(t, {"bold": True, "color": INK}), (d, {})]], size=7.8, color=INK,
             spacing=1.02)
    notes(s, "Read the table as the same monsoon night, row by row: each row is one moment from the story strip. "
             "The central hub fails at 18:41, the neighbour auction double-delivers at 18:43, and every baseline waits a fixed "
             "60 s before it notices a lost drone. The last row is honest: PACT's price is radio traffic, and some "
             "throughput during a split. Right: what an operator gets for that price. Cost source: AWS on-demand price, "
             "Mumbai region, ₹93.5 per US$ on 18 Nov 2026.")


# ================================================================== slide 4: prototype
def still(s, img, x, y, w, h, focus=(0.5, 0.5)):
    box(s, x - 2, y - 2, w + 4, h + 4, fill=INK, radius=7)
    picture(s, img, x, y, w, h, focus=focus, radius=6)


def proto(s):
    guide(s, "Share a video showcasing the prototype in operation, or pictures that clearly highlight its unique "
             "features and capabilities.")
    answer(s, [("Each moment of that night, run as its own seeded scenario: ", {}),
               ("1,380 simulator runs, plus a ROS 2 build with PX4 SITL.", {"color": DEEP})], size=14)
    story_rail(s, {1, 2, 3}, caption="TESTED HERE")

    X, Y, W = 42, 110, 410
    H = W * 9 / 16
    box(s, X - 3, Y - 3, W + 6, H + 6, fill=INK, radius=8)
    if os.path.exists(VIDEO):
        s.shapes.add_movie(VIDEO, Pt(X), Pt(Y), Pt(W), Pt(H), poster_frame_image=os.path.join(B.IMG, "pr_poster_hub.jpg"),
                           mime_type="video/mp4")
    else:
        picture(s, "pr_poster_hub.jpg", X, Y, W, H)
    text(s, X, Y + H + 7, W, 12, [[("WATCH FOR", {"bold": True, "color": DEEP}),
                                   ("   65 s demo · click to play", {"color": MUTED})]], size=8)
    cues = [("0:11", "Same city, seed and orders, run twice", INK),
            ("0:19", "Hub killed at t = 180 s: the central fleet stalls", RED),
            ("0:29", "PACT keeps delivering", DEEP),
            ("0:40", "Radio split: both sides work, 0 duplicates", VIOLET)]
    cy = Y + H + 24
    cw = (W - 3 * 6) / 4
    line(s, X + cw / 2, cy + 9, X + W - cw / 2, cy + 9, color=LINE, w=1.5)
    for i, (t, d, c) in enumerate(cues):
        x = X + i * (cw + 6)
        f, tc = chip_colors(c)
        label_box(s, x + cw / 2 - 20, cy, 40, 18, [[(t, {"bold": True})]], f, tc, size=9, radius=9, inset=1)
        text(s, x, cy + 22, cw, 34, d, size=7.9, color=INK, align="c", spacing=1.02)
    text(s, X, cy + 58, W, 14, [[("Full 3-minute walkthrough and source: ", {"color": MUTED}),
                                 ("github.com/MrNK2107/PACT", {"bold": True, "color": DEEP,
                                                               "link": "https://github.com/MrNK2107/PACT"})]], size=8.2)

    RX, RW = 466, 452
    hA = 112
    still(s, "pr_hubkill.jpg", RX, Y, RW, hA)
    label_box(s, RX + 8, Y + hA - 24, 150, 17, [[("CENTRAL HUB · 7 delivered", {"bold": True})]], RED, WHITE,
              size=7.6, radius=8, inset=2)
    label_box(s, RX + RW / 2 + 8, Y + hA - 24, 150, 17, [[("PACT · 18 delivered", {"bold": True})]], LIME, INK,
              size=7.6, radius=8, inset=2)
    text(s, RX, Y + hA + 5, RW, 26, [[("The 18:41 moment. ", {"bold": True, "color": RED}),
                                      ("Hub killed, side by side: 12 drones, 3 depots, same seed. At 14:23 sim time the "
                                       "central fleet has delivered 7, PACT 18.", {})]], size=8.2, color=INK, spacing=1.03)
    yB = Y + hA + 36
    wB = (RW - 10) / 2
    hB = 112
    still(s, "pr_split_full.jpg", RX, yB, wB, hB, focus=(0.5, 0.3))
    label_box(s, RX + 6, yB + 6, 112, 16, [[("18:43  RADIO SPLIT", {"bold": True})]], VIOLET, WHITE, size=7.2, radius=8, inset=2)
    text(s, RX, yB + hB + 5, wB, 40, [[("Both halves keep working. ", {"bold": True}),
                                       ("6 drones split 3 | 3 for five minutes; each side claims only under its own "
                                        "shard lease. 0 duplicates.", {})]], size=7.9, color=INK, spacing=1.03)
    # AeroPACT evidence, native chart (replaces the empty Gazebo still)
    ax = RX + wB + 10
    box(s, ax - 2, yB - 2, wB + 4, hB + 4, fill=INK, radius=7)
    picture(s, "gz_fleet.jpg", ax + wB - 76, yB + 6, 70, 40, focus=(0.45, 0.5), radius=4)
    text(s, ax + 8, yB + 6, wB - 90, 40, [[("AEROPACT", {"bold": True, "color": LIME, "size": 7.2})],
                                          [("full ROS 2 graph, kinematic backend, 6 drones, 5 seeds", {"color": "D6D9DC", "size": 6.4})],
                                          [("On time: healthy → hub dies", {"bold": True, "color": WHITE, "size": 7.4})]],
         spacing=1.05)
    hbar(s, ax + 8, yB + 54, wB - 16, "Central planner", 20, 100, SOFTRED, "59→20%", lab_w=66, label_color="D6D9DC")
    hbar(s, ax + 8, yB + 69, wB - 16, "PACT", 67, 100, LIME, "70→67%", lab_w=66, label_color=LIME)
    text(s, ax + 8, yB + 84, wB - 16, 24, [[("45 / 45 PACT runs held every invariant", {"bold": True, "color": LIME})]],
         size=7, spacing=1.0)
    text(s, ax, yB + hB + 5, wB, 40, [[("PX4 v1.16 SITL, 4 x500 airframes: ", {"bold": True}),
                                       ("6 / 6 delivered; a motor cut is declared failed before the job is re-offered. "
                                        "Here the neighbour auction also avoided duplicates in its split; cause not yet isolated.", {})]],
         size=7.6, color=INK, spacing=1.02)

    box(s, 42, 440, 876, 36, fill=TINT, radius=8)
    text(s, 54, 440, 120, 36, [[("TWO WORKING BUILDS", {"bold": True})]], size=8.2, color=DEEP, anchor="m")
    items = [("Browser simulator", "422 tests · 75 / 75 scenario checks"),
             ("AeroPACT", "692 tests · 9 / 9 acceptance · 4 / 4 PX4 SITL"),
             ("Honest limit", "simulation and SITL only: no real flights yet")]
    iw = (918 - 180 - 10) / 3
    for i, (t, d) in enumerate(items):
        if i:
            box(s, 180 + i * iw, 448, 0.8, 20, fill="CFE3BC")
        text(s, 180 + i * iw, 440, iw, 36, [[(t + "  ", {"bold": True, "color": RED if i == 2 else INK}), (d, {})]],
             size=8.2, color=INK, align="c", anchor="m")
    notes(s, "Each moment of the slide 2 story is its own seeded scenario here; no single run is that whole night. "
             "Play the 65-second video (the hub dies at 0:19, the radio splits "
             "at 0:40). Then the stills: the hub kill side by side with fleet size, both halves of a split delivering, "
             "and the second build: on the ROS 2 + PX4 graph the central planner drops to 20% on time when the hub dies "
             "(kinematic backend; healthy 59% vs 70%) while PACT holds 67%. The video quotes the same 30-seed numbers "
             "as the slides.")


# ================================================================== slide 5: future
def future(s):
    guide(s, "Future features, functionalities or improvements, with specific and measurable targets in a defined "
             "timeframe.")
    answer(s, [("Next: fly the J-0142 run for real, ", {}),
               ("one measured step at a time.", {"color": DEEP})], size=16)
    story_rail(s, {4}, caption="THE GOAL")

    phases = [("DONE · NOV 2026", "Software prototype", "Two working builds, 1,380 seeded runs up to 48 drones, TLA+ bounded check",
               "Hub loss: no drop · 0 duplicates in 180 split runs", True),
              ("PHASE 1 · DEC 2026 – FEB 2027", "Hardware in the loop",
               "PACT on Raspberry Pi 5 + ESP32-S3 radios; PX4 flies in simulation; delta gossip; decision < 50 ms on Pi 5",
               "0 duplicates in 100 runs with real radio loss · ≤ 2.5 KB/s per drone at 48 drones (today 6.6)", False),
              ("PHASE 2 · MAR – JUN 2027", "Indoor flight trial",
               "4–6 quadcopters in a netted cage; we kill the hub and cut the radio live",
               "50 missions · 0 duplicates · 0 loss of separation", False),
              ("PHASE 3 · JUL – DEC 2027", "Outdoor pilot",
               "A campus or hospital → health-centre route (about 4 km) with a partner, under DGCA drone rules",
               "200 pilot deliveries · 0 duplicates", False)]
    pw, g, y0, ph = (876 - 3 * 10) / 4, 10, 108, 118
    line(s, 42 + pw / 2, y0 + 10, 42 + 3.5 * pw + 3 * g, y0 + 10, color=LIME, w=2)
    for i, (when, t, d, tgt, done) in enumerate(phases):
        x = 42 + i * (pw + g)
        box(s, x + pw / 2 - 7, y0 + 3, 14, 14, fill=LIME if done else WHITE, line=LIME, lw=2, shape=MSO_SHAPE.OVAL)
        box(s, x, y0 + 22, pw, ph - 22, fill=TINT if done else WHITE, line=LIME if done else LINE, lw=1.2, radius=8)
        text(s, x + 9, y0 + 26, pw - 18, 11, [[(when, {"bold": True})]], size=7.3, color=DEEP)
        text(s, x + 9, y0 + 38, pw - 18, 16, [[(t, {"bold": True})]], size=11.5, color=INK)
        text(s, x + 9, y0 + 55, pw - 18, 32, d, size=7.9, color=INK, spacing=1.02)
        label_box(s, x + 7, y0 + ph - 27, pw - 14, 23,
                  [[("TARGET  " if not done else "ACHIEVED  ", {"bold": True, "size": 6.4}), (tgt, {"bold": True})]],
                  LIME if done else TINT, INK if done else DEEP, size=6.9, radius=5, inset=4, align="l")

    X, Y, W, H = 42, 236, 520, 240
    picture(s, "rl_lab.jpg", X, Y, W, H, focus=(0.5, 0.55), radius=8)
    label_box(s, X + 8, Y + 8, 238, 16, [[("PHASE 2 RIG · AI-GENERATED CONCEPT IMAGE", {"bold": True})]], INK, LIME,
              size=7.2, radius=8, inset=2)
    label_box(s, X + 8, Y + H - 46, 214, 38, [[("4–6 PX4 quadcopters", {"bold": True, "color": DEEP})],
                                              [("each with a Pi 5 + ESP32-S3 running PACT, on pads reserved through "
                                                "the shared board", {})]], WHITE, INK, size=7.4, radius=6, inset=5,
              align="l", line=DEEP)
    label_box(s, X + W - 196, Y + H - 46, 188, 38, [[("Test desk", {"bold": True, "color": RED})],
                                                    [("kills the hub and cuts the radio; it never dispatches", {})]],
              WHITE, INK, size=7.4, radius=6, inset=5, align="l", line=RED)

    RX, RW = 578, 340
    box(s, RX, Y, RW, 140, fill=WHITE, line=LINE, radius=8)
    text(s, RX + 10, Y + 6, RW - 20, 12, [[("COMPANION KIT ADDED PER DRONE · PRICES INCL. GST, 20 NOV 2026", {"bold": True})]],
         size=6.9, color=DEEP)
    bom = [("Raspberry Pi 5 (4 GB) companion computer", "13,409", "robu.in"),
           ("ESP32-S3 mesh radio", "1,299", "probots.co.in"),
           ("64 GB A2 microSD", "1,649", "computechstore.in"),
           ("5 V / 5 A regulator", "362", "zbotic.in"),
           ("Active cooler and mount", "499", "indianhobbycenter.com")]
    for i, (it, pr, src) in enumerate(bom):
        y = Y + 21 + i * 15
        text(s, RX + 10, y, 230, 14, [[(it + "  ", {"color": INK}), (src, {"size": 6.4, "color": MUTED})]], size=7.8,
             anchor="m")
        text(s, RX + RW - 80, y, 70, 14, [[("₹" + pr, {"bold": True})]], size=8.2, color=INK, align="r", anchor="m")
    box(s, RX + 10, Y + 98, RW - 20, 0.75, fill=LINE)
    text(s, RX + 10, Y + 100, 170, 22, [[("Per drone ", {"bold": True, "color": INK}),
                                        ("₹17,218", {"bold": True, "color": DEEP, "size": 12})]], size=9, anchor="m")
    label_box(s, RX + RW - 140, Y + 102, 130, 18, [[("4 kits: ₹68,872", {"bold": True})]], LIME, INK, size=8.4, radius=6)
    text(s, RX + 10, Y + 122, RW - 20, 14, "Airframes, motors, PX4 flight controllers and flight batteries are not included.",
         size=6.9, color=MUTED, anchor="m")

    box(s, RX, Y + 146, RW, 44, fill=RTINT, radius=8)
    text(s, RX + 10, Y + 149, RW - 20, 40, [[("TOP RISK  ", {"bold": True, "color": RED, "size": 7.2}),
                                            ("Radio grows with the fleet: 6.6 KB/s per drone at 48, about 2.5 Mbit/s for the "
                                             "whole fleet on one map (measured, beacons excluded). Phase 1 measures what ESP-NOW "
                                             "really carries; fix: delta gossip.", {})]],
         size=7.8, color=INK, anchor="m", spacing=1.03)
    box(s, RX, Y + 196, RW, 44, fill=SOFT, radius=8)
    text(s, RX + 10, Y + 199, RW - 20, 40, [[("Self-healing relay · Phase 2  ", {"bold": True, "color": INK}),
                                             ("an idle drone hovers to bridge a radio gap", {})],
                                            [("Wind-aware bids · Phase 3  ", {"bold": True, "color": INK}),
                                             ("energy checks use live wind", {})]], size=7.8, color=INK, anchor="m",
         spacing=1.1)
    notes(s, "The goal is the J-0142 run on real drones. Walk the four dates and point at each target. The Phase 1 "
             "radio target comes from our 6-48 drone scaling run (results/scale/summary.md): bytes per drone grow with "
             "the fleet, so delta gossip comes first. The rig photo is an illustration of the Phase 2 "
             "cage. The kit price is the companion computer and radio we add to each drone; airframes are extra. "
             "Top risk: the radio budget on ESP-NOW.")


# ================================================================== slide 6: technical
def stage_row(s, y, h, name, accent, when, tagtxt, research):
    box(s, 42, y, 518, h, fill=WHITE, line=LINE, radius=7)
    box(s, 42, y, 5, h, fill=accent)
    text(s, 54, y + 4, 80, 16, [[(name, {"bold": True})]], size=11, color=INK)
    text(s, 54, y + 20, 80, 11, [[(when, {"bold": True})]], size=6.8, color=accent if accent != INK else MUTED)
    label_box(s, 54, y + h - 17, 74, 12, [[(research, {"bold": True})]], SOFT, MUTED, size=6.1, radius=3, inset=2)
    label_box(s, 274, y + 5, 278, 13, [[(tagtxt, {"bold": True})]], GREY, INK, size=6.9, radius=3, inset=4, align="l")


def technical(s):
    guide(s, "A brief overview of the research behind the idea; then showcase the analysis, findings or insights "
             "with charts or graphs.")
    answer(s, [("How J-0142 found exactly one owner: ", {}),
               ("known distributed-systems ideas, rebuilt for drones that lose radio.", {"color": DEEP})], size=14)
    story_rail(s, {0, 1, 2, 3, 4}, caption="ALL OF IT")

    text(s, 42, 107, 518, 12, [[("HOW IT WORKS · ONE PARCEL, ONE ROS 2 STACK PER DRONE · THE RESEARCH EACH STEP USES", {"bold": True})]],
         size=7.4, color=INK)
    rows_y = [121, 183, 245, 307, 369]
    rh = 56
    y = rows_y[0]
    stage_row(s, y, rh, "Job in", INK, "18:40", "aeropact_depot · TaskRecord", "depot")
    box(s, 140, y + 6, 126, 44, fill=SOFT, radius=4)
    text(s, 145, y + 7, 120, 42, [[("J-0142", {"bold": True}), ("  D1 → health centre", {})],
                                  [("priority ", {"color": MUTED}), ("P1", {"bold": True, "color": RED}), (" · deadline", {})],
                                  [("epoch 0 · unassigned", {"color": MUTED})]], size=7.2, color=INK, spacing=1.05)
    text(s, 274, y + 21, 280, 34, "Only depots create jobs and hand off parcels. A new P1 job triggers an immediate "
                                  "re-auction.", size=8, color=INK, spacing=1.03)
    y = rows_y[1]
    stage_row(s, y, rh, "Decide", DEEP, "18:40", "aeropact_agent · lifecycle node · auction every 2 s", "Choi 2009")
    for i, (cx, cy) in enumerate([(152, y + 18), (190, y + 12), (226, y + 22), (176, y + 40), (214, y + 44)]):
        if i:
            line(s, 170, y + 26, cx, cy, color="C9CCD0", w=0.75)
    label_box(s, 160, y + 18, 26, 16, [[("bid", {"bold": True})]], LIME, INK, size=7, radius=8, inset=1)
    for (cx, cy) in [(208, y + 10), (236, y + 26), (200, y + 44), (146, y + 44)]:
        box(s, cx - 4, cy - 4, 8, 8, fill=WHITE, line=DEEP, lw=1, shape=MSO_SHAPE.OVAL)
    text(s, 274, y + 20, 280, 36, [[("Score weighs priority, deadline, distance, energy and pad demand. Bid only if E", {}),
                                    ("job", {"size": 6}), (" + E", {}), ("to pad", {"size": 6}),
                                    (" + reserve ≤ battery. Ties go to the lower drone ID; losers back off.", {})]],
         size=7.8, color=INK, spacing=1.02)
    y = rows_y[2]
    stage_row(s, y, rh, "Own", DEEP, "18:43", "epoch + lease 20 s · renew 5 s · depot fence", "Gray · Kleppmann")
    text(s, 140, y + 7, 22, 10, [[("A01", {"bold": True})]], size=6.6, color=INK)
    label_box(s, 162, y + 6, 52, 11, "epoch 1", TINT, DEEP, size=6.3, radius=3, inset=1)
    label_box(s, 216, y + 6, 26, 11, "silent", VTINT, VIOLET, size=6.0, radius=3, inset=1)
    label_box(s, 244, y + 6, 22, 11, "stop", RTINT, RED, size=6.0, radius=3, inset=1)
    text(s, 140, y + 22, 22, 10, [[("A04", {"bold": True})]], size=6.6, color=INK)
    label_box(s, 216, y + 21, 50, 11, [[("epoch 2", {"bold": True})]], LIME, INK, size=6.3, radius=3, inset=1)
    text(s, 140, y + 36, 128, 18, [[("depot hands the parcel ", {}), ("only to epoch 2", {"bold": True, "color": DEEP})]],
         size=6.5, color=INK, spacing=1.0)
    text(s, 274, y + 20, 280, 36, "The owner stops on its own clock when its lease lapses; the depot re-opens only after "
                                  "lease × 1.02 + 2 s. The depot never refused a pickup in 1,380 runs: its lock is the backstop TLA+ shows is needed.",
         size=7.8, color=INK, spacing=1.02)
    y = rows_y[3]
    stage_row(s, y, rh, "Fly", INK, "18:43 – 18:52", "aeropact_px4 · PX4 v1.16 offboard · uXRCE-DDS", "PX4 · Gazebo")
    picture(s, "gz_fleet.jpg", 140, y + 6, 126, 44, focus=(0.45, 0.5), radius=4)
    text(s, 274, y + 20, 280, 36, [[("2.5D A* around buildings and no-fly zones; ", {}),
                                    ("the safety supervisor (separation, 2 s geofence look-ahead) never imports "
                                     "coordination code.", {"bold": True})]], size=7.8, color=INK, spacing=1.02)
    y = rows_y[4]
    stage_row(s, y, rh, "Recover", RED, "18:46", "probe → suspect → re-open → hand-off", "Hayashibara · Das")
    for i, (t, f, c) in enumerate([("probe", RTINT, RED), ("suspect", RTINT, RED), ("epoch+1", TINT, DEEP), ("hand-off", LIME, INK)]):
        label_box(s, 140 + i * 32, y + 10, 30, 14, [[(t, {"bold": True})]], f, c, size=5.8, radius=3, inset=1)
    text(s, 140, y + 30, 128, 22, [[("heartbeats carry max ", {}), ("remaining flight time", {"bold": True})]],
         size=6.5, color=INK, spacing=1.0)
    text(s, 274, y + 20, 280, 36, "Peers probe before declaring a drone lost (median 3.7 s). A parcel lost with its carrier "
                                  "is re-ordered at a higher epoch; a neighbour claims it 5.6 s later. 1 of 30 runs did not recover.",
         size=7.8, color=INK, spacing=1.02)
    for yy in rows_y[1:]:
        down_arrow(s, 82, yy - 7)

    box(s, 42, 431, 518, 46, fill=VTINT, radius=6)
    text(s, 50, 431, 504, 46, [[("UNDER EVERY STAGE  ", {"bold": True, "color": VIOLET, "size": 7.2}),
                                ("CRDT job board on every drone and depot · gossip every 1 s · HMAC-SHA256 signed mesh "
                                 "radio · learned radio-shadow map · STRICT / QUORUM / OPTIMISTIC split rule. ", {}),
                                ("Depots also sync over wired or cellular backhaul that drones never use.", {"bold": True})]],
         size=7.5, color=INK, anchor="m", spacing=1.02)

    # ---- findings -----------------------------------------------------------------------------------
    PX, PW = 572, 346
    box(s, PX, 107, PW, 370, fill=INK, radius=10)
    cx, cw = PX + 14, PW - 28
    text(s, cx, 111, cw, 16, [[("FINDINGS", {"bold": True, "color": LIME}),
                               ("   browser simulator · 30 seeds per cell · 95% CIs", {"color": "BFC3C7", "size": 6.9})]],
         size=9, anchor="m")
    yy = 131
    text(s, cx, yy, cw, 12, [[("Double deliveries per run, 5-minute radio splits", {"bold": True})]], size=8.3, color=WHITE)
    for i, (n, v, c, t) in enumerate([("Nbr. auction · canyon, lossy", 17.8, SOFTRED, "17.8"),
                                      ("Nbr. auction · coastal", 3.7, SOFTRED, "3.7"),
                                      ("PACT · both maps, 180 runs", 0.0, LIME, "0"),
                                      ("PACT, depot lock off", 0.0, LIME, "0")]):
        hbar(s, cx, yy + 16 + i * 13, cw, n, v, 18, c, t, lab_w=120, label_color=LIME if n.startswith("PACT") else "D6D9DC")
    yy += 73
    box(s, cx, yy - 4, cw, 0.6, fill="4A4646")
    text(s, cx, yy, cw, 12, [[("On-time drop when the hub dies · 12 drones", {"bold": True})]], size=8.3, color=WHITE)
    hbar(s, cx, yy + 16, cw, "Central hub", 29.8, 30, SOFTRED, "−29.8", lab_w=112, label_color="D6D9DC")
    hbar(s, cx, yy + 29, cw, "PACT", 0.0, 30, LIME, "0 pts", lab_w=112, label_color=LIME)
    text(s, cx, yy + 41, cw, 11, "PACT 72.5% vs 74.5% for a hub that never fails: inside the CI", size=6.8, color="BFC3C7")
    yy += 58
    box(s, cx, yy - 4, cw, 0.6, fill="4A4646")
    text(s, cx, yy, cw, 12, [[("False failovers per run, canyon map", {"bold": True})]], size=8.3, color=WHITE)
    hbar(s, cx, yy + 16, cw, "Fixed lease", 14.3, 15, GREYBAR, "14.3", lab_w=112, label_color="D6D9DC")
    hbar(s, cx, yy + 29, cw, "Planned silence", 6.3, 15, LIME, "6.3", lab_w=112, label_color=LIME)
    yy += 46
    box(s, cx, yy - 4, cw, 0.6, fill="4A4646")
    text(s, cx, yy, cw, 12, [[("Fleet 6 → 12 → 24 → 48 drones", {"bold": True}),
                              ("   one 4 km map · depots 3–8 · 10 seeds", {"size": 6.6, "color": "BFC3C7"})]], size=8.3, color=WHITE)
    scale_rows = [("PACT msgs / drone / min", ["74", "78", "81", "85"], SOFTVIO),
                  ("PACT radio KB/s / drone", ["1.2", "2.2", "3.6", "6.6"], SOFTVIO),
                  ("PACT radio KB/s, fleet total", ["7", "27", "86", "316"], SOFTVIO),
                  ("Nbr. auction duplicates", ["0.3", "1.7", "3.6", "10.4"], SOFTRED),
                  ("PACT duplicates", ["0", "0", "0", "0"], LIME)]
    for k, (n, vals, c) in enumerate(scale_rows):
        ry = yy + 15 + k * 12
        text(s, cx, ry, 130, 11, n, size=7, color=c if c != SOFTVIO else "D6D9DC", anchor="m")
        for j, v in enumerate(vals):
            text(s, cx + 132 + j * 46, ry, 44, 11, [[(v, {"bold": True})]], size=7.4, color=c, align="r", anchor="m")
    yy += 78
    box(s, cx, yy - 4, cw, 0.6, fill="4A4646")
    text(s, cx, yy, cw / 2 - 4, 46, [[("3.7 s", {"bold": True, "size": 18, "color": LIME})],
                                     [("to declare a drone lost by peer probes (baselines: fixed 60 s timeout)",
                                       {"size": 6.7, "color": "D6D9DC"})]], spacing=1.0)
    text(s, cx + cw / 2 + 4, yy, cw / 2 - 4, 46, [[("201 M", {"bold": True, "size": 18, "color": WHITE})],
                                                  [("TLA+ states, bounded model (2 drones, 1 parcel, run stopped), "
                                                    "0 violations; no fence: caught in 9 steps", {"size": 6.7, "color": "D6D9DC"})]],
         spacing=1.0)
    yy += 50
    box(s, cx, yy - 4, cw, 0.6, fill="4A4646")
    text(s, cx, yy, cw, 24, [[("LIMITS  ", {"bold": True, "color": SOFTRED, "size": 6.9}),
                              ("simulation and SITL only · 2 split runs logged one loss of separation each · "
                               "fleet radio grows ~N² · on-time depends on depot layout (12 drones: 72.5% with 3 depots, 82.5% with 6)", {})]], size=7, color="E6E6E6", spacing=1.03)
    notes(s, "One parcel, J-0142, through the stack top to bottom; each stage carries its time from the story and the "
             "research it builds on. Right: the findings, all from the browser simulator. Lead with the split result "
             "(17.8 vs 0), then the hub-loss drop, planned silence, and the price: radio traffic. Close on the limits.")


# ================================================================== build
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
