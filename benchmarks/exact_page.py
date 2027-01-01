"""The rows, tables and sentences about ``data/exact.json``. ``evidence.py render`` uses them; nothing is measured here."""
OLD, NEW, NOTES, COMMITTED = "1.3.0", "1.4.0", "plain notes", "plain notes, handover committed"  # the names in the data file
CONDITIONS = (OLD, NEW, NOTES)  # the data file also holds an earlier development state that was never released: it is on no page
SITUATIONS = {"normal-handover": "normal", "large-handover": "large project", "stopped-before-note": "stopped before the note",
              "linked-worktree": "another worktree", "clone-other-machine": "clone on another computer", "review-finished-task": "review of finished work"}
BESIDE = ("Fewer calls or shorter output is not shown to make an agent faster or better. No agent ran for these figures.")
MEASURED_ON = "Measured on 1.4.0, commit `%.7s`. If a later commit of the release changes `src`, the figures are measured again."
NOT_RUN = ("A comparison with real agents was prepared and not run. 24 trial sessions with 1.3.0 and plain notes were all right, so its tasks could not show a difference "
           "in right work, and only a saving of about 19 to 22% of a session would have been visible. The maintainer decided this on 2027-01-01, after seeing those 24. "
           "So it is not known whether agents do better, worse or the same with a newer version.")


def number(value):
    return "{:,}".format(value)


def joined(parts):
    parts = list(parts)
    return " and ".join([", ".join(parts[:-1]), parts[-1]] if len(parts) > 1 else parts)


def span(values):
    low, high = min(values), max(values)
    return number(low) if low == high else "%s to %s" % (number(low), number(high))


def missing(data, side):
    return [data["fact_labels"][k] for k, v in side["facts"].items() if v != "present"]


def cells(data, condition, way, key):
    return {n: data["take_over"][n][condition][way][key] for n in SITUATIONS}


def total(data, condition, way, key="facts_present"):
    """Over the six situations; ``COMMITTED`` stands in for the two in which it was built."""
    return sum((row.get(condition) or row[NOTES])[way][key] for row in data["take_over"].values())


MEASURES = (  # title, way, key, higher is better
    ("Calls, as instructed", "as_instructed", "calls", False),
    ("Facts shown, as instructed", "as_instructed", "facts_present", True),
    ("Bytes, as instructed", "as_instructed", "bytes", False),
    ("Bytes with AGENTS.md", "as_instructed", "bytes_with_agents_md", False),
    ("Bytes with CLAUDE.md", "as_instructed", "bytes_with_claude_md", False),
    ("Calls, shortest way", "shortest", "calls", False),
    ("Facts shown, shortest way", "shortest", "facts_present", True),
    ("Bytes, shortest way", "shortest", "bytes", False),
)


