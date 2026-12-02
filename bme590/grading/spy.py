"""Recording what a protocol *does*, for requirements the final deck cannot show.

The deck helpers in `deck.py` answer "what ended up where". Some prompts ask
about the route instead: mix with all 8 channels, mix only once both dyes are in
the well, discard tips outside the mix function, pause 0.5 s. None of that
survives into the final state, so these helpers record it while the student's
code runs:

  * `recording(ns, lh)` wraps the liquid handler's pipetting calls and the two
    sleep functions, and returns an `OpLog` of everything in order.
  * `spying(ns, log, *names)` wraps notebook functions, so the log also shows
    when each one was entered and left, and what it returned.
  * `section_lines(ns, start, stops)` counts the statements a student wrote
    after a template line, for the "N lines of code or less" asks.

Everything is undone on exit, so one check cannot leak into the next.
"""

from __future__ import annotations

import ast
import asyncio
import contextlib
import inspect
import re
import sys
import textwrap
import time

PIPETTING = ("pick_up_tips", "aspirate", "dispense", "drop_tips", "discard_tips", "return_tips")


class OpLog:
    """Ordered events: pipetting calls, sleeps, and spied function entries/exits."""

    def __init__(self):
        self.events: list[dict] = []

    def add(self, kind: str, **data):
        self.events.append(dict(kind=kind, **data))

    def of(self, *kinds: str) -> list[dict]:
        return [e for e in self.events if e["kind"] in kinds]

    def calls(self, name: str) -> list[dict]:
        """One record per call of a spied function: its events and return value."""
        out, stack = [], []
        for i, e in enumerate(self.events):
            if e["kind"] == "enter" and e["name"] == name:
                stack.append(i)
            elif e["kind"] == "exit" and e["name"] == name and stack:
                start = stack.pop()
                out.append(dict(events=self.events[start + 1:i], result=e.get("result")))
        return out


def _well_ids(resources) -> list[str]:
    """'A1'-style ids for the wells or tip spots a pipetting call touched."""
    if resources is None:
        return []
    if not isinstance(resources, (list, tuple)):
        resources = [resources]
    ids = []
    for r in resources:
        parent = getattr(r, "parent", None)
        try:
            ids.append(f"{parent.name}:{parent.get_child_identifier(r)}")
        except Exception:  # noqa: BLE001 - not an item of a grid (e.g. a trash)
            ids.append(getattr(r, "name", str(r)))
    return ids


def _from_student(depth: int = 2) -> bool:
    """True if the sleep was called from notebook code rather than a library."""
    frame = sys._getframe(depth)
    filename = frame.f_code.co_filename.replace("\\", "/")
    return "site-packages" not in filename and "/lib/python" not in filename.lower() \
        and "asyncio" not in filename and "bme590/grading" not in filename


@contextlib.contextmanager
def recording(ns: dict, lh=None, sleep: float = 1.0):
    """Record pipetting on `lh` and every sleep, with `SLEEP` set to `sleep`.

    Workshops write pauses as `N * SLEEP`, and the grader runs notebooks with
    SLEEP = 0, which would make every pause read as zero. Setting it to 1 for the
    duration makes a recorded pause the number of seconds the student asked for.
    The sleeps themselves return immediately.
    """
    log = OpLog()
    real_async_sleep, real_time_sleep = asyncio.sleep, time.sleep

    async def fake_async_sleep(delay, result=None):
        if _from_student():
            log.add("sleep", seconds=float(delay))
        return await real_async_sleep(0, result)

    def fake_time_sleep(delay):
        if _from_student():
            log.add("sleep", seconds=float(delay))

    wrapped = {}
    if lh is not None:
        for name in PIPETTING:
            original = getattr(lh, name, None)
            if original is None:
                continue

            async def wrapper(*args, _original=original, _name=name, **kwargs):
                targets = args[0] if args else (kwargs.get("tip_spots") or kwargs.get("resources"))
                channels = kwargs.get("use_channels")
                vols = kwargs.get("vols", args[1] if len(args) > 1 and _name in ("aspirate", "dispense") else None)
                result = await _original(*args, **kwargs)
                ids = _well_ids(targets) if _name in ("pick_up_tips", "aspirate", "dispense") else []
                mounted = sum(1 for t in lh.head.values() if t.has_tip)
                if channels:
                    used = len(channels)
                else:
                    used = len(ids) if ids else mounted
                log.add(_name, wells=ids, vols=list(vols) if vols is not None else None,
                        channels=used, tips_on=mounted)
                return result

            wrapped[name] = original
            setattr(lh, name, wrapper)

    had_sleep, old_sleep = "SLEEP" in ns, ns.get("SLEEP")
    ns["SLEEP"] = sleep
    asyncio.sleep, time.sleep = fake_async_sleep, fake_time_sleep
    try:
        yield log
    finally:
        asyncio.sleep, time.sleep = real_async_sleep, real_time_sleep
        if had_sleep:
            ns["SLEEP"] = old_sleep
        else:
            ns.pop("SLEEP", None)
        for name, original in wrapped.items():
            setattr(lh, name, original)


