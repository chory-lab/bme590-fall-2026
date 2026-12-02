"""What each exercise asks for, expressed as checks.

One entry per graded exercise. Each `source` runs inside the student's kernel
after their notebook has executed, and appends `(label, passed, detail)` rows to
`results` -- so a student learns *which* requirement failed without being handed
the answer.

Three rules this file follows, all of them learned the hard way:

  * **Check the ask, not a reference.** The prompts state requirements ("six
    plate carriers, one rail apart, 0 to 5 plates"), so the checks state
    requirements too. That accepts every correct solution, needs no reference
    notebook for most exercises, and cannot be broken by PyLabRobot changing an
    unrelated serialization detail.
  * **Never grade what was not specified.** Resource names, assignment order and
    extra labware are free choices. A check that constrains them fails correct
    work.
  * **A missing definition is a distinct outcome from a wrong answer.** Probes
    catch NameError separately so "not attempted" never reads as "attempted and
    wrong".

Points follow the course gradesheet. An entry's `weights` gives each check the
points of the gradesheet line(s) it decides; every other line on the sheet --
figures and GIFs, imports, comments, code quality, write-ups -- is graded by
hand, so a workshop's autograded points add up to less than its 100.

Requirements about *how* a protocol runs (8 channels, mix after the second dye,
discard tips outside the mix, 0.5 s pauses) are read from an operation log
(`spy.recording`), not from the final deck. The "N lines of code or less" asks
are counted from the cells the kernel ran (`spy.section_lines`), and only once
the code they limit works. Checks on what a student's own execution code built
read a deck `scripts/grade.py` snapshots right after that cell (`SNAPSHOTS`).

Not covered here, deliberately:
  * **Which dye reached which well** -- PyLabRobot 0.2.2's volume tracker
    discards liquid identity, so only volumes and the operation log are graded.
  * **Write-ups, .png deck shots and .gif recordings** -- not machine gradeable.
  * **Style asks the prompts never state** -- `import *`, a catch-all `else`,
    pre-defined variables, liquids set inside the deck function (the answer key
    itself sets them in the protocol). The gradesheet has lines for some of
    these; they are left to the grader's judgement.
  * **Anything the workshop hands the student.** 05's `GeneralPlateReader.__init__`
    is pre-written, so a check on it passes for every submission including an
    empty one. A check that cannot fail is not a check.
"""

from __future__ import annotations

# Every probe is prefixed with this: the helper imports plus the result-collecting
# harness, so each check below is only the requirement it encodes.
PREAMBLE = r'''
import inspect, json
from bme590.grading import deck as D
from bme590.grading import spy as S

results = []

async def check(label, fn):
    """Run one requirement. A missing name is reported as not attempted.

    Async-aware: the deck exercises are `async def exercise_N()` and can only be
    run with await. The probe cell is executed by IPython, which allows top-level
    await, so callers write `await check(...)`.
    """
    try:
        outcome = fn()
        if inspect.isawaitable(outcome):
            outcome = await outcome
        if isinstance(outcome, tuple):
            passed, detail = outcome
        else:
            passed, detail = bool(outcome), ""
        results.append((label, bool(passed), detail))
    except NameError as exc:
        results.append((label, False, f"not attempted ({exc})"))
    except Exception as exc:
        results.append((label, False, f"{type(exc).__name__}: {exc}"))
'''

EPILOGUE = '\nprint("###GRADE###" + json.dumps(results))\n'