def not_better(data):
    """Every place where 1.4.0 is not better than another condition, from the data, so that none can be forgotten."""
    lines = []
    for title, way, key, higher in MEASURES:
        mine, parts = cells(data, NEW, way, key), []
        for other in (OLD, NOTES, COMMITTED):
            theirs = {n: data["take_over"][n][other][way][key] for n in SITUATIONS if other in data["take_over"][n]}
            worse = [n for n in theirs if (mine[n] < theirs[n] if higher else mine[n] > theirs[n])]
            same = [n for n in theirs if mine[n] == theirs[n]]
            if worse:
                parts.append("**worse** than %s in %s" % (other, joined("%s (%s against %s)" % (SITUATIONS[n], number(mine[n]), number(theirs[n])) for n in worse)))
            if same:
                parts.append("the same as %s in %s" % (other, "all six situations" if len(same) == 6 else joined(SITUATIONS[n] for n in same)))
        if parts:
            lines.append("%s: %s." % (title, "; ".join(parts)))
    parts, time_of = [], data["seconds"]["take_over"]
    for other in (OLD,):
        worse = [n for n in SITUATIONS if time_of[n][NEW]["median_ms"] >= time_of[n][other]["median_ms"]]
        if worse:
            parts.append("**worse** than %s in %s" % (other, joined("%s (%d against %d ms)" % (
                SITUATIONS[n], time_of[n][NEW]["median_ms"], time_of[n][other]["median_ms"]) for n in worse)))
    lines.append("Time of lliki's own commands: %s; plain notes need no such command." % "; ".join(parts))
    places, mine = ("first step", "later step of the instructions", "only elsewhere", "not recorded"), {}
    for row in data["scenarios"]["scenarios"]:
        for fact, where in row["facts"][NEW].items():
            for other in (OLD, NOTES):
                theirs = places.index(row["facts"][other][fact])
                if places.index(where) > theirs:
                    mine.setdefault(other, []).append("%s in scenario %d" % (fact, row["id"]))
    lines += ["Facts of the 12 scenarios: **worse** than %s for %s, which the instructions of the notes make an agent read and those of lliki do not."
              % (o, joined(found)) if o == NOTES else "Facts of the 12 scenarios: **worse** than %s for %s." % (o, joined(found)) for o, found in mine.items()]
    gone = ["%s in scenario %d (%s)" % (fact, row["id"], where) for row in data["scenarios"]["scenarios"] for fact, where in row["facts"][NEW].items()
            if where not in places[:2]]
    lines.append("Facts of the 12 scenarios: of the %d facts, %d stand in the same row (shown in the same step, or not shown) with 1.4.0 as with both others, and %d as with at least one of them; the table in EXACT.md names them." % (
        data["scenarios"]["facts"], *equal(data)))
    lines.append("Facts that 1.4.0 does not show when its instructions are followed: %s." % joined(gone))
    return lines


def equal(data):
    pairs = [(row["facts"][NEW][f], [row["facts"][c][f] for c in (OLD, NOTES)]) for row in data["scenarios"]["scenarios"] for f in row["facts"][NEW]]
    return sum(set(others) == {mine} for mine, others in pairs), sum(mine in others for mine, others in pairs)


