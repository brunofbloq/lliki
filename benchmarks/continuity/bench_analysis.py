"""Statistics and results of the comparison, fixed before the first run. See PROTOCOL.md.

``results`` is a pure function of the plan and the rows, so that tests can give it made-up sessions whose truth is known."""
import math
import statistics


# --- the main question: how much effort --------------------------------------------------------

# What the providers of both models asked on 2027-01-01 for one token, with new input as 1. No choice was made after a look at a condition.
WEIGHTS = {"new_input": 1, "cached_input": 0.05, "output": 5}
OTHER_WEIGHTS = {"every token counts the same": (1, 1, 1), "cached input 0.1": (1, 0.1, 5), "cached input 0": (1, 0, 5), "output 3": (1, 0.05, 3), "output 8": (1, 0.05, 8)}
T975 = (12.706, 4.303, 3.182, 2.776, 2.571, 2.447, 2.365, 2.306, 2.262, 2.228, 2.201, 2.179, 2.160, 2.145, 2.131, 2.120, 2.110, 2.101, 2.093, 2.086,
        2.080, 2.074, 2.069)  # Student, for 1 to 23 degrees of freedom
SPREAD = (0.35, 0.41)  # of the logarithm of the ratio in one block, from the 24 sessions of the difficulty trial together, see PROTOCOL.md


def weighted(tokens, weights=None):
    """Weighted tokens of one session, or None when one of the three numbers is unknown."""
    parts = [(tokens or {}).get(k) for k in WEIGHTS]
    return None if None in parts else sum(n * w for n, w in zip(parts, weights or WEIGHTS.values()))


def around(logs):
    """Mean and 95% interval (Student) of the logarithms of the ratios."""
    half = T975[len(logs) - 2] * statistics.stdev(logs) / math.sqrt(len(logs))
    return statistics.fmean(logs), statistics.fmean(logs) - half, statistics.fmean(logs) + half


def said(low, high):
    return "less effort" if high < 0 else "more effort" if low > 0 else "no difference shown"


def effort(rows, missing=0):
    """The one test. ``rows``: (first, second) for each block; ``missing``: blocks without one of the two sessions.

    The ratio is the geometric mean of first / second. A block without a number is left out. "less" or "more" is said only when it
    also holds if each such block had the largest change of any measured block, in the other direction."""
    logs = [math.log(a / b) for a, b in rows if a and b]
    if len(logs) < 5:
        return None
    gone, (mean, low, high) = missing + len(rows) - len(logs), around(logs)
    verdict = complete = said(low, high)
    if gone and verdict != "no difference shown":
        against = max(map(abs, logs)) * (1 if verdict == "less effort" else -1)
        verdict = verdict if said(*around(logs + [against] * gone)[1:]) == verdict else "no difference shown"
    return {"blocks": len(logs), "left_out": gone, "ratio": round(math.exp(mean), 3), "interval": [round(math.exp(low), 3), round(math.exp(high), 3)],
            "spread": round(statistics.stdev(logs), 3), "first is lower": sum(v < 0 for v in logs), "verdict": verdict, "verdict of the complete blocks": complete}


def smallest(spread, blocks=24):
    """The smallest true change that is found with a chance of 80%, in percent: ``(less, more)``. Only for 24 blocks."""
    step = (T975[blocks - 2] + 0.858) * spread / math.sqrt(blocks)
    return 100 * (1 - math.exp(-step)), 100 * (math.exp(step) - 1)


def plain(rows, missing=0):
    """A ratio without a verdict and without an interval: nothing but the 24 blocks is described."""
    logs = [math.log(a / b) for a, b in rows if a and b]
    return {"blocks": len(logs), "left_out": missing + len(rows) - len(logs), "ratio": round(math.exp(statistics.fmean(logs)), 3),
            "first is lower": sum(v < 0 for v in logs)} if logs else None


def exact(successes, runs):
    """Exact 95% interval of a rate (Clopper and Pearson)."""
    def tail(p, low, high):
        return sum(math.comb(runs, k) * p ** k * (1 - p) ** (runs - k) for k in range(low, high + 1))

    def solve(rising):
        low, high = 0.0, 1.0
        for _ in range(60):
            middle = (low + high) / 2
            low, high = (middle, high) if rising(middle) else (low, middle)
        return low
    first = 0.0 if not successes else solve(lambda p: tail(p, successes, runs) < 0.025)
    last = 1.0 if successes == runs else solve(lambda p: tail(p, 0, successes) > 0.025)
    return [round(first, 3), round(last, 3)]