RUBRIC: dict[str, list[dict]] = {
    # ------------------------------------------------------------------ 01
    "01_deck_setup.ipynb": [
        {
            "id": "01.1",
            "ask": "OT-2 deck with 1 Eppendorf 24-tube rack, 1 NEST 15 mL 15-tube rack, "
                   "1 12x15 mL reservoir, 3 96-well 360 uL plates",
            # Gradesheet: "Correct deck (OT2)" 2.5; "Correct labware" 5 +
            # "Correct code - functionally correct" 3.5.
            "weights": {"01.1a": 2.5, "01.1b": 8.5},
            "source": r'''
async def _one_deck():
    d = await exercise_1()
    ok = "OT" in type(d).__name__
    return ok, "" if ok else f"expected an Opentrons OT-2 deck, got {type(d).__name__}"
await check("01.1a OT-2 deck", _one_deck)

async def _one():
    d = await exercise_1()
    # Matched by shape, not by vendor name: what the prompt actually pins down is
    # "24 tubes", "15 tubes", "12 troughs", "three 96-well 360 uL plates". Name
    # matching also catches wells and plate holders, which are not labware.
    holders = D.item_holders(d)
    missing = []
    for label, wanted_count, positions in [("Eppendorf 24-tube rack", 1, 24),
                                           ("NEST 15 mL 15-tube rack", 1, 15),
                                           ("12x15 mL reservoir", 1, 12)]:
        got = len([h for h in holders if h.num_items == positions])
        if got < wanted_count:
            missing.append(f"{label}: expected {wanted_count} with {positions} positions, found {got}")
    plates_360 = [p for p in D.plates(d) if p.num_items == 96 and D.close(p.get_item(0).max_volume, 360.0, 40.0)]
    if len(plates_360) != 3:
        missing.append(f"96-well 360 uL plates: expected 3, found {len(plates_360)}")
    return (not missing), "; ".join(missing)
await check("01.1b deck contents", _one)
''',
        },
        {
            "id": "01.2",
            "ask": "STAR plate staircase: 6 plate carriers from rail 7, >=1 rail gap, 0..5 plates left to right",
            # Gradesheet: "Correct deck (STAR)", "Correct staircase pattern",
            # "Gap of 1 rail & starting at rail 7", 2.5 each.
            "weights": {"01.2a": 2.5, "01.2b": 2.5, "01.2c": 2.5},
            "source": r'''
async def _two_carriers():
    d = await exercise_2()
    cars = D.carriers(d, plate_only=True)
    if len(cars) != 6:
        raise ValueError(f"expected 6 plate carriers, found {len(cars)}")
    placed = sorted(((D.rail_of(d, c), c) for c in cars), key=lambda p: (p[0] is None, p[0]))
    return placed

async def _two_deck():
    d = await exercise_2()
    ok = "STAR" in type(d).__name__
    return ok, "" if ok else f"expected a Hamilton STAR deck, got {type(d).__name__}"
await check("01.2a STAR deck", _two_deck)

async def _two_pattern():
    counts = [len(D.plates(c)) for _, c in await _two_carriers()]
    if counts != [0, 1, 2, 3, 4, 5]:
        return False, f"plate counts left to right are {counts}, not 0,1,2,3,4,5"
    return True, ""
await check("01.2b staircase pattern", _two_pattern)

async def _two_rails():
    rails = [r for r, _ in await _two_carriers()]
    if rails[0] != 7:
        return False, f"leftmost carrier is on rail {rails[0]}, not 7"
    # A carrier is six rails wide, so "one rail apart" is a step of seven.
    gaps = [b - a for a, b in zip(rails, rails[1:])]
    if any(g < 7 for g in gaps):
        return False, f"carriers must leave at least one empty rail between them; rails are {rails}"
    return True, ""
await check("01.2c starts at rail 7, one-rail gaps", _two_rails)
''',
        },
        {
            "id": "01.3",
            "ask": "OT-2: adapter in 10, adapter+PCR plate in 11, most-wells labware on odd slots 1-9, fewest on even",
            # Gradesheet: "Correct deck (OT2)", "Correct alternating pattern",
            # "Correct plate sizes", 2.5 each. 01.3d informs "functionally
            # correct", which is graded by hand with good use of range().
            "weights": {"01.3a": 2.5, "01.3b": 2.5, "01.3c": 2.5, "01.3d": 0},
            "source": r'''
async def _three_counts():
    d = await exercise_3()
    counts = D.wells_by_slot(d)
    return d, [counts.get(s) for s in (1, 3, 5, 7, 9)], [counts.get(s) for s in (2, 4, 6, 8)]

async def _three_deck():
    d = await exercise_3()
    ok = "OT" in type(d).__name__
    return ok, "" if ok else f"expected an Opentrons OT-2 deck, got {type(d).__name__}"
await check("01.3a OT-2 deck", _three_deck)

async def _three_alternating():
    _, on_x, on_o = await _three_counts()
    problems = []
    if any(c is None for c in on_x):
        problems.append(f"slots 1,3,5,7,9 must all hold labware; found {on_x}")
    if any(c is None for c in on_o):
        problems.append(f"slots 2,4,6,8 must all hold labware; found {on_o}")
    if not problems and (len(set(on_x)) != 1 or len(set(on_o)) != 1):
        problems.append("all X slots (and all O slots) should hold the same labware")
    if not problems and min(on_x) <= max(on_o):
        problems.append("the X slots must hold more wells than the O slots")
    return (not problems), "; ".join(problems)
await check("01.3b alternating pattern", _three_alternating)

async def _three_sizes():
    # "Most" and "fewest" possible. The opentrons folder itself tops out at 96
    # positions, but the prompt's own hint (a 1-well reservoir) reaches outside
    # it, and so do 384-well plates -- either reading of "most" is accepted.
    _, on_x, on_o = await _three_counts()
    problems = []
    if any(c is None or c < 96 for c in on_x):
        problems.append(f"X slots should hold the most wells available (96 or more); found {on_x}")
    if any(c != 1 for c in on_o):
        problems.append(f"O slots should hold the fewest wells possible (1); found {on_o}")
    return (not problems), "; ".join(problems)
await check("01.3c most and fewest wells", _three_sizes)

async def _three_adapters():
    d = await exercise_3()
    adapters = {D.slot_of(d, r): r for r in D.find(d, "adapter")}
    problems = []
    if 10 not in adapters:
        problems.append("no PCR plate adapter in slot 10")
    if 11 not in adapters:
        problems.append("no PCR plate adapter in slot 11")
    elif not D.plates(adapters[11]):
        problems.append("the slot 11 adapter holds no PCR plate")
    return (not problems), "; ".join(problems)
await check("01.3d adapters in 10 and 11", _three_adapters)
''',
        },
        {
            "id": "01.4",
            "ask": "Any deck able to support 8-point serial dilutions of 3 dyes in triplicate, <=500 uL per transfer",
            # Gradesheet: "Enough plates for dilutions", "Enough tips", "Enough
            # wells for diluent", 2.5 each; "Correct code - functionally
            # correct" 5. Labels, justifications and sterility are by hand.
            "weights": {"01.4a": 2.5, "01.4b": 2.5, "01.4c": 2.5, "01.4d": 5.0},
            "source": r'''
import re as _re
from pylabrobot.resources import TipRack, Trough

async def _four_wells():
    d = await exercise_4()
    # 8 concentrations x 3 colours x 3 replicates, each well holding up to 1 mL.
    big = sum(p.num_items for p in D.plates(d) if p.num_items >= 24 and p.get_item(0).max_volume >= 1000)
    if big < 72:
        return False, f"needs 72 dilution wells of at least 1 mL (8 x 3 colours x 3 replicates); deck has {big}"
    return True, ""
await check("01.4a enough dilution wells", _four_wells)

async def _four_tips():
    d = await exercise_4()
    tips = sum(t.num_items for t in D.tip_racks(d))
    if tips < 72:
        return False, f"needs at least 72 tips for 72 transfers; deck has {tips}"
    return True, ""
await check("01.4b enough tips", _four_tips)

def _vessel_ml(holder, item):
    # A well knows its volume. An empty tube-rack position does not, so read the
    # tube size from the rack's own name ("..._falcon_50ml_conical").
    volume = getattr(item, "max_volume", None)
    if volume:
        return volume / 1000.0
    m = _re.search(r"(\d+(?:[._]\d+)?)\s*ml", f"{type(holder).__name__} {getattr(holder, 'model', '')} {holder.name}".lower())
    return float(m.group(1).replace("_", ".")) if m else 0.0

async def _four_stocks():
    d = await exercise_4()
    # Three 100 mL dye stocks plus diluent: at least four vessels of >= 10 mL,
    # holding at least 300 mL between them.
    vessels = [v for h in D.item_holders(d) if not isinstance(h, TipRack)
               for v in (_vessel_ml(h, item) for item in h.get_all_items()) if v >= 10]
    # A Hamilton trough is a Container of its own, not a holder of wells.
    vessels += [t.max_volume / 1000.0 for t in d.get_all_resources()
                if isinstance(t, Trough) and t.max_volume >= 10000]
    problems = []
    if len(vessels) < 4:
        problems.append(f"needs separate containers for 3 dye stocks and the diluent; found {len(vessels)} of 10 mL or more")
    if sum(vessels) < 300:
        problems.append(f"stock containers hold {sum(vessels):.0f} mL in total; three 100 mL stocks need 300 mL")
    return (not problems), "; ".join(problems)
await check("01.4c room for stocks and diluent", _four_stocks)

def _four_all():
    mine = [ok for label, ok, _ in results if label.split()[0] in ("01.4a", "01.4b", "01.4c")]
    return (len(mine) == 3 and all(mine)), "" if mine and all(mine) else "the deck does not yet meet every requirement above"
await check("01.4d deck meets the whole ask", _four_all)
''',
        },
    ],

    # ------------------------------------------------------------------ 02
    "02_liquid_handling.ipynb": [
        {
            "id": "02.1",
            "ask": "STAR deck + protocol producing the six specified transfers",
            # Gradesheet: "Deck Setup correct ... enough equipment" 2.5, then the
            # six transfer lines 0.5, 0.5, 1, 1, 1, 1.
            "weights": {"02.1a": 2.5, "02.1b": 0.5, "02.1c": 0.5, "02.1d": 1.0,
                        "02.1e": 1.0, "02.1f": 1.0, "02.1g": 1.0},
            "source": r'''
async def _deck1():
    d = await deck_exercise_1()
    problems = []
    if not (D.find(d, "reservoir") or D.find(d, "trough")):
        problems.append("no 12x15 mL reservoir")
    deep = [p for p in D.plates(d) if p.num_items == 96 and p.get_item(0).max_volume >= 1000]
    if not deep:
        problems.append("no 96-well 2 mL deep plate")
    caps = sorted({t.get_item(0).tracker.get_tip().maximal_volume for t in D.tip_racks(d)}) \
           if D.tip_racks(d) else []
    if not any(c >= 1000 for c in caps):
        problems.append("no 1000 uL tip rack")
    if not any(200 <= c < 1000 for c in caps):
        problems.append("no 300 uL tip rack")
    return (not problems), "; ".join(problems)
await check("02.1a deck contents", _deck1)

async def _run_ex1():
    # Re-run the protocol on a fresh deck rather than reading the notebook's
    # `deck`: by the time the probe runs, that name belongs to exercise 3, and
    # grading exercise 1 against exercise 3's deck fails every submission.
    global deck, lh
    deck = await deck_exercise_1()
    lh = await visualize_deck(deck, LiquidHandlerChatterboxBackend())
    await run_protocol_exercise_1(deck, lh)
    # The 96-well plate, not "the plate with the biggest wells" -- the 12 x 15 mL
    # reservoir wins that comparison by a factor of six.
    plate = next((p for p in D.plates(deck) if p.num_items == 96), None)
    if plate is None:
        raise ValueError("no 96-well plate on the deck")
    return D.volumes_by_id(plate)

try:
    _ex1_vols, _ex1_error = await _run_ex1(), None
except Exception as exc:  # replayed inside each check, so NameError still reads "not attempted"
    _ex1_vols, _ex1_error = None, exc

def _transfer(well, low, high):
    # Only B7 and F12 have a volume the prompt fixes outright. The rest are
    # bounded, because the last two steps take liquid back off the plate: A3
    # gets 50 uL *out of D12*, and F12 needs 25 uL more Dye 1 than the reservoir
    # still holds, which the hint says to make up "somewhere else on the plate".
    def fn():
        if _ex1_error is not None:
            raise _ex1_error
        got = _ex1_vols.get(well, 0.0)
        ok = low - 1 <= got <= high + 1
        want = f"{low:.0f}" if low == high else f"{low:.0f}-{high:.0f}"
        return ok, "" if ok else f"{well}: expected {want} uL, found {got:.1f}"
    return fn

await check("02.1b 100 uL of Dye 1 to A1", _transfer("A1", 75.0, 100.0))
await check("02.1c 200 uL of Dye 2 to B7", _transfer("B7", 200.0, 200.0))
await check("02.1d 50 uL of Dyes 1 and 3 to C9", _transfer("C9", 75.0, 100.0))
await check("02.1e 25 uL of Dyes 1-4 to D12", _transfer("D12", 25.0, 50.0))
await check("02.1f Dye 1 + D12 to A3", _transfer("A3", 75.0, 100.0))
await check("02.1g 1800 uL to F12", _transfer("F12", 1800.0, 1800.0))
''',
        },
        {
            "id": "02.2",
            "ask": "Rainbow: 300 uL primaries on one channel; pipette_col_exercise_2 on 8 channels, "
                   "mixing with mix_col_exercise_2 after the second dye, tips discarded outside the mix",
            # Gradesheet: "Deck Setup correct" 2.5; "Moves 300 uL of each dye to
            # columns 1, 3, 5" 2.5; "Uses 8 channels for all operations" 2.5;
            # "Mixing function invoked at the correct time" 2.5; "Correct
            # aspiration/dispensing in for loop" 2.5; "Correct delay (0.5s)"
            # 1.25; "Discard tips outside of function" 1.25.
            "weights": {"02.2a": 2.5, "02.2b": 2.5, "02.2c": 2.5, "02.2d": 2.5,
                        "02.2e": 2.5, "02.2f": 1.25, "02.2g": 1.25},
            "source": r'''
async def _deck2():
    d = await deck_exercise_2()
    problems = []
    if not [p for p in D.plates(d) if p.num_items == 96 and D.close(p.get_item(0).max_volume, 360.0, 40.0)]:
        problems.append("no 96-well 360 uL plate")
    if not [p for p in D.plates(d) if 3 <= p.num_items <= 12 and p.get_item(0).max_volume >= 10_000]:
        problems.append("no 12x15 mL reservoir")
    caps = [t.get_item(0).tracker.get_tip().maximal_volume for t in D.tip_racks(d)]
    if not any(200 <= c < 1000 for c in caps):
        problems.append("no 300 uL tip rack")
    return (not problems), "; ".join(problems)
await check("02.2a deck contents", _deck2)

async def _run_ex2():
    global deck, lh
    deck = await deck_exercise_2()
    lh = await visualize_deck(deck, LiquidHandlerChatterboxBackend())
    with S.recording(globals(), lh) as log, \
         S.spying(globals(), log, "mix_col_exercise_2", "pipette_col_exercise_2"):
        await run_protocol_exercise_2(deck, lh)
    plate = next(p for p in D.plates(deck) if p.num_items == 96)
    return D.volumes_by_id(plate), log

try:
    (_ex2_vols, _ex2_log), _ex2_error = await _run_ex2(), None
except Exception as exc:
    _ex2_vols = _ex2_log = None
    _ex2_error = exc

def _ex2():
    if _ex2_error is not None:
        raise _ex2_error
    return _ex2_vols, _ex2_log

def _rainbow():
    # Each primary column gets 300 uL and gives 100 uL to each of its two
    # neighbours, so primaries end at 100 uL and the blends at 200 uL.
    vols, _ = _ex2()
    wrong = []
    for column, want in ((1, 100), (2, 200), (3, 100), (4, 200), (5, 100), (6, 200)):
        got = [vols.get(f"{row}{column}", 0.0) for row in "ABCDEFGH"]
        if not all(D.close(v, want, 2.0) for v in got):
            wrong.append(f"column {column}: expected {want} uL in every well, found {sorted(set(round(v) for v in got))}")
    return (not wrong), "; ".join(wrong[:3])
await check("02.2b rainbow columns 1-6", _rainbow)

def _col_calls():
    _, log = _ex2()
    calls = log.calls("pipette_col_exercise_2")
    if len(calls) < 3:
        raise ValueError(f"pipette_col_exercise_2 ran {len(calls)} time(s); orange, green and violet need 3")
    return calls

def _eight_channels():
    # The hints ask for 8-channel aspirates and dispenses; how the 8 tips get
    # picked up (one call or eight) is left open.
    narrow = [e for c in _col_calls() for e in c["events"]
              if e["kind"] in ("aspirate", "dispense") and e["channels"] != 8]
    if narrow:
        e = narrow[0]
        return False, f"{len(narrow)} operation(s) in pipette_col_exercise_2 used fewer than 8 channels (e.g. {e['kind']} on {e['channels']})"
    return True, ""
await check("02.2c pipette_col uses 8 channels", _eight_channels)

def _mix_after_second_dye():
    for call in _col_calls():
        dispenses = 0
        for e in call["events"]:
            if e["kind"] == "dispense":
                dispenses += 1
            if e["kind"] == "enter" and e["name"] == "mix_col_exercise_2":
                if dispenses < 2:
                    return False, "mix_col_exercise_2 is called before both dyes are in the column"
                break
        else:
            return False, "pipette_col_exercise_2 never calls mix_col_exercise_2"
    return True, ""
await check("02.2d mixes after the second dye", _mix_after_second_dye)

def _mix_calls():
    _, log = _ex2()
    calls = log.calls("mix_col_exercise_2")
    if not calls:
        raise ValueError("mix_col_exercise_2 never ran")
    return calls

def _mix_cycles():
    for call in _mix_calls():
        ops = [e["kind"] for e in call["events"] if e["kind"] in ("aspirate", "dispense")]
        if not ops or ops != ["aspirate", "dispense"] * (len(ops) // 2):
            return False, f"expected repeated aspirate-then-dispense rounds, got {ops[:6]}"
    return True, ""
await check("02.2e mix aspirates and dispenses in rounds", _mix_cycles)

def _mix_pause():
    for call in _mix_calls():
        rounds = sum(1 for e in call["events"] if e["kind"] == "aspirate")
        pauses = [e["seconds"] for e in call["events"] if e["kind"] == "sleep"]
        if sum(1 for p in pauses if D.close(p, 0.5, 0.05)) < rounds:
            return False, f"each mixing round should pause 0.5 s; pauses were {pauses[:6]} for {rounds} round(s)"
    return True, ""
await check("02.2f mix pauses 0.5 s", _mix_pause)

def _mix_keeps_tips():
    for call in _mix_calls():
        if any(e["kind"] in ("discard_tips", "drop_tips", "return_tips") for e in call["events"]):
            return False, "mix_col_exercise_2 discards its tips; that belongs in pipette_col_exercise_2"
    return True, ""
await check("02.2g tips discarded outside the mix", _mix_keeps_tips)
''',
        },
        {
            "id": "02.3",
            "ask": "OT-2 deck (4 stock troughs, 2 deep plates, 2+2 tip racks), 1.2x diluent, "
                   "480 uL of each dye in the first column of its band",
            # Gradesheet: "Deck Setup correct (reservoirs filled with 100 mL)"
            # 2.5 (split a/d); "Correct diluent volume" 2.5; "Initial Pipette
            # Column code" 2.5; "Correctly calls initial pipette col code once
            # per color" 1.25.
            "weights": {"02.3a": 1.25, "02.3b": 2.5, "02.3c": 2.5, "02.3d": 1.25, "02.3e": 1.25},
            "source": r"""
async def _dilution_deck():
    d = await deck_exercise_3()
    problems = []
    # The prompt names the deck, so the deck is fair to check; slot assignment
    # ("most -> least sterile") is not, and is graded by eye.
    if "OT" not in type(d).__name__:
        problems.append(f"expected an Opentrons deck, got {type(d).__name__}")
    # Structural, not by name: a stock trough is a vessel that holds 100 mL,
    # a dilution plate is 96 deep wells. "Deep-well" is not given a volume, and
    # sold 96-deep-well plates start at 1 mL.
    troughs = [p for p in D.plates(d)
               if p.num_items <= 12 and p.get_item(0).max_volume >= 100_000]
    if len(troughs) < 4:
        problems.append(f"expected 4 reservoirs holding 100 mL each, found {len(troughs)}")
    deep = [p for p in D.plates(d) if p.num_items == 96 and p.get_item(0).max_volume >= 1000]
    if len(deep) < 2:
        problems.append(f"expected 2 96-deep-well plates, found {len(deep)}")
    caps = [t.get_item(0).tracker.get_tip().maximal_volume for t in D.tip_racks(d)]
    if sum(1 for c in caps if c >= 1000) < 2:
        problems.append("expected 2 boxes of 1000 uL tips")
    if sum(1 for c in caps if 200 <= c < 1000) < 2:
        problems.append("expected 2 boxes of 300 uL tips")
    return (not problems), "; ".join(problems)
await check("02.3a deck contents", _dilution_deck)

def _diluent_volume():
    # 11 steps x 420 uL x 3 replicates x 3 colours, x 1.2. The value is checked,
    # not the arithmetic that produced it, so any correct route passes.
    want = 1.2 * 3 * 3 * 11 * 420
    got = float(DILUENT_VOLUME)
    if not D.close(got, want, want * 0.02):
        return False, (f"DILUENT_VOLUME is {got:.0f} uL, which is not 1.2x the diluent "
                       "11 dilution steps in triplicate across three colours consume")
    return True, ""
await check("02.3b diluent volume", _diluent_volume)

def _bands(deck):
    # Which plate is "the first" is the student's naming, not deck order: the
    # first plate is the one carrying two bands (rows A-C and E-G), the second
    # carries one. Fall back to slot order only when that does not decide it.
    ps = [p for p in D.plates(deck) if p.num_items == 96]
    ps.sort(key=lambda p: (D.slot_of(deck, p) is None, D.slot_of(deck, p)))
    if len(ps) < 2:
        raise ValueError(f"expected at least 2 dilution plates, found {len(ps)}")
    two = [p for p in ps if D.volumes_by_id(p).get("E1", 0.0) > 1.0]
    if len(two) == 1:
        first = two[0]
        rest = [p for p in ps if p is not first]
        second = next((p for p in rest if D.volumes_by_id(p).get("A1", 0.0) > 1.0), rest[0])
        return first, second
    return ps[0], ps[1]

async def _run_ex3():
    # Build and run here rather than reading the notebook's globals: by the time
    # the probe runs, `deck` belongs to exercise 4.
    global deck, lh
    deck = await deck_exercise_3()
    lh = await visualize_deck(deck, LiquidHandlerChatterboxBackend())
    with S.recording(globals(), lh) as log, S.spying(globals(), log, "initial_col_pipette_exercise_3"):
        await run_protocol_exercise_3(deck, lh)
    return deck, log

try:
    (_ex3_deck, _ex3_log), _ex3_error = await _run_ex3(), None
except Exception as exc:
    _ex3_deck = _ex3_log = None
    _ex3_error = exc

def _ex3():
    if _ex3_error is not None:
        raise _ex3_error
    return _ex3_deck, _ex3_log

def _stocks():
    d, _ = _ex3()
    first, second = _bands(d)
    problems = []
    for plate, rows, label in ((first, "ABC", "red"), (first, "EFG", "blue"),
                               (second, "ABC", "yellow")):
        vols = D.volumes_by_id(plate)
        for row in rows:
            got = vols.get(f"{row}1", 0.0)
            if not D.close(got, 480.0, 5.0):
                problems.append(f"{label} {row}1 holds {got:.0f} uL, expected 480")
    # Nothing but the stock columns should have been touched yet.
    for plate in (first, second):
        spilled = [w for w, v in D.volumes_by_id(plate).items() if v > 1.0 and w[1:] != "1"]
        if spilled:
            problems.append(f"{plate.name}: liquid outside column 1 ({len(spilled)} well(s))")
    return (not problems), "; ".join(problems[:4])
await check("02.3c stock columns", _stocks)

def _filled():
    # After exercise 3, each dye trough has given 3 x 480 uL to its band, and
    # the diluent trough is untouched.
    d, _ = _ex3()
    troughs = [p for p in D.plates(d) if p.num_items <= 12 and p.get_item(0).max_volume >= 100_000]
    held = sorted(D.total_volume(t) for t in troughs)
    dyes = sum(1 for v in held if D.close(v, 100_000 - 3 * 480, 50.0))
    diluent = sum(1 for v in held if D.close(v, 1.2 * 3 * 3 * 11 * 420, 0.02 * 49_896))
    if dyes < 3 or diluent < 1:
        return False, (f"expected three dye troughs at 100 mL (98.56 mL after the stock columns) "
                       f"and one at 1.2x the diluent; troughs hold {[round(v) for v in held]} uL")
    return True, ""
await check("02.3d reservoirs filled", _filled)

def _once_per_dye():
    _, log = _ex3()
    n = len(log.calls("initial_col_pipette_exercise_3"))
    return n == 3, "" if n == 3 else f"initial_col_pipette_exercise_3 ran {n} time(s); it should run once per dye"
await check("02.3e initial column pipetted once per dye", _once_per_dye)
""",
        },
        {
            "id": "02.4",
            "ask": "12-point 1:7 serial dilutions in triplicate: red A-C plate 1, blue E-G plate 1, yellow A-C plate 2",
            # Gradesheet: aspiration + dispensing 5; "Correct tip spot retrieval
            # ... 3 tips" 2.5; concentration calculation + report 5; prepare
            # generators 2.5; mix cycle 1.25; "0.75 s delay and 3 mixes" 1.25;
            # "calls pipette triplicate dilutions code 3x" 1.25.
            "weights": {"02.4a": 5.0, "02.4b": 2.5, "02.4c": 5.0, "02.4d": 2.5,
                        "02.4e": 1.25, "02.4f": 1.25, "02.4g": 1.25},
            "source": r"""
async def _run_ex4():
    # Same reason as 02.1b: build the deck and run the protocol here rather than
    # reading whatever globals the notebook finished with.
    global deck, lh
    deck = await deck_exercise_3()
    lh = await visualize_deck(deck, LiquidHandlerChatterboxBackend())

    # `run_protocol_exercise_4` calls exercise 3 itself to build the stock
    # columns -- running it here as well would send the corner-tip pick-up
    # through the same three spots twice and raise NoTipError.
    try:
        with S.recording(globals(), lh) as log, \
             S.spying(globals(), log, "pipette_triplicate_dilutions_exercise_4", "mix_col_exercise_4"):
            await run_protocol_exercise_4(deck, lh)
    except Exception as exc:
        # Exercise 4 runs on exercise 3's deck and stocks, so a broken exercise 3
        # fails here too. Say which one broke: "no liquid in row A" would send the
        # student looking in the wrong exercise. Only paid on failure.
        try:
            deck = await deck_exercise_3()
            lh = await visualize_deck(deck, LiquidHandlerChatterboxBackend())
            await run_protocol_exercise_3(deck, lh)
        except Exception as exc3:
            raise RuntimeError(f"blocked by exercise 3: {type(exc3).__name__}: {exc3}")
        raise
    return deck, log

try:
    (_ex4_deck, _ex4_log), _ex4_error = await _run_ex4(), None
except Exception as exc:
    _ex4_deck = _ex4_log = None
    _ex4_error = exc

def _ex4():
    if _ex4_error is not None:
        raise _ex4_error
    return _ex4_deck, _ex4_log

def _dilutions():
    deck, _ = _ex4()
    first, second = _bands(deck)
    problems = []
    def band(plate, rows, label):
        vols = D.volumes_by_id(plate)
        for row in rows:
            series = [vols.get(f"{row}{c}", 0.0) for c in range(1, 13)]
            filled = [v for v in series if v > 1.0]
            if len(filled) < 12:
                problems.append(f"{label} row {row}: expected 12 concentrations, found {len(filled)}")
                return
            # A finished row does not read 480 uL across. Every well but the
            # last has passed 60 uL on to its neighbour, so the row is
            # 420 ... 420, 480.
            final = series[-1]
            if not D.close(final, 480.0, 30.0):
                problems.append(f"{label} row {row}: last well holds {final:.0f} uL, expected ~480")
                return
            carried = final - 60.0
            off = [c for c in range(2, 12) if not D.close(series[c - 1], carried, 30.0)]
            if off:
                problems.append(f"{label} row {row}: {len(off)} well(s) not ~{carried:.0f} uL "
                                "after passing 60 uL on")
            if not D.close(series[0], carried, 30.0):
                problems.append(f"{label} row {row}: stock well holds {series[0]:.0f} uL, "
                                f"expected ~{carried:.0f}")
    band(first, "ABC", "red")
    band(first, "EFG", "blue")
    band(second, "ABC", "yellow")
    return (not problems), "; ".join(problems[:4])
await check("02.4a serial dilutions", _dilutions)

def _triplicate_calls():
    _, log = _ex4()
    calls = log.calls("pipette_triplicate_dilutions_exercise_4")
    if not calls:
        raise ValueError("pipette_triplicate_dilutions_exercise_4 never ran")
    return calls

def _three_tips():
    narrow = [e["channels"] for c in _triplicate_calls() for e in c["events"]
              if e["kind"] == "pick_up_tips" and e["channels"] != 3]
    if narrow:
        return False, f"{len(narrow)} tip pick-up(s) used {sorted(set(narrow))} channel(s); triplicate steps use 3"
    return True, ""
await check("02.4b three tips per step", _three_tips)

import re as _re
def _report():
    # Each step is 60 uL into 420 uL, so every concentration is 1/8 of the one
    # before. The report's format is the template's; only its numbers are read.
    for call in _triplicate_calls():
        # Only the dilution lines; some reports open with the stock's own line.
        report = [line for line in (call["result"] or []) if "End" in str(line)]
        if len(report) != 11:
            return False, f"expected 11 concentration lines per colour, got {len(report)}"
        for i, line in enumerate(report):
            numbers = [float(x) for x in _re.findall(r"[-+]?\d*\.?\d+(?:[eE][-+]?\d+)?", str(line).split("End", 1)[-1])]
            want = 0.125 ** (i + 1)
            # 1% so a report printed to three significant figures still reads right.
            if not numbers or abs(numbers[0] - want) > 0.01 * want:
                return False, f"dilution {i + 1}: reported {numbers[0] if numbers else None} M, expected {want:.6g} M"
    return True, ""
await check("02.4c concentration report", _report)

async def _generators():
    d = await deck_exercise_3()
    racks = D.tip_racks(d)
    small = [r for r in racks if r.get_item(0).tracker.get_tip().maximal_volume < 1000]
    large = [r for r in racks if r.get_item(0).tracker.get_tip().maximal_volume >= 1000]
    g300, g1000 = prepare_generators_exercise_4(small, large)
    a, b = await anext(g300), await anext(g300)
    c = await anext(g1000)
    problems = []
    if a.parent not in small or b.parent not in small:
        problems.append("the first generator should hand out spots from the 300 uL racks")
    if c.parent not in large:
        problems.append("the second generator should hand out spots from the 1000 uL racks")
    if a is b:
        problems.append("the generator handed out the same tip spot twice")
    return (not problems), "; ".join(problems)
await check("02.4d tip generators", _generators)

def _mix4_calls():
    _, log = _ex4()
    calls = log.calls("mix_col_exercise_4")
    if not calls:
        raise ValueError("mix_col_exercise_4 never ran")
    return calls

def _mix4_cycles():
    for call in _mix4_calls():
        ops = [e["kind"] for e in call["events"] if e["kind"] in ("aspirate", "dispense")]
        if ops != ["aspirate", "dispense"] * 3:
            return False, f"each mix should be 3 aspirate-then-dispense rounds; got {len(ops) // 2} round(s)"
    return True, ""
await check("02.4e mix is 3 rounds", _mix4_cycles)

def _mix4_pause():
    # "0.75 seconds each": a 0.75 s pause for every round, as 02.2f asks for
    # 0.5 s. Other pauses (say, after the dispense) are not ruled out.
    for call in _mix4_calls():
        rounds = sum(1 for e in call["events"] if e["kind"] == "aspirate")
        pauses = [e["seconds"] for e in call["events"] if e["kind"] == "sleep"]
        if not rounds or sum(1 for p in pauses if D.close(p, 0.75, 0.05)) < rounds:
            return False, f"each mixing round should pause 0.75 s; pauses were {pauses[:6]}"
    return True, ""
await check("02.4f mix pauses 0.75 s", _mix4_pause)

def _once_per_colour():
    n = len(_triplicate_calls())
    return n == 3, "" if n == 3 else f"pipette_triplicate_dilutions_exercise_4 ran {n} time(s); it should run once per colour"
await check("02.4g dilutions run once per colour", _once_per_colour)
""",
        },
    ],

    # ------------------------------------------------------------------ 03
    "03_moving_labware.ipynb": [
        {
            "id": "03.1",
            "ask": "OT-2 gripper: add_plate, add_reservoir, move_labware_row_wise, and the layouts they build",
            # Gradesheet: the three definitions' "functionally correct" lines
            # (1.25, 1.25, 7.5); each execution's names/slots + "functionally
            # correct" (3.5 each) and its line limit (0.5 each).
            "weights": {"03.1a": 1.25, "03.1b": 1.25, "03.1c": 7.5,
                        "03.1d": 3.5, "03.1e": 3.5, "03.1f": 3.5,
                        "03.1g": 0.5, "03.1h": 0.5, "03.1i": 0.5},
            "source": r'''
# Exercise 1's gripper only works on an OT-2, and the notebook's `lh` is a STAR
# by the time the probe runs -- exercise 2 rebuilt it. Each check below gets its
# own empty OT-2, which also means the checks cannot disturb each other.
async def _ot2_handler():
    # Imported here, not taken from the notebook: which labware the student
    # imported is their choice, and a probe must not depend on it.
    from pylabrobot.resources.opentrons import OTDeck
    return await visualize_deck(OTDeck(), LiquidHandlerChatterboxBackend())

def _plain_call(method, args, signature):
    # The exercise defines these methods as plain `def` with a fixed signature,
    # and calls them that way. Say so when that is what broke.
    # While exercise 1 ran, the notebook's `deck` and `lh` were this OT-2, so a
    # method that reads them rather than `self.lh` worked there; let it work here.
    saved = {k: globals().get(k) for k in ("deck", "lh")}
    owner = getattr(method, "__self__", None)
    if getattr(owner, "lh", None) is not None:
        globals().update(deck=owner.lh.deck, lh=owner.lh)
    try:
        result = method(*args)
    except TypeError as exc:
        raise TypeError(f"{exc} -- the exercise defines it as {signature}") from None
    finally:
        globals().update(saved)
    if inspect.isawaitable(result):
        result.close()
        raise TypeError(f"{method.__name__} is `async def`, so calling it does nothing; "
                        f"the exercise defines it as plain `def` {signature}")
    return result

async def _add_plate():
    g = Exercise_1A_Gripper(lh=await _ot2_handler())
    _plain_call(g.add_plate, (6, "graded_probe_plate"), "add_plate(slot, plate_name)")
    hit = [p for p in D.plates(g.lh.deck) if p.name == "graded_probe_plate"]
    if not hit:
        return False, "add_plate did not put a plate on the deck"
    if D.slot_of(g.lh.deck, hit[0]) != 6:
        return False, f"plate landed in slot {D.slot_of(g.lh.deck, hit[0])}, not the slot requested"
    if not D.named_like(hit[0], "cor", "360"):
        return False, f"expected a cor_96_wellplate_360uL_Fb, got {type(hit[0]).__name__}"
    return True, ""
await check("03.1a add_plate", _add_plate)

async def _add_reservoir():
    g = Exercise_1B_Gripper(lh=await _ot2_handler())
    _plain_call(g.add_reservoir, (3, "graded_probe_res", "water", 5000),
                "add_reservoir(slot, reservoir_name, liquid_name, liquid_vol)")
    hit = [r for r in D.walk(g.lh.deck) if r.name == "graded_probe_res"]
    if not hit:
        return False, "add_reservoir did not put a reservoir on the deck"
    if D.slot_of(g.lh.deck, hit[0]) != 3:
        return False, "reservoir landed in the wrong slot"
    if not D.close(D.total_volume(hit[0]), 5000.0, 50.0):
        return False, f"reservoir holds {D.total_volume(hit[0]):.0f} uL, expected the volume requested"
    return True, ""
await check("03.1b add_reservoir", _add_reservoir)

def _row_of(slot):
    return next(r for r in ([1, 2, 3], [4, 5, 6], [7, 8, 9], [10, 11]) if slot in r)

async def _row_wise():
    # Build the layout the exercise builds -- plates on 1, 4, 7, 10 and
    # reservoirs on 2, 5, 8 -- then call the student's mover, rather than
    # inspecting whatever the notebook's globals ended up holding.
    from pylabrobot.resources import cor_96_wellplate_360uL_Fb, VWR_1_troughplate_195000uL_Ub
    g = Exercise_1C_Gripper(lh=await _ot2_handler())
    plate_slots, reservoir_slots = (1, 4, 7, 10), (2, 5, 8)
    for slot in plate_slots:
        g.lh.deck.assign_child_at_slot(cor_96_wellplate_360uL_Fb(name=f"graded_plate_{slot}"), slot)
    for slot in reservoir_slots:
        g.lh.deck.assign_child_at_slot(VWR_1_troughplate_195000uL_Ub(name=f"graded_res_{slot}"), slot)

    for slot in plate_slots:
        _plain_call(g.move_labware_row_wise, (f"graded_plate_{slot}", "right"),
                    "move_labware_row_wise(labware_name, direction)")
    for slot in reservoir_slots:
        _plain_call(g.move_labware_row_wise, (f"graded_res_{slot}", "left"),
                    "move_labware_row_wise(labware_name, direction)")

    # The OT-2's rows are 1-3, 4-6, 7-9, 10-11. Which free slot a labware lands
    # in depends on how the student skips over occupied ones, so what is checked
    # is the requirement: everything moved, in the right direction, without
    # leaving its row.
    problems = []
    for label, slots, direction in (("plate", plate_slots, "right"),
                                    ("reservoir", reservoir_slots, "left")):
        for slot in slots:
            name = f"graded_{'plate' if label == 'plate' else 'res'}_{slot}"
            moved = g.lh.deck.get_slot(g.lh.deck.get_resource(name))
            if moved not in _row_of(slot):
                problems.append(f"{name} left its row: {slot} -> {moved}")
            elif (moved <= slot) if direction == "right" else (moved >= slot):
                problems.append(f"{name} did not move {direction}: {slot} -> {moved}")
    return (not problems), "; ".join(problems[:4])
await check("03.1c move_labware_row_wise", _row_wise)

# What the student's own exercise 1 code built: the deck as it stood after the
# 1.C cell ran (scripts/grade.py snapshots it). The prompt fixes every name,
# slot and volume, and the moves leave one possible end state: plates right to
# 3, 6, 9, 11 and reservoirs left to 1, 4, 7.
def _ex1_built():
    d = _GRADE_SNAPSHOTS.get("03.1")
    if d is None:
        raise NameError("the exercise 1 deck was never built")
    return d

def _slots(d, names):
    out = {}
    for name in names:
        try:
            out[name] = D.slot_of(d, d.get_resource(name))
        except Exception:
            out[name] = None
    return out

_EX1_PLATES = {"plate_1": 1, "plate_2": 4, "plate_3": 7, "plate_X": 10}
_EX1_RESERVOIRS = {"water_reservoir": (2, 10_000), "ethanol_reservoir": (5, 20_211),
                   "bleach_reservoir": (8, 80_000)}

def _ex1_plates():
    d = _ex1_built()
    got = _slots(d, _EX1_PLATES)
    wrong = [f"{n} {'missing' if got[n] is None else f'in slot {got[n]}'}"
             for n, s in _EX1_PLATES.items() if got[n] is None or got[n] not in _row_of(s)]
    return (not wrong), "; ".join(wrong)
await check("03.1d 1.A plates named and placed", _ex1_plates)

def _ex1_reservoirs():
    d = _ex1_built()
    got = _slots(d, _EX1_RESERVOIRS)
    wrong = []
    for name, (slot, volume) in _EX1_RESERVOIRS.items():
        if got[name] is None or got[name] not in _row_of(slot):
            wrong.append(f"{name} {'missing' if got[name] is None else f'in slot {got[name]}'}")
        elif not D.close(D.total_volume(d.get_resource(name)), volume, 1.0):
            wrong.append(f"{name} holds {D.total_volume(d.get_resource(name)):.0f} uL, expected {volume}")
    return (not wrong), "; ".join(wrong)
await check("03.1e 1.B reservoirs named, placed and filled", _ex1_reservoirs)

def _ex1_moved():
    d = _ex1_built()
    want = {"plate_1": 3, "plate_2": 6, "plate_3": 9, "plate_X": 11,
            "water_reservoir": 1, "ethanol_reservoir": 4, "bleach_reservoir": 7}
    got = _slots(d, want)
    wrong = [f"{n}: slot {got[n]}, expected {s}" for n, s in want.items() if got[n] != s]
    return (not wrong), "; ".join(wrong[:4])
await check("03.1f 1.C plates moved right, reservoirs left", _ex1_moved)

def _passed(check_id):
    return any(ok for label, ok, _ in results if label.split()[0] == check_id)

_EX1_STOPS = (r"^gripper\s*=\s*Exercise_", r"^#\s*Exercise\s*\d", r"^await rec\.stop", r"^class ")
def _line_limit(check_id, start, limit, part):
    # The line limit is only worth points once the code does what it is for --
    # otherwise an untouched stub passes it.
    def fn():
        if not _passed(check_id):
            return False, f"{part} has to work before its line count is graded"
        n = S.section_lines(globals(), start, _EX1_STOPS)
        if n is None:
            return True, f"not measured: the {part} code was not found after its `gripper = ...` line"
        return n <= limit, "" if n <= limit else f"{part} is {n} lines; the ask is {limit} or fewer"
    return fn

await check("03.1g 1.A in 4 lines or fewer", _line_limit("03.1d", r"^gripper\s*=\s*Exercise_1A_Gripper\(", 4, "1.A"))
await check("03.1h 1.B in 6 lines or fewer", _line_limit("03.1e", r"^gripper\s*=\s*Exercise_1B_Gripper\(", 6, "1.B"))
await check("03.1i 1.C in 6 lines or fewer", _line_limit("03.1f", r"^gripper\s*=\s*Exercise_1C_Gripper\(", 6, "1.C"))
''',
        },
        {
            "id": "03.2",
            "ask": "STAR gripper: move_plate, move_carrier_to_rails, add_carrier, add_lids, the B-D moves, "
                   "and the T-P-T-P-T-P staircase from rail 7",
            # Gradesheet: 2A 3.75; plate mover 3.75; rail move 3.75; add carrier
            # 1.25 + 2.5; add lids 3.75; 2B execution 1.0 + 0.5 lines; 2C
            # execution 2.5 + 1.0 + 0.5 lines; 2D lids 1.875 and moves 1.875;
            # 2E pattern, items, lids 2.5 each, pauses 1.25.
            "weights": {"03.2a": 0, "03.2b": 3.75, "03.2c": 3.75, "03.2d": 3.75, "03.2e": 3.75,
                        "03.2f": 3.75, "03.2g": 3.5, "03.2h": 1.0, "03.2i": 1.875, "03.2j": 1.875,
                        "03.2k": 0.5, "03.2l": 0.5, "03.2m": 2.5, "03.2n": 2.5, "03.2o": 2.5,
                        "03.2p": 1.25},
            "source": r'''
def _gripper_api():
    g = Exercise_2D_Gripper(lh)
    missing = [m for m in ("get_labware_by_name", "move_plate", "move_carrier_to_rails", "add_carrier", "add_lids")
               if not callable(getattr(g, m, None))]
    return (not missing), (f"not implemented: {', '.join(missing)}" if missing else "")
await check("03.2a gripper methods", _gripper_api)

# Each definition is tested on its own fresh copy of the exercise 2 deck
# (make_deck, from the notebook's DO NOT MODIFY cell), calling the methods with
# the arguments in the order the exercise gives them.
async def _star():
    return await visualize_deck(make_deck(), LiquidHandlerChatterboxBackend())

def _no_coroutine(result, name):
    if inspect.isawaitable(result):
        result.close()
        raise TypeError(f"{name} is `async def`; the exercise defines it as plain `def`")
    return result

async def _init_and_lookup():
    handler = await _star()
    g = Exercise_2A_Gripper(handler)
    if getattr(g, "lh", None) is not handler:
        return False, "__init__ should keep the liquid handler as self.lh"
    want = handler.deck.get_resource("plate_carrier_0")
    got = _no_coroutine(g.get_labware_by_name("plate_carrier_0"), "get_labware_by_name")
    return got is want, "" if got is want else "get_labware_by_name did not return the named resource"
await check("03.2b 2.A __init__ and get_labware_by_name", _init_and_lookup)

async def _move_plate():
    handler = await _star()
    g = Exercise_2B_Gripper(handler)
    with S.recording(globals()) as log:
        _no_coroutine(g.move_plate("plate_carrier_0", "plate_0", "plate_carrier_1", 2), "move_plate")
    plate = handler.deck.get_resource("plate_0")
    carrier = D.carrier_of(plate)
    if carrier is None or carrier.name != "plate_carrier_1" or D.site_of(plate) != 2:
        where = f"{carrier.name if carrier else 'no carrier'} site {D.site_of(plate)}"
        return False, f"plate_0 should be on plate_carrier_1 site 2; it is on {where}"
    return True, ""
await check("03.2c 2.B move_plate", _move_plate)

async def _move_carrier():
    handler = await _star()
    g = Exercise_2C_Gripper(handler)
    carrier = handler.deck.get_resource("plate_carrier_1")
    target = 40 if D.rail_of(handler.deck, carrier) != 40 else 30
    _no_coroutine(g.move_carrier_to_rails("plate_carrier_1", target), "move_carrier_to_rails")
    got = D.rail_of(handler.deck, handler.deck.get_resource("plate_carrier_1"))
    return got == target, "" if got == target else f"plate_carrier_1 is on rail {got}, expected {target}"
await check("03.2d 2.C move_carrier_to_rails", _move_carrier)

async def _add_carrier():
    from pylabrobot.resources import PlateCarrier, TipCarrier
    handler = await _star()
    g = Exercise_2C_Gripper(handler)
    problems = []
    for kind, rail, test in (("tip_carrier", 30, lambda c: isinstance(c, TipCarrier)),
                             ("plate_carrier", 37, lambda c: isinstance(c, PlateCarrier)),
                             ("trough_carrier", 44, lambda c: "trough" in f"{type(c).__name__} {c.model}".lower())):
        name = f"graded_{kind}"
        try:
            _no_coroutine(g.add_carrier(kind, name, rail), "add_carrier")
            c = handler.deck.get_resource(name)
        except Exception as exc:
            problems.append(f"{kind}: {type(exc).__name__}: {exc}")
            continue
        if not test(c):
            problems.append(f"{kind} added a {type(c).__name__}")
        elif D.rail_of(handler.deck, c) != rail:
            problems.append(f"{kind} landed on rail {D.rail_of(handler.deck, c)}, not {rail}")
    return (not problems), "; ".join(problems)
await check("03.2e 2.C add_carrier for all three types", _add_carrier)

async def _add_lids():
    handler = await _star()
    g = Exercise_2D_Gripper(handler)
    _no_coroutine(g.add_lids("plate_carrier_0", 3), "add_lids")
    plates = D.on_carrier(handler.deck.get_resource("plate_carrier_0"))
    lidded = [getattr(p, "lid", None) is not None for p in plates]
    names = [p.lid.name for p in plates if getattr(p, "lid", None) is not None]
    if lidded[:3] != [True] * 3 or any(lidded[3:]):
        return False, f"add_lids(carrier, 3) should lid sites 0-2 only; lidded sites: {[i for i, l in enumerate(lidded) if l]}"
    if len(set(names)) != len(names):
        return False, "every lid needs its own unique name"
    return True, ""
await check("03.2f 2.D add_lids from the bottom up", _add_lids)

# What the student's own B-D code did to the exercise 2 deck, as it stood after
# the 2.D cell (scripts/grade.py snapshots it). 2.B moves all five plates to
# plate_carrier_1, 2.C sends the empty plate_carrier_0 to rail 49 and adds a tip
# carrier at rail 5, and 2.D lids plates 0-3 and moves only those to the other
# carrier -- so plate_4 is the one plate left on plate_carrier_1.
def _bd_built():
    d = _GRADE_SNAPSHOTS.get("03.2")
    if d is None:
        raise NameError("the exercise 2 deck was never built")
    return d

def _bd_rails():
    from pylabrobot.resources import TipCarrier
    d = _bd_built()
    problems = []
    rail = D.rail_of(d, d.get_resource("plate_carrier_0"))
    if rail != 49:
        problems.append(f"plate_carrier_0 is on rail {rail}; the farthest right it fits is 49")
    if 5 not in [D.rail_of(d, c) for c in D.carriers(d) if isinstance(c, TipCarrier)]:
        problems.append("no tip carrier on rail 5")
    return (not problems), "; ".join(problems)
await check("03.2g 2.C carrier to rail 49, tip carrier at rail 5", _bd_rails)

def _bd_moved():
    d = _bd_built()
    plate = d.get_resource("plate_4")
    carrier = D.carrier_of(plate)
    if carrier is None or carrier.name != "plate_carrier_1":
        return False, f"plate_4 should have moved to plate_carrier_1; it is on {carrier.name if carrier else 'no carrier'}"
    return True, ""
await check("03.2h 2.B plates moved to plate_carrier_1", _bd_moved)

def _bd_lids():
    d = _bd_built()
    lidded = sorted(p.name for p in D.plates(d) if getattr(p, "lid", None) is not None)
    want = ["plate_0", "plate_1", "plate_2", "plate_3"]
    return lidded == want, "" if lidded == want else f"lidded plates are {lidded}, expected {want}"
await check("03.2i 2.D lids on the first four plates", _bd_lids)

def _bd_lidded_moved():
    d = _bd_built()
    wrong = []
    for p in D.plates(d):
        carrier = D.carrier_of(p)
        if getattr(p, "lid", None) is not None and carrier is not None and carrier.name == "plate_carrier_1":
            wrong.append(f"{p.name} still on plate_carrier_1")
    if not [p for p in D.plates(d) if getattr(p, "lid", None) is not None]:
        wrong.append("no lidded plates to move")
    return (not wrong), "; ".join(wrong)
await check("03.2j 2.D lidded plates moved to the other carrier", _bd_lidded_moved)

await check("03.2k 2.B in 3 lines or fewer", _line_limit("03.2h", r"^gripper\s*=\s*Exercise_2B_Gripper\(", 3, "2.B"))
# Gated on move_carrier_to_rails working, not on the rail being right: 03.2g
# already takes the points for a wrong rail.
await check("03.2l 2.C in 3 lines or fewer", _line_limit("03.2d",r"^gripper\s*=\s*Exercise_2C_Gripper\(", 3, "2.C"))

# Part E runs here, once, on a fresh mis-configured staircase -- not read off
# whatever deck the notebook finished with, so a protocol run twice, or a later
# cell that rebuilds the deck, cannot change the grade.
async def _run_part_e():
    handler = await visualize_deck(make_incomplete_staircase(), LiquidHandlerChatterboxBackend())
    g = Exercise_2D_Gripper(handler)
    with S.recording(globals()) as log:
        result = exercise_2e_protocol(g)
        if inspect.isawaitable(result):
            await result
    return handler.deck, log

try:
    (_e_deck, _e_log), _e_error = await _run_part_e(), None
except Exception as exc:
    _e_deck = _e_log = None
    _e_error = exc

def _part_e():
    if _e_error is not None:
        raise _e_error
    return _e_deck, _e_log

def _stairs():
    from pylabrobot.resources import PlateCarrier
    d, _ = _part_e()
    placed = sorted((D.rail_of(d, c), c) for c in D.carriers(d) if D.rail_of(d, c) is not None)
    return [(rail, "P" if isinstance(c, PlateCarrier) else "T", c) for rail, c in placed]

def _e_pattern():
    stairs = _stairs()
    letters = "".join(k for _, k, _ in stairs)
    rails = [r for r, _, _ in stairs]
    if letters != "TPTPTP":
        return False, f"carriers should alternate T-P-T-P-T-P; found {letters}"
    if rails[0] != 7:
        return False, f"the staircase should start with a tip carrier at rail 7; found {rails[0]}"
    if any(b - a < 7 for a, b in zip(rails, rails[1:])):
        return False, f"carriers need a free rail between them; rails are {rails}"
    return True, ""
await check("03.2m 2.E T-P-T-P-T-P from rail 7", _e_pattern)

def _e_items():
    counts = [len(D.on_carrier(c)) for _, _, c in _stairs()]
    return counts == [0, 1, 2, 3, 4, 5], "" if counts == [0, 1, 2, 3, 4, 5] else f"items left to right are {counts}, not 0-5"
await check("03.2n 2.E 0-1-2-3-4-5 items", _e_items)

def _e_lids():
    wrong = []
    for _, kind, c in _stairs():
        if kind != "P":
            continue
        plates = D.on_carrier(c)
        for i, p in enumerate(plates):
            top = i == len(plates) - 1
            if (getattr(p, "lid", None) is not None) == top:
                wrong.append(f"{c.name}: {p.name} {'should not' if top else 'should'} have a lid")
    if not _stairs():
        wrong.append("no carriers")
    return (not wrong), "; ".join(wrong[:3])
await check("03.2o 2.E lids on all but the top plate", _e_lids)

def _e_pauses():
    _, log = _part_e()
    pauses = [e["seconds"] for e in log.of("sleep") if e["seconds"] >= 0.5 - 0.05]
    return bool(pauses), "" if pauses else "no 0.5 s pauses between moves"
await check("03.2p moves pause 0.5 s", _e_pauses)
''',
        },
    ],

    # ------------------------------------------------------------------ 04
    "04_modular_cloning.ipynb": [
        {
            "id": "04.1",
            "ask": "add_fragments() puts each fragment's volume in its well, from the CSV it is given",
            # Gradesheet: "data extracted correctly" 5 + "Liquids set correctly"
            # 2.5; "read_csv() used correctly" 2.5.
            "weights": {"04.1a": 7.5, "04.1b": 2.5},
            "source": r'''
import os as _os
_DATA = _os.path.join(_os.path.dirname(_os.getcwd()), "data")

def _fragment_groups_match(d, df):
    plates = [p for p in D.plates(d) if p.num_items == 96]
    problems = []
    # Which deck plate a plate_id maps to is the student's choice, so each group
    # of fragments only has to match *some* plate, one group per plate.
    unclaimed = list(plates)
    for plate_id, group in df.groupby("plate_id"):
        wanted = {r["well_id"]: float(r["volume (uL)"]) for _, r in group.iterrows()}
        match = next((p for p in unclaimed
                      if all(D.close(D.volumes_by_id(p).get(w, 0.0), v, 1.0)
                             for w, v in wanted.items())), None)
        if match is None:
            problems.append(f"no plate holds the volumes the CSV lists for plate {plate_id}")
        else:
            unclaimed.remove(match)
    return problems

def _add_fragments_to(d, path):
    # In the notebook, `deck` and `lh.deck` are the deck add_fragments is
    # given, so a function that writes to either global works there. Point
    # them at this deck for the call, so it works here too.
    import types
    saved = {k: globals().get(k) for k in ("deck", "lh")}
    lh_ = saved["lh"] if saved["lh"] is not None else types.SimpleNamespace()
    old_deck = getattr(lh_, "deck", None)
    try:
        globals()["deck"] = d
        try:
            lh_.deck = d
        except Exception:
            lh_ = types.SimpleNamespace(deck=d)
        globals()["lh"] = lh_
        add_fragments(d, path)
    finally:
        if saved["lh"] is not None and old_deck is not None:
            try:
                saved["lh"].deck = old_deck
            except Exception:
                pass
        globals().update(saved)

async def _add_fragments():
    import pandas as pd
    # A fresh deck: the notebook's `deck` has been through exercise 3, which
    # takes 30 uL out of the fragment wells this check is about. And the 288
    # fragments live on *three* plates of 96, so there is no one plate holding
    # them all.
    d = await make_golden_gate_ot2()
    _add_fragments_to(d, _os.path.join(_DATA, "fragments.csv"))
    problems = _fragment_groups_match(d, pd.read_csv(_os.path.join(_DATA, "fragments.csv")))
    return (not problems), "; ".join(problems[:3])
await check("04.1a add_fragments", _add_fragments)

async def _uses_path():
    # The same table with every volume shifted by 5 uL (well past the 1 uL
    # tolerance), saved somewhere else: a function that reads the path it is
    # given picks up the new volumes.
    import pandas as pd, tempfile
    df = pd.read_csv(_os.path.join(_DATA, "fragments.csv"))
    df["volume (uL)"] = df["volume (uL)"] + 5.0
    path = _os.path.join(tempfile.mkdtemp(), "fragments_graded.csv")
    df.to_csv(path, index=False)
    d = await make_golden_gate_ot2()
    _add_fragments_to(d, path)
    problems = _fragment_groups_match(d, df)
    return (not problems), "" if not problems else "add_fragments does not read the CSV path it is given"
await check("04.1b add_fragments reads the path it is given", _uses_path)
''',
        },
        {
            "id": "04.2",
            "ask": "convert_well_id, get_well and extract_fragment_combinations",
            # Gradesheet: convert 2.5; get_well filtered + returned 2.5, None/None
            # 1.25, sampling 1.25; extract: loaded, iterrows, validity 7.5 and
            # convert_well_id used 2.5.
            "weights": {"04.2a": 2.5, "04.2b": 2.5, "04.2c": 1.25, "04.2d": 1.25,
                        "04.2e": 7.5, "04.2f": 2.5},
            "source": r'''
# The ask is a *string* in the plate's own format -- "A01" -> "A1" -- not an
# index. Ten and twelve are in here because stripping the zero as text rather
# than through int() gets those wrong.
CASES = {"A01": "A1", "B01": "B1", "H01": "H1", "A02": "A2", "A10": "A10", "H12": "H12"}
def _convert():
    got = {k: convert_well_id(k) for k in CASES}
    wrong = [f"{k} -> {got[k]!r}, expected {v!r}" for k, v in CASES.items() if got[k] != v]
    return (not wrong), "; ".join(wrong[:3])
await check("04.2a convert_well_id", _convert)

def _fragments_df():
    import pandas as pd
    return pd.read_csv(_os.path.join(_DATA, "fragments.csv"))

def _get_well():
    df = _fragments_df()
    misses = []
    for fragment_id in df["fragment_id"].head(10):
        result = get_well(fragment_id, df)
        # The ask is `well_id, plate_name`, where plate_name is the deck's name
        # for the plate (plate_id 1 is "fragments_0"). A fragment in several
        # wells may come back as any one of them -- get_well samples.
        rows = df[df["fragment_id"] == fragment_id]
        valid = {(r["well_id"], f"fragments_{int(r['plate_id']) - 1}") for _, r in rows.iterrows()}
        if not isinstance(result, tuple) or tuple(result) not in valid:
            misses.append(f"{fragment_id} -> {result!r}")
    if misses:
        return False, f"{len(misses)} of 10 resolved wrong (want (well_id, 'fragments_N')): " + "; ".join(misses[:3])
    return True, ""
await check("04.2b get_well returns well and plate name", _get_well)

def _get_well_missing():
    # A fragment that is not in the table at all is the case the work orders
    # depend on: it has to be reported, not invented.
    absent = get_well("NOT_A_FRAGMENT", _fragments_df())
    if absent != (None, None):
        return False, f"a fragment that is not in the table returned {absent!r}, expected (None, None)"
    return True, ""
await check("04.2c get_well reports a missing fragment", _get_well_missing)

def _get_well_samples():
    df = _fragments_df()
    counts = df["fragment_id"].value_counts()
    fragment_id = counts.index[0]
    seen = {tuple(get_well(fragment_id, df)) for _ in range(40)}
    if len(seen) < 2:
        return False, f"{fragment_id} is in {counts.iloc[0]} wells, but 40 calls always returned {seen.pop()}; sample one row"
    return True, ""
await check("04.2d get_well samples one row", _get_well_samples)

def _extracted():
    import pandas as pd
    out = extract_fragment_combinations(_os.path.join(_DATA, "cloning.csv"), _os.path.join(_DATA, "fragments.csv"))
    if out is None:
        raise ValueError("returned None")
    return list(out)  # a generator has no len(); consuming it is the point

def _valid_orders():
    import pandas as pd
    known = set(_fragments_df()["fragment_id"])
    orders = pd.read_csv(_os.path.join(_DATA, "cloning.csv"))
    return orders, [row for _, row in orders.iterrows()
                    if all(f in known for f in row["fragment_tuple"].strip("()").split(","))]

def _extract():
    # How many orders *should* come through: the ones whose three fragments are
    # all in the table. Derived from the data, so the check survives an edit to
    # either CSV.
    yielded = _extracted()
    orders, valid = _valid_orders()
    if len(yielded) != len(valid):
        return False, (f"yielded {len(yielded)} work orders; {len(valid)} of the "
                       f"{len(orders)} have all three fragments in fragments.csv")
    want = sorted(tuple(r["fragment_tuple"].strip("()").split(",")) for r in valid)
    got = sorted(tuple(f) for _, f in yielded)
    if got != want:
        return False, "the yielded fragment tuples are not the valid orders' three fragment IDs"
    return True, ""
await check("04.2e extract_fragment_combinations yields the valid orders", _extract)

def _extract_converted():
    yielded = _extracted()
    if not yielded:
        return False, "nothing yielded"
    if any("0" == str(well)[1:2] for well, _ in yielded):
        return False, "well ids should be converted: 'A01' becomes 'A1'"
    return True, ""
await check("04.2f extract_fragment_combinations converts well ids", _extract_converted)
''',
        },
        {
            "id": "04.3",
            "ask": "run_protocol_exercise_3: 30 uL of each fragment into its order's well, a fresh tip per "
                   "fragment, then mix the 90 uL",
            # Gradesheet: iterate fragments + get_well + 30 uL + extract/call
            # helper 7.5; tip spots 2.5; mixing helper + mix-if-last 5. The GIF
            # and the function descriptions are by hand.
            "weights": {"04.3a": 7.5, "04.3b": 2.5, "04.3c": 5.0},
            "source": r'''
def _plain_id(well_id):
    return well_id[0] + str(int(well_id[1:]))

async def _run_cloning():
    # A fresh deck with the fragments loaded by the grader, not by add_fragments,
    # so a broken exercise 1 does not also fail exercise 3. `deck` and `lh` are
    # rebound too, for helpers that reach for the globals instead of arguments.
    global deck, lh
    df = _fragments_df()
    deck = await make_golden_gate_ot2()
    for _, r in df.iterrows():
        deck.get_resource(f"fragments_{int(r['plate_id']) - 1}").get_well(r["well_id"]).tracker.set_volume(float(r["volume (uL)"]))
    lh = await visualize_deck(deck, LiquidHandlerChatterboxBackend())
    with S.recording(globals(), lh) as log:
        await run_protocol_exercise_3(deck, lh, _os.path.join(_DATA, "fragments.csv"))
    return deck, log

try:
    (_c_deck, _c_log), _c_error = await _run_cloning(), None
except Exception as exc:
    _c_deck = _c_log = None
    _c_error = exc

def _cloning():
    if _c_error is not None:
        raise _c_error
    return _c_deck, _c_log

def _assembled():
    d, _ = _cloning()
    plate = d.get_resource("cloning_plate")
    want = {_plain_id(r["well_id"]) for r in _valid_orders()[1]}
    vols = D.volumes_by_id(plate)
    wrong = [f"{w}: {vols.get(w, 0.0):.0f} uL" for w in sorted(want) if not D.close(vols.get(w, 0.0), 90.0, 1.0)]
    extra = [w for w, v in vols.items() if v > 1.0 and w not in want]
    problems = []
    if wrong:
        problems.append(f"{len(wrong)} of {len(want)} order wells do not hold 90 uL ({', '.join(wrong[:3])})")
    if extra:
        problems.append(f"{len(extra)} well(s) outside the valid orders received liquid")
    return (not problems), "; ".join(problems)
await check("04.3a every valid order gets 3 x 30 uL", _assembled)

def _tip_per_fragment():
    _, log = _cloning()
    picks = [w for e in log.of("pick_up_tips") for w in e["wells"]]
    need = 3 * len(_valid_orders()[1])
    if len(picks) < need:
        return False, f"{len(picks)} tip pick-ups for {need} fragment transfers; use a separate tip for each fragment"
    if len(set(picks)) != len(picks):
        return False, "a tip spot was picked up twice"
    return True, ""
await check("04.3b a fresh tip for each fragment", _tip_per_fragment)

def _mixed():
    # After the third fragment lands in an order's well, that well is mixed
    # (aspirated and dispensed again) before the protocol moves on to the next
    # order. The prompt does not say which tip mixes, so a fresh one is fine.
    _, log = _cloning()
    unmixed, seen = [], {}
    events = log.events
    for i, e in enumerate(events):
        if e["kind"] != "dispense" or not e["wells"]:
            continue
        well = e["wells"][0]
        if not well.startswith("cloning_plate:"):
            continue
        seen[well] = seen.get(well, 0) + 1
        if seen[well] != 3:
            continue
        after = []
        for later in events[i + 1:]:
            touched = later["wells"][0] if later.get("wells") else None
            if later["kind"] == "dispense" and touched and touched.startswith("cloning_plate:") and touched != well:
                break
            if later["kind"] in ("aspirate", "dispense") and touched == well:
                after.append(later["kind"])
        if "aspirate" not in after or "dispense" not in after:
            unmixed.append(well.split(":", 1)[1])
    if not seen:
        return False, "nothing was dispensed into the cloning plate"
    if unmixed:
        return False, f"{len(unmixed)} order well(s) were not mixed after the third fragment (e.g. {unmixed[:3]})"
    return True, ""
await check("04.3c mixes after the third fragment", _mixed)
''',
        },
        {
            "id": "04.4",
            "ask": "verify_results() reports every order that was skipped, with its three fragments",
            # Gradesheet: read/iterate/convert/append 7.5; "CSV Results: correct
            # number of rows and format" 2.5. Ex 0 (pandas) 5 is earned by any
            # working 04 code.
            "weights": {"04.4a": 7.5, "04.4b": 2.5, "04.0": 5.0},
            "source": r'''
async def _verified():
    # A deck in the state a correct exercise 3 leaves it in, built here, so
    # exercise 4 is graded on its own and not on exercise 3's mistakes.
    d = await make_golden_gate_ot2()
    plate = d.get_resource("cloning_plate")
    for r in _valid_orders()[1]:
        plate.get_well(_plain_id(r["well_id"])).tracker.set_volume(90.0)
    out = verify_results(_os.path.join(_DATA, "cloning.csv"), d)
    if out is None:
        raise ValueError("returned None")
    return out

def _unfillable():
    known = set(_fragments_df()["fragment_id"])
    orders, _ = _valid_orders()
    return [row for _, row in orders.iterrows()
            if not all(f in known for f in row["fragment_tuple"].strip("()").split(","))]

async def _verify():
    out = await _verified()
    try:
        n = len(out)
    except TypeError:
        return False, f"expected something iterable per work order, got {type(out).__name__}"
    # The orders that could not be filled are exactly the ones naming a fragment
    # that is not in fragments.csv -- computed from the data rather than written
    # down, so an edit to either CSV cannot silently invalidate this.
    want = len(_unfillable())
    if n != want:
        return False, f"reported {n} incomplete orders; {want} name a fragment that is not on the deck"
    return True, ""
await check("04.4a verify_results finds the skipped orders", _verify)

async def _verify_rows():
    out = await _verified()
    columns = ["well_id", "fragment_x", "fragment_y", "fragment_z"]
    if list(getattr(out, "columns", [])) != columns:
        return False, f"columns should be {columns}"
    got = sorted(tuple(map(str, r)) for r in out[columns[1:]].itertuples(index=False))
    want = sorted(tuple(r["fragment_tuple"].strip("()").split(",")) for r in _unfillable())
    return got == want, "" if got == want else "the fragment columns do not list each skipped order's three fragments"
await check("04.4b results list each skipped order's fragments", _verify_rows)

def _pandas_works():
    ok = any(ok for label, ok, _ in results if label.startswith("04.") and not label.startswith("04.0"))
    return ok, "" if ok else "none of the exercise code ran correctly yet"
await check("04.0 pandas code runs", _pandas_works)
''',
        },
    ],

    # ------------------------------------------------------------------ 05
    "05_interfacing_with_peripherals.ipynb": [
        {
            "id": "05.1",
            "points": 60,
            "ask": "GeneralPlateReader works on any plate size; make_deck builds the dilution deck; "
                   "pipette_vols_careful skips impossible transfers",
            "source": r'''

def _general():
    # The point of the exercise is "any size plate", so check a non-96 plate.
    from pylabrobot.resources import cor_96_wellplate_360uL_Fb
    import tempfile
    r = GeneralPlateReader(tempfile.mkdtemp())
    p = cor_96_wellplate_360uL_Fb(name="graded_probe_reader_plate")
    r.read_plate(p) if len(inspect.signature(r.read_plate).parameters) == 1 else r.read_plate(p, 1.0, 0.1)
    df = getattr(r, "df", None)
    if df is None:
        return False, "read_plate did not populate self.df"
    if df.size == 0:
        return False, "self.df is empty"
    # "Any size plate" means the frame has to match the plate it was handed,
    # which is the whole point of the exercise.
    if df.shape != (p.num_items_y, p.num_items_x):
        return False, (f"self.df is {df.shape[0]}x{df.shape[1]} for a "
                       f"{p.num_items_y}x{p.num_items_x} plate")
    return True, ""
await check("05.1b reads a plate", _general)

def _deck_2():
    d = make_deck() if callable(globals().get("make_deck")) else None
    if d is None:
        return False, "not attempted"
    problems = []
    if not (D.find(d, "reservoir") or D.find(d, "trough")):
        problems.append("no water reservoir")
    if not D.tip_racks(d):
        problems.append("no tips")
    if not D.plates(d):
        problems.append("no DNA plate")
    return (not problems), "; ".join(problems)
await check("05.1c make_deck", _deck_2)

async def _careful():
    # The signature is pre-written in the stub, so checking it grades nothing.
    # What the exercise asks for is the three refusals, so make each of them
    # happen on a real deck and watch whether the well changes.
    from pylabrobot.resources import TipRack
    if not callable(globals().get("pipette_vols_careful")):
        return False, "not attempted"

    d = make_deck(plate_type="24_well", initial_vol=2000)
    handler = await visualize_deck(d, LiquidHandlerChatterboxBackend())
    plate = next(p for p in D.plates(d) if p.num_items == 24)
    reservoir = next(r for r in D.plates(d) if r.num_items == 1)
    racks = [r for r in D.tip_racks(d)]
    tips = prepare_tip_generator(racks)
    biggest_tip = max(r.get_item(0).make_tip().maximal_volume for r in racks)
    well = plate.get_well("A1")
    headroom = well.max_volume - D.volume(well)

    problems = []
    async def unchanged(volume, label):
        before = D.volume(well)
        await pipette_vols_careful(handler, reservoir, plate, tips, "A", "1", volume)
        if not D.close(D.volume(well), before, 0.1):
            problems.append(f"{label} was pipetted anyway ({volume:.0f} uL)")

    await unchanged(-50.0, "a negative volume")
    await unchanged(biggest_tip + 100.0, "a volume larger than the biggest tip")
    await unchanged(headroom + 100.0, "a volume that would overflow the well")

    # ...and one that is fine, so "skip everything" does not pass.
    before = D.volume(well)
    await pipette_vols_careful(handler, reservoir, plate, tips, "A", "1", 100.0)
    if not D.close(D.volume(well), before + 100.0, 1.0):
        problems.append("a 100 uL dilution that breaks none of the rules was skipped")
    return (not problems), "; ".join(problems)
await check("05.1d pipette_vols_careful", _careful)
''',
        },
        {
            "id": "05.2",
            "points": 40,
            "ask": "GrowthSimulatedCellImager simulates growth over days; make_deck_2B builds the passaging deck",
            "source": r'''
def _imager():
    # __init__'s signature is pre-written, so it proves nothing. What the
    # exercise asks for is that the parameters are kept and used: growth from
    # the initial confluency at the given rate, clipped to the maximum.
    import tempfile
    imager = GrowthSimulatedCellImager(tempfile.mkdtemp(),
                                       initial_confluency=10.0,
                                       growth_rate=1.6,
                                       max_confluency=120.0,
                                       per_well_variability=30.0)
    if not isinstance(getattr(imager, "confluent_wells", None), set):
        return False, "confluent_wells should be a set of the wells already confluent"

    early = [float(imager._simulate_confluency(1)) for _ in range(60)]
    late = [float(imager._simulate_confluency(5)) for _ in range(60)]
    problems = []
    if sum(late) / len(late) <= sum(early) / len(early):
        problems.append("confluency should grow with the time point")
    if min(early + late) < 0 or max(early + late) > 120.0:
        problems.append("confluency should be clipped to 0..max_confluency")
    # 10 * 1.6 = 16, plus at most 30 of noise: a reading of 60 at t=1 means the
    # growth equation is not the one the exercise gives.
    if max(early) > 10.0 * 1.6 + 30.0 + 1:
        problems.append(f"at t=1 confluency reached {max(early):.0f}%, more than I*r^t + noise")
    return (not problems), "; ".join(problems)
await check("05.2a GrowthSimulatedCellImager", _imager)

def _confluency():
    # predict_cell_confluency is the decision the passaging protocol is driven
    # by, so it gets its own check: one nearly empty well, one nearly full one.
    import tempfile, os
    imager = GrowthSimulatedCellImager(tempfile.mkdtemp())
    paths = {}
    for well_name, confluency in (("A1", 2.0), ("B1", 100.0)):
        path = os.path.join(imager.image_output_dir, f"graded_{well_name}.png")
        imager._generate_cell_image(confluency=confluency).save(path)
        paths[well_name] = path

    ready = imager.predict_cell_confluency(paths, 80.0)
    ready = list(ready or [])
    problems = []
    if "A1" in ready:
        problems.append("an almost empty well was reported ready for passaging")
    if "B1" not in ready:
        problems.append("a fully confluent well was not reported ready for passaging")
    if "B1" not in imager.confluent_wells:
        problems.append("a confluent well was not recorded in self.confluent_wells")
    return (not problems), "; ".join(problems)
await check("05.2c predict_cell_confluency", _confluency)

def _deck_2b():
    d = make_deck_2B()
    if d is None:
        return False, "not attempted"
    problems = []
    reservoirs = D.find(d, "reservoir") + D.find(d, "trough")
    if len(reservoirs) < 1:
        problems.append("no reservoirs for PBS, trypsin and media")
    if not D.tip_racks(d):
        problems.append("no tips")
    if not D.plates(d):
        problems.append("no cell culture plate")
    return (not problems), "; ".join(problems)
await check("05.2b make_deck_2B", _deck_2b)
''',
        },
    ],
}