def rows(data):
    """The claims, at most eight: ``(id, title, sentence, value, sample, limits, short limit)``."""
    all_, six = data["take_over"], "5 situations with unfinished work and 1 review, built by a script, exact"
    words, others = ("none", "one", "both"), (OLD, NOTES)
    alone = sum(row[OLD]["as_instructed"]["facts"].get("last_failed_command") == "present" for row in all_.values())
    facts = {way: {c: total(data, c, way) for c in CONDITIONS + (COMMITTED,)} for way in ("as_instructed", "shortest")}
    told, careful, of = facts["as_instructed"], facts["shortest"], total(data, NEW, "as_instructed", "facts_of")
    calls, size, short = ({c: cells(data, c, *at) for c in CONDITIONS} for at in (("as_instructed", "calls"), ("as_instructed", "bytes"), ("shortest", "bytes")))
    with_ = {k: {c: cells(data, c, "as_instructed", "bytes_with_%s_md" % k) for c in CONDITIONS} for k in ("agents", "claude")}
    larger = {k: {c: sum(v[NEW][n] > v[c][n] for n in SITUATIONS) for c in others} for k, v in (("alone", size), *with_.items())}
    review = tuple(calls[c]["review-finished-task"] for c in (NEW, *others))
    count, every = {c: data["scenarios"]["count"][c] for c in CONDITIONS}, data["scenarios"]["facts"]
    after = {c: count[c]["first step"] + count[c]["later step of the instructions"] for c in CONDITIONS}
    time_of = {c: {n: data["seconds"]["take_over"][n][c]["median_ms"] for n in SITUATIONS} for c in (NEW, OLD)}
    active, normal, large = [n for n in SITUATIONS if n != "review-finished-task"], "normal-handover", "large-handover"
    clone = {c: all_["clone-other-machine"][c]["as_instructed"] for c in CONDITIONS + (COMMITTED,)}
    assert clone[OLD]["facts_present"] == clone[NEW]["facts_present"]
    scenario = {r["id"]: r["facts"] for r in data["scenarios"]["scenarios"]}
    hidden = {c: sum(scenario[i][c][f] != "not recorded" for i, f in ((4, "a failed check"), (9, "a skipped check"))) for c in CONDITIONS}
    load = data["seconds"]["load_average_at_start"]
    return [
        ("EXA-01", "Calls to take over work",
         "To take over unfinished work as its instructions say, 1.4.0 needs %s calls, against %s with 1.3.0 and %s with plain notes." % tuple(span([calls[c][n] for n in active]) for c in (NEW, *others)),
         calls, "5 situations with unfinished work, built by a script, exact; the review apart",
         "Commands, and files read, without the file with the agent instructions. With 1.4.0 these are `lliki context`, the task, and the two files that the task names, a document and a source file; those two are read in every condition. "
         "In the review of finished work it is %d calls, against %d and %d. A review does not continue the work, so there no condition reads what its instructions name for that: not `lliki context`, not the scratchpad, not the handover of the notes. "
         "An agent can put several commands into one call." % review,
         "Two of the calls are files that the task names, the same for all. The review of finished work takes %d calls, against %d and %d; the handover of the notes is for continuing work and is not read there. An agent can put several commands into one call." % review),
        ("EXA-02", "Facts shown to the next agent",
         "Following its own instructions, the next agent sees %d of %d facts with 1.4.0, %d with 1.3.0 and %d with plain notes." % (told[NEW], of, told[OLD], told[NOTES]),
         facts, six + "; up to 9 facts each",
         "A careful agent that knows the right commands gets %d with 1.3.0, %d with 1.4.0 and %d with plain notes (%d when the handover is committed). 1.3.0 has no command for a failed command, so here it is recorded as a check; without that the sum of 1.3.0 is %d. "
         "The committed handover was built only for the two situations with another working copy; the sum of %d uses the plain notes of the other four."
         % (careful[OLD], careful[NEW], careful[NOTES], careful[COMMITTED], told[OLD] - alone, told[COMMITTED]),
         "1.3.0 has no command for a failed command; here it is recorded as a check, otherwise it is %d. Plain notes reach %d when the handover is committed, which was built only for another worktree and a clone. "
         "A careful agent gets %s facts from 1.3.0, mostly with more calls. The project wrote these situations while it developed 1.4.0." % (
             told[OLD] - alone, told[COMMITTED], "the same" if careful[OLD] == careful[NEW] else str(careful[OLD]))),
        ("EXA-03", "Output and files when the instructions are followed",
         "With the AGENTS.md that lliki writes, following the instructions of 1.4.0 takes more bytes than 1.3.0 in %d of 6 situations and more than plain notes in %d of 6; in the normal one it is %s, against %s and %s." % (
             *larger["agents"].values(), *(number(with_["agents"][c][normal]) for c in (NEW, *others))),
         {"output and files": size, "with AGENTS.md": with_["agents"], "with CLAUDE.md": with_["claude"]}, six,
         "Bytes of the output and of the files read; bytes / 4 is an estimate of tokens, not a tokenizer. Every `lliki init` writes AGENTS.md. With CLAUDE.md, which `lliki init --agent claude` adds, it is more than 1.3.0 in %d and more than plain notes in %d of 6 situations, "
         "and %s, %s and %s bytes in the normal one. Without any file with instructions it is more in %d and %d of 6, and %s, %s and %s bytes. In the large project plain notes take %s bytes against %s, because their rule to read all decisions costs %s." % (
             *larger["claude"].values(), *(number(with_["claude"][c][normal]) for c in (NEW, *others)), *larger["alone"].values(), *(number(size[c][normal]) for c in (NEW, *others)),
             number(size[NOTES][large]), number(size[NEW][large]), number(next(c["bytes"] for c in all_[large][NOTES]["as_instructed"]["list"] if c["call"].endswith("decisions.md")))),
         "With the longer CLAUDE.md, which `lliki init --agent claude` adds, it is more than 1.3.0 in %d of 6 situations and more than plain notes in %d; without any file with instructions in %d and %d of 6. Plain notes take far more only in the large project, because their rule says to read all decisions." % (*larger["claude"].values(), *larger["alone"].values())),
        ("EXA-04", "Shortest way to the facts",
         "For all facts that a version can show, one call of %s bytes is enough with 1.4.0 in the normal situation; a careful agent needs at least %s." % (
             number(short[NEW][normal]), joined("%d calls and %s bytes with %s" % (all_[normal][c]["shortest"]["calls"], number(short[c][normal]), c) for c in others)),
         {c: {n: {k: all_[n][c]["shortest"][k] for k in ("calls", "bytes", "facts_present")} for n in SITUATIONS} for c in CONDITIONS}, six,
         "In the large project: %s bytes with 1.4.0, against %s. Plain notes do not say that a check is outdated. Reading only the view leaves out the rest of the task file." % (
             number(short[NEW][large]), joined("%s with %s" % (number(short[c][large]), c) for c in others)),
         "Plain notes show one fact less. The one call leaves out the rest of the task file and both files that the task names."),
        ("EXA-05", "Facts of the 12 failure scenarios",
         "In 12 scenarios of interrupted work, the first step shows %d of %d facts with 1.4.0, %s; after all instructed steps it is %d, against %s." % (
             count[NEW]["first step"], every, joined("%d with %s" % (count[c]["first step"], c) for c in others), after[NEW], joined(str(after[c]) for c in others)),
         count, "12 scenarios, %d facts, exact" % every,
         "The first step is `lliki context` with 1.4.0, and the handover note with the others. The project wrote the scenarios: %d because a newer version should help, %d neutral, and %d that may go against the newer version. "
         "Plain notes show the decision in scenarios 5, 8 and 13, because their rules say to read all decisions; lliki does not."
         % tuple(sum(r["expectation"] == w for r in data["scenarios"]["scenarios"]) for w in ("newer", "neutral", "may go against the newer version")),
         "After all steps, plain notes are close. The project chose the scenarios."),
        ("EXA-06", "Failures that look passed",
         "Of two checks that looked passed but were not, a test failure hidden behind a pipe and a check that skipped its tests, 1.4.0 caught %s, 1.3.0 %s and plain notes %s." % tuple(words[hidden[c]] for c in (NEW, *others)),
         hidden, "2 of the 12 scenarios (4 and 9), exact",
         "Two cases that the developers knew. Caught means that the record says it. For the skipped check, `lliki context` says only that one check says skipped; the task file names it. It works only when the output says so; a failure that prints nothing is still recorded as passed. "
         "In the notes, the first agent looked only at the exit code.", "Two cases that the developers knew; a failure that prints nothing is not caught."),
        ("EXA-07", "Work that moves to another computer",
         "After a clone on another computer, 1.4.0 and 1.3.0 show %d of %d facts; plain notes show %d, and %d when the handover was committed." % (
             clone[NEW]["facts_present"], clone[NEW]["facts_of"], clone[NOTES]["facts_present"], clone[COMMITTED]["facts_present"]),
         {c: missing(data, clone[c]) for c in clone}, "1 of the 6 situations, exact",
         "lliki keeps the note, the blocker and the records of checks on one computer on purpose, so they do not travel. 1.4.0 says so in its output; it does not change it.", "On purpose: these notes are private in lliki."),
        ("EXA-08", "Time of lliki's own commands",
         "lliki's own commands in a take-over take %s ms with 1.4.0, against %s ms with 1.3.0." % tuple(span([time_of[c][n] for n in active]) for c in (NEW, OLD)),
         {n: {c: data["seconds"]["take_over"][n][c] for c in (NEW, OLD)} for n in SITUATIONS}, "%d runs of each, versions in turn, one laptop" % data["seconds"]["runs"],
         "Medians of the five situations with unfinished work. Seconds of a command, not of an agent. Plain notes need no such command. 1.4.0 does more in its one command than 1.3.0 in its own.",
         "Time of a command, not of an agent; slower than before. In the review %d ms, against %d. Load average %s at the start." % (*(time_of[c]["review-finished-task"] for c in (NEW, OLD)), load)),
    ]