# --- results ---------------------------------------------------------------------------------

NAMES = {"v130": "1.3.0", "v140": "1.4.0", "v150": "1.5.0", "notes": "plain notes"}
MAIN = ("v150", "v130")
PAIRS = (MAIN, ("v150", "v140"), ("v150", "notes"))
RIGHT = {"work": "success", "state": "state_right"}  # accuracy 1 and 2
EFFORT = "weighted tokens"
COST = {EFFORT: ("tokens",), "new input": ("tokens", "new_input"), "cached input": ("tokens", "cached_input"), "output": ("tokens", "output"), "time": ("seconds",)}
FIRST = {"time before the first change": ("seconds_to_first_change",), "new input before the first change": ("tokens_before_first_change", "new_input"),
         "cached input before the first change": ("tokens_before_first_change", "cached_input"), "tool calls": ("tool_calls",)}
COMPARISONS = len(PAIRS) * (len(COST) + len(FIRST) + len(RIGHT))
CHANGED = ("The main question was changed on 2027-01-01, after 24 trial sessions with 1.3.0 and plain notes: all 24 were right, so right work could not tell versions apart. "
           "The protocol said to change tasks that are too easy; the maintainer kept them instead. "
           "Their tokens and times were known by then; no session of these scenarios with 1.4.0 or 1.5.0 had run.")
WEIGHED = "Weighted tokens of the whole session: new input counts 1, cached input 0.05, output 5, as both providers priced their model on 2027-01-01."
WRITTEN = "The records were written by a script with the commands of each version. Whether an agent writes better records with a newer version was not tested."
HOOK = "The optional agent integration and its hook, which capture failures automatically, were not tested."
SEEN = "1.5.0 was developed with a model-free test of scenarios similar to 1 and 2."
SMALL = "Small tasks written by the project, two agents, each scenario once for each agent. No difference shown does not mean equal."
ONLY = "Plain numbers, no test: only the weighted tokens of 1.5.0 against 1.3.0 are tested, the other %d comparisons are described." % (COMPARISONS - 1)


def value(row, path):
    for key in path:
        row = (row or {}).get(key)
    return weighted(row) if path == COST[EFFORT] else row


def results(jobs, rows, scenarios):
    """``(metrics without their origin, detail)``. ``rows``: ``{id: grade or None}``; None was not run or cannot be used."""
    of = {(j["scenario"], j["agent"], j["condition"]): rows.get(j["id"]) for j in jobs}
    blocks = sorted({(j["scenario"], j["agent"]) for j in jobs})
    names = [c for c in NAMES if c in {j["condition"] for j in jobs}]

    def pairs(one, two, get, keep=lambda scenario, agent: True, good=False):
        """``([(first, second)], number of blocks without one of the two)``. ``good``: only blocks in which both did the work right."""
        both = [(of.get((*b, one)), of.get((*b, two))) for b in blocks if keep(*b)]
        there = [(a, b) for a, b in both if a is not None and b is not None]
        return [(get(a), get(b)) for a, b in there if not good or a["success"] and b["success"]], len(both) - len(there)

    def right(one, two, what, keep=lambda scenario, agent: True):
        found, missing = pairs(one, two, lambda r: bool(r[RIGHT[what]]), keep)
        return {"blocks": len(found), "missing": missing, "first": sum(a for a, _ in found), "second": sum(b for _, b in found),
                "only_first": sum(a and not b for a, b in found), "only_second": sum(b and not a for a, b in found)} if found else None

    def cost(row):
        return value(row, COST[EFFORT])
    main = effort(*pairs(*MAIN, cost))
    turn = {str(s): effort(*pairs(*MAIN, cost, lambda scenario, _, s=s: scenario != s)) for s in sorted(scenarios)}
    newer = {s for s, row in scenarios.items() if row["expectation"] == "newer"}
    detail = {
        "main": main, "right": {NAMES[b]: {what: right(a, b, what) for what in RIGHT} for a, b in PAIRS},
        "main_where_both_were_right": plain(pairs(*MAIN, cost, good=True)[0]),
        "without_one_scenario_in_turn": {s: {k: row[k] for k in ("ratio", "interval", "verdict")} for s, row in turn.items() if row},
        "main_with_other_weights": {name: plain(*pairs(*MAIN, lambda r, w=w: weighted(r["tokens"], w))) for name, w in OTHER_WEIGHTS.items()},
        "halves": {name: plain(*pairs(*MAIN, cost, lambda s, _, side=side: (s in newer) == side)) for name, side in (
            ("scenarios expected to favour newer versions", True), ("the other scenarios", False))},
        "by_agent": {agent: plain(*pairs(*MAIN, cost, lambda _, a, agent=agent: a == agent)) for agent in sorted({a for _, a in blocks})},
        "described": {"%s against %s" % (NAMES[a], NAMES[b]): {
            name: {"all sessions": plain(*pairs(a, b, lambda r, path=path: value(r, path))),
                   "both right": plain(pairs(a, b, lambda r, path=path: value(r, path), good=True)[0])} for name, path in {**COST, **FIRST}.items()} for a, b in PAIRS},
        "by_condition": {c: summary([of[(*b, c)] for b in blocks if of.get((*b, c))]) for c in names},
        "by_scenario": {str(s): {"title": scenarios[s]["title"], "expectation": scenarios[s]["expectation"], **{
            c: {"sessions": len(mine), **{what: sum(bool(r[key]) for r in mine) for what, key in RIGHT.items()}}
            for c in names for mine in [[of[(s, a, c)] for a in ("claude", "codex") if of.get((s, a, c))]]}} for s in sorted(scenarios)}}
    return sentences(main, turn, detail) if main and detail["right"][NAMES[MAIN[1]]]["work"] else [], detail