# Decks the student's own execution code built, captured right after the cell
# that finishes building them: (cell marker, snapshot key). The marker is matched
# against the start of a code cell's source; the snapshot is taken after the last
# cell that matches. Workshop 03's execution cells rebind nothing, so `lh.deck`
# at that point is the deck the student's code just worked on.
SNAPSHOTS: dict[str, list[tuple[str, str]]] = {
    "03_moving_labware.ipynb": [
        ("gripper = Exercise_1C_Gripper(lh = lh)", "03.1"),
        ("# define a gripper class\ngripper = Exercise_2D_Gripper(lh)", "03.2"),
    ],
}

# What the gradesheet totals each workshop to; the rest of it is graded by hand.
SHEET_TOTAL = 100


def snapshot_source(key: str) -> str:
    """The cell grade.py inserts to capture a snapshot."""
    return ("try:\n"
            f"    globals().setdefault('_GRADE_SNAPSHOTS', {{}})[{key!r}] = lh.deck\n"
            "except Exception:\n"
            "    pass\n")


def probe_for(notebook: str) -> str | None:
    """The full probe source for one notebook, or None if it is not graded."""
    entries = RUBRIC.get(notebook)
    if not entries:
        return None
    return PREAMBLE + "\n".join(entry["source"] for entry in entries) + EPILOGUE