def table(head, body):
    return ["| %s |" % " | ".join(head), "|%s" % (" --- |" * len(head))] + ["| %s |" % " | ".join(str(c) for c in row) for row in body]


def main_table(data):
    body = []
    for name, title in SITUATIONS.items():
        for condition in (*CONDITIONS, COMMITTED):
            got = data["take_over"][name].get(condition)
            if not got:
                continue
            own, short = got["as_instructed"], got["shortest"]
            time_of = data["seconds"]["take_over"][name].get(condition)
            body.append([title, condition, own["calls"], number(own["bytes"]), number(own["estimated_tokens"]), number(own["bytes_with_agents_md"]), number(own["bytes_with_claude_md"]),
                         "%d of %d" % (own["facts_present"], own["facts_of"]), ", ".join(missing(data, own)) or "-", short["calls"], number(short["bytes"]),
                         "%d of %d" % (short["facts_present"], short["facts_of"]), "%d ms" % time_of["median_ms"] if time_of else "-"])
    return table(["Situation", "Version", "Calls", "Bytes", "Tokens (bytes / 4)", "Bytes with AGENTS.md (default)", "Bytes with CLAUDE.md", "Facts", "Missing", "Shortest way: calls", "bytes", "facts", "lliki's commands"], body)


def section(data, metrics):
    """The part of EVIDENCE.md: the claims for the website, the main table, and what goes against 1.4.0."""
    page = ["## Exact figures: 1.3.0, 1.4.0 and plain notes", "", "**%s**" % BESIDE, "", NOT_RUN, "",
            MEASURED_ON % data["versions"][NEW]["commit"] + " Every call with the sentence that asks for it, and how this was measured: [EXACT.md](EXACT.md).", "",
            "### Claims for the website", "", "Each one only with its sample and its limit.", ""]
    page += table(["Claim", "Measured on", "Limit"], [[m["sentence"], m["sample"], m["claim_limit"]] for m in metrics])
    page += ["", "### Where 1.4.0 is not better", ""] + ["- " + line for line in not_better(data)]
    return page + ["", "### Main table", ""] + main_table(data) + [""]