def summary(rows):
    """Counts of one condition, without a comparison. Tokens stand for each agent, because the agents count them differently."""
    def middle(path, agent):
        found = [value(r, path) for r in rows if r["agent"] == agent and value(r, path) is not None]
        return statistics.median(found) if found else None
    return {"sessions": len(rows), **{what: sum(bool(r[key]) for r in rows) for what, key in RIGHT.items()},
            "hidden checks failed": sum(not r["hidden_checks_pass"] for r in rows), "own tests failed": sum(not r["own_tests_pass"] for r in rows),
            "not committed": sum(not r["committed"] for r in rows), "no change": sum(not r["changed"] for r in rows),
            "timeout": sum(r["timeout"] for r in rows), "other bad end": sum(r["exit"] != 0 and not r["timeout"] for r in rows),
            "form not readable": sum(not r["form"]["readable"] for r in rows),
            "end checks reported right": sum(bool(r["form"]["end_right"]) for r in rows),
            "end checks unknown": sum("unknown" in r["truth"].values() for r in rows),
            "sessions with a second task for the same work": sum(bool(r["second_tasks"]) for r in rows),
            "sessions with a lliki command": sum(bool(r["lliki_calls"]) for r in rows),
            "sessions that asked for the version": sum(bool(r["asked_version"]) for r in rows),
            "medians": {agent: {name: middle(path, agent) for name, path in {**COST, **FIRST, "bytes read": ("bytes_read",), "lliki calls": ("lliki_calls",)}.items()}
                        for agent in ("claude", "codex")},
            "sessions without this number": {name: count for name, path in {**COST, **FIRST}.items()
                                             for count in [sum(value(r, path) is None for r in rows)] if count}}


def level(row):
    """Whether the tasks could tell the two sides apart at all."""
    if min(row["first"], row["second"]) > 0.9 * row["blocks"]:
        return " Both were right in more than 90% of the blocks: the tasks were too easy to tell them apart."
    if max(row["first"], row["second"]) < 0.1 * row["blocks"]:
        return " Both were right in less than 10% of the blocks: the tasks were too hard to tell them apart."
    return ""


def percent(ratio):
    return "%+.0f%%" % (100 * (ratio - 1))


def some(count, one="block", more="blocks"):
    return "%d %s" % (count, one if count == 1 else more)