def _weights(notebook: str) -> dict[str, float]:
    out: dict[str, float] = {}
    for entry in RUBRIC.get(notebook, []):
        out.update(entry.get("weights", {}))
    return out


def points_for(notebook: str) -> float:
    entries = RUBRIC.get(notebook, [])
    return sum(sum(e["weights"].values()) if "weights" in e else e["points"] for e in entries)


def score_for(notebook: str, results) -> tuple[float, float]:
    """(points earned, points available) for one notebook's probe results.

    Where an entry gives `weights`, each check earns the gradesheet points it is
    weighted with, looked up by the check's id ("03.1a add_plate" -> "03.1a").
    Otherwise the exercise's points are split evenly across its checks, so a
    submission whose gripper moves plates but not carriers earns part of the
    exercise instead of nothing.
    """
    weights = _weights(notebook)
    earned = available = 0.0
    for entry in RUBRIC.get(notebook, []):
        if "weights" in entry:
            available += sum(entry["weights"].values())
            continue
        mine = [ok for label, ok, _ in results if label.split()[0].startswith(entry["id"])]
        available += entry["points"]
        if mine:
            earned += entry["points"] * sum(1 for ok in mine if ok) / len(mine)
    earned += sum(weights.get(label.split()[0], 0.0) for label, ok, _ in results if ok)
    return round(earned, 2), round(available, 2)