@contextlib.contextmanager
def spying(ns: dict, log: OpLog, *names: str):
    """Wrap notebook functions by name so `log` shows when each ran.

    Callers look these functions up as globals at call time, so replacing the
    global is enough to see calls made from inside other student functions.
    """
    originals = {}
    for name in names:
        fn = ns.get(name)
        if not callable(fn):
            continue
        originals[name] = fn
        if inspect.iscoroutinefunction(fn):
            async def wrapper(*args, _fn=fn, _name=name, **kwargs):
                log.add("enter", name=_name)
                result = await _fn(*args, **kwargs)
                log.add("exit", name=_name, result=result)
                return result
        else:
            def wrapper(*args, _fn=fn, _name=name, **kwargs):
                log.add("enter", name=_name)
                result = _fn(*args, **kwargs)
                log.add("exit", name=_name, result=result)
                return result
        ns[name] = wrapper
    try:
        yield log
    finally:
        ns.update(originals)


def _statements(code: str) -> int:
    """Lines of code in a snippet; a call split over three lines is still one.

    A bare pause (`time.sleep(...)`, `await asyncio.sleep(...)`) is not counted:
    the workshops ask for pauses so the visualizer can be watched, so they must
    not push a student over a line limit.
    """
    flags = ast.PyCF_ONLY_AST | getattr(ast, "PyCF_ALLOW_TOP_LEVEL_AWAIT", 0)
    try:
        tree = compile(textwrap.dedent(code), "<section>", "exec", flags=flags)
    except SyntaxError:
        return sum(1 for line in code.splitlines()
                   if line.strip() and not line.strip().startswith("#")
                   and not re.match(r"^\s*(await\s+)?[\w.]*sleep\(", line))
    # The prompts say "lines", so `for x in xs: f(x)` on one line is one.
    return len({node.lineno for node in ast.walk(tree)
                if isinstance(node, ast.stmt) and not _is_pause(node)})


def _is_pause(node: ast.stmt) -> bool:
    # Also the recorder's own start/stop, however the student wrote it.
    if not isinstance(node, ast.Expr):
        return False
    call = node.value.value if isinstance(node.value, ast.Await) else node.value
    if not isinstance(call, ast.Call):
        return False
    func = call.func
    name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
    owner = getattr(func.value, "id", "") if isinstance(func, ast.Attribute) else ""
    return name == "sleep" or (owner == "rec" and name in ("start", "stop"))


# Lines that come from the template's recording cell, not from the student.
_TEMPLATE_LINE = re.compile(r"^\s*(await rec\.(start|stop)\(\)|rec\s*=\s*gif_recorder\(|"
                            r"pass\s*(#.*)?$|\.\.\.\s*(#.*)?$)")


def section_lines(ns: dict, start: str, stops: tuple[str, ...]):
    """Statements the student wrote after the template line matching `start`.

    Looks through the cells the kernel executed (`In`), newest first, for a line
    matching `start` at the start of a line, and counts the statements after it
    up to the first line matching one of `stops`. Returns None when no executed
    cell contains the template line.
    """
    start_re = re.compile(start)
    stop_res = [re.compile(s) for s in stops]
    for source in reversed(ns.get("In", []) or []):
        lines = source.splitlines()
        for i, line in enumerate(lines):
            if start_re.match(line):
                body = []
                for later in lines[i + 1:]:
                    if any(s.match(later) for s in stop_res):
                        break
                    if not _TEMPLATE_LINE.match(later):
                        body.append(later)
                return _statements("\n".join(body))
    return None