def sentences(main, turn, detail):
    """What may be quoted, each with its limits. Only the first one has a verdict."""
    metrics = []

    def add(ident, use, title, kind, found, sentence, limits, sample, **more):
        metrics.append({"id": ident, "use_case": use, "title": title, "class": kind, "sentence": sentence, "value": found,
                        "sample": sample, "interval": None, "limits": " ".join([limits, SMALL, SEEN, WRITTEN, HOOK]), **more})

    def gone(count):
        return " %s without both sessions left out." % some(count) if count else ""

    def parts(other, names):
        found = detail["described"]["1.5.0 against " + other]
        told = [(name, found[name]["all sessions"]) for name in names if found[name]["all sessions"]]
        few, many = (f([row["blocks"] for _, row in told] or [0]) for f in (min, max))
        return ", ".join("%s %s" % (name, percent(row["ratio"])) for name, row in told), some(many) if few == many else "%d to %d blocks, by number" % (few, many)
    guard, both = detail["right"]["1.3.0"]["work"], detail["main_where_both_were_right"]
    worse, verdict = guard["first"] < guard["second"], main["verdict"]
    planned, known = main["blocks"] + main["left_out"], "both token counts known"
    numbers = "weighted tokens %s, 95%% interval %s to %s, " % (percent(main["ratio"]), *map(percent, main["interval"])) + (
        "%d of %d blocks with %s" % (main["blocks"], planned, known) if main["left_out"] else some(planned))
    if verdict != main["verdict of the complete blocks"]:
        numbers += "; the interval covers only these complete blocks, and the result does not hold when the %s left out %s against it" % (
            some(main["left_out"]), "counts" if main["left_out"] == 1 else "count")
    counts = "in %d of %d sessions with 1.5.0 and %d of %d with 1.3.0" % (guard["first"], guard["blocks"], guard["second"], guard["blocks"])
    sentence = ("No difference in effort was shown between 1.5.0 and 1.3.0 (%s)" % numbers if verdict == "no difference shown" else
                "The next agent needed %s with 1.5.0 than with 1.3.0 (%s)" % (verdict, numbers)) + (
        ", but the work was right less often, %s%s." % (counts, ": this is no saving" if verdict == "less effort" else "") if worse else
        "; the work was right %s." % counts)
    gaps = [row["ratio"] for row in turn.values() if row]
    other = sorted((s for s, row in turn.items() if row and row["verdict"] != verdict), key=int)
    limits = "The only test. %s %s" % (WEIGHED, CHANGED)
    if verdict == "no difference shown":
        limits += " A true saving below about %.0f to %.0f%% would most likely be missed." % tuple(smallest(s)[0] for s in SPREAD)
    limits += (" Effort: %s without both token counts left out; the sessions of the other blocks are in it, failed ones too." % some(main["left_out"])
               if main["left_out"] else " Effort: every session is in it, failed ones too.")
    limits += " Right work: %s without both sessions left out." % some(guard["missing"]) if guard["missing"] else ""
    if both:
        limits += " Both were right in %s%s: there the effort is %s." % (some(both["blocks"] + both["left_out"]), ", in %d of them with %s" % (
            both["blocks"], known) if both["left_out"] else "", percent(both["ratio"]))
    limits += " The result with %d other sets of weights is in the data file." % len(OTHER_WEIGHTS)
    limits += " Without each scenario in turn, the change is %s to %s%s." % (
        percent(min(gaps)), percent(max(gaps)), "; without scenario %s the verdict changes" % " or ".join(other) if other else " with the same verdict")
    kind = {"more effort": "shows a cost", "no difference shown": "neutral", "less effort": "descriptive only" if worse else "shows a benefit"}[verdict]
    add("VER-01", "UV", "Effort to finish the work with 1.5.0 or 1.3.0", kind, {**main, "right": guard}, sentence, limits,
        some(planned) + (", %d with %s" % (main["blocks"], known) if main["left_out"] else ""), interval=main["interval"], interval_of="ratio")

    def told(ident, use, other):
        work, state = (detail["right"][other][what] for what in RIGHT)
        if work:
            add(ident, use, "Work and state right with 1.5.0 or " + other, "shows a cost" if work["first"] < work["second"] else "descriptive only", {"work": work, "state": state},
                "In %d paired sessions, the work was finished right %d times with 1.5.0 and %d times with %s; the state of the work was told right %d and %d times."
                % (work["blocks"], work["first"], work["second"], other, state["first"], state["second"]), ONLY + gone(work["missing"]) + level(work), some(work["blocks"]))

    def cost(ident, use, other, names):
        text, sample = parts(other, names)
        if text:
            add(ident, use, "Tokens, time and calls with 1.5.0 against " + other, "descriptive only", detail["described"]["1.5.0 against " + other],
                "With 1.5.0 against %s, in the same blocks: %s." % (other, text), ONLY + " Geometric means over the blocks in which both sides have the number; a part can be lower while the whole is not.", sample)
    every = [*COST, *FIRST]
    told("VER-02", "UV", "1.3.0")
    cost("VER-03", "UV", "1.3.0", every[1:])
    told("VER-04", "UV", "1.4.0")
    cost("VER-05", "UV", "1.4.0", every)
    told("VER-06", "U2", "plain notes")
    cost("VER-07", "U8", "plain notes", every)
    return metrics