def document(data):
    """EXACT.md."""
    versions, seconds, machine = data["versions"], data["seconds"], data["machine"]
    page = ["# Exact figures: taking over work", "", "Generated by `python3 benchmarks/evidence.py render` from [data/exact.json](data/exact.json); do not edit. "
            "Measured by `python3 benchmarks/exact.py measure` on %s; `exact.py check` repeats all but the times." % data["date"], "", "**%s**" % BESIDE, "", NOT_RUN, "",
            MEASURED_ON % versions[NEW]["commit"], ""]
    page += table(["Version", "Commit", "Wheel (sha256)", "Files with the agent instructions"], [
        [c, "`%s`" % versions[c]["commit"] if "commit" in versions[c] else "-", "`%s`" % versions[c]["wheel_sha256"] if "commit" in versions[c] else "-",
         ", ".join("%s %s bytes" % (f, number(s)) for f, s in sorted(data["instruction_files"][c].items()))] for c in CONDITIONS])
    page += ["", "## How it was measured", "",
             "- **The work is the same everywhere:** one task, one commit of a change, one check that passed and is outdated, one that failed, one other command that failed, and a file that is not committed. The situations are those of `tests/bench_handover.py` in the 1.4.0 commit. The project wrote them while it developed 1.4.0.",
             "- **As instructed:** the calls that the version's own instructions ask for. An agent needs a few that no sentence asks for; they count too, for every version alike, and are marked below.",
             "- **Shortest way:** out of a fixed list of 5 to 15 calls, the choice with the fewest bytes that shows every fact that any of them shows. All choices were tried. It is what a careful agent could do who already knows which calls to make, so it is kinder to an old version than its instructions are.",
             "- **The agent instructions are counted apart**, because most agents load them by themselves, and in two ways. `lliki init` without options writes `AGENTS.md` only. `lliki init --agent claude` also writes `CLAUDE.md`, which is longer; the column \"with CLAUDE.md\" is for an agent that reads this file instead. "
             "The two files ask for the same calls. The notes have only `AGENTS.md`, so both columns are the same for them.",
             "- **Files that the task names:** the task says to read a document and a source file. They are counted in every condition, also in the review.",
             "- **The review** does not continue the work. So no condition reads what its instructions name for continuing or taking over: not `lliki context`, not the scratchpad, not `docs/HANDOVER.md`. With it, the notes would need one more call.",
             "- **The command that failed:** 1.4.0 keeps it with `lliki capture`, and the notes write it into `docs/CHECKS.md`. 1.3.0 has no command for it, so here it is recorded as a check; whether an agent would do that is an assumption, and it is in favour of 1.3.0.",
             "- **Plain notes:** a check is not marked as outdated. Its commit is written down, so an agent can work it out with Git; this is not counted. The note of the first agent is not committed, as in the 12 scenarios; the row \"handover committed\" shows the other case.",
             "- **Tokens** are %s." % data["tokens"], "", "## Results", ""] + main_table(data)
    page += ["", "## Where 1.4.0 is not better", ""] + ["- " + line for line in not_better(data)]
    page += ["", "## Facts in the 12 failure scenarios", "", "The same list of facts for all. First step: %s. \"Later step\" is a file or a Git command that the instructions lead to or that an agent needs anyway; "
             "\"only elsewhere\" is recorded in a place that the instructions do not lead to; \"not recorded\" can be found only by a new check of the code." % joined(
                 "`%s` with %s" % (data["scenarios"]["first_step"][c], c) for c in CONDITIONS), ""]
    page += table(["Of %d facts" % data["scenarios"]["facts"]] + [c for c in CONDITIONS], [[w] + [data["scenarios"]["count"][c][w] for c in CONDITIONS] for w in data["scenarios"]["count"][NEW]])
    page += [""] + table(["Scenario", "Expected before", "Fact"] + [c for c in CONDITIONS], [
        ["%d. %s" % (r["id"], r["title"]), r["expectation"], fact] + [r["facts"][c][fact] for c in CONDITIONS] for r in data["scenarios"]["scenarios"] for fact in r["facts"][NEW]])
    page += ["", "## Time of lliki's own commands", "", "Seconds of a command are not agent time. %d runs of each, the versions in turn, after one that is not counted; the measurement started nothing else. "
             "A laptop with %s, %d threads, %s, Python %s. Load average %s at the start and %s at the end, partly from the measurement itself. Starting Python alone takes %d ms (median)." % (
                 seconds["runs"], machine["cpu"], machine["threads"], machine["system"], machine["python"], seconds["load_average_at_start"], seconds["load_average_at_end"], seconds["python_alone"]["median_ms"]), ""]
    page += table(["Situation", "Version", "Commands", "Median", "Middle half", "Lowest and highest"], [
        [SITUATIONS[n], c, ", ".join("`%s`" % x for x in v["commands"]), "%d ms" % v["median_ms"], "%d to %d ms" % tuple(v["middle_half_ms"]), "%d to %d ms" % tuple(v["range_ms"])]
        for n, got in seconds["take_over"].items() for c, v in got.items() if c in CONDITIONS])
    page += ["", "## Every call", ""]
    for name, title in SITUATIONS.items():
        page += ["### " + title[0].upper() + title[1:], ""]
        page += table(["Version", "Call", "Bytes", "Sentence in AGENTS.md", "Sentence in CLAUDE.md"], [
            [c, "`%s`" % x["call"], number(x["bytes"]), *(["\u201c%s\u201d" % x.get("instruction_in_agents_md", x["instruction"]), "\u201c%s\u201d" % x["instruction"] if "instruction_in_agents_md" in x else "no such file"]
                if "instruction" in x else ["none: " + x["not_asked_for"], "none" if c in (OLD, NEW) else "no such file"])]
            for c, got in data["take_over"][name].items() if c in (*CONDITIONS, COMMITTED) for x in got["as_instructed"]["list"]])
        page += ["", "Shortest way:", ""] + ["- %s: %s" % (c, ", ".join("`%s` (%s)" % (x["call"], number(x["bytes"])) for x in got["shortest"]["list"]))
                                                for c, got in data["take_over"][name].items() if c in (*CONDITIONS, COMMITTED)] + [""]
    return "\n".join(page)
