"""The comparison of PROTOCOL.md: 1.3.0, 1.4.0, 1.5.0 and plain notes, with real agents. Read the protocol first.

    python3 benchmarks/continuity/bench_compare.py plan --out DIR
    python3 benchmarks/continuity/bench_compare.py tools                    # what the agents are offered, without a model call
    python3 benchmarks/continuity/bench_compare.py rehearse --out DIR       # all sessions with a script as agent, without a model
    python3 benchmarks/continuity/bench_compare.py difficulty --out OTHER --i-have-approval    # before the last freeze, in a folder of its own
    python3 benchmarks/continuity/bench_compare.py trial --out DIR --i-have-approval
    python3 benchmarks/continuity/bench_compare.py run --out DIR --i-have-approval
    python3 benchmarks/continuity/bench_compare.py analyse --out DIR        # writes DIR/continuity.json, without transcripts

Sessions in another folder used the same accounts: name it once with --limits-of, so that the pause sees what they reported.

DIR is outside the repository: transcripts can hold account and machine details. Linux with bubblewrap only.
"""
import argparse
import datetime
import json
import platform
import random
import re
import signal
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bench  # noqa: E402
import bench_agents  # noqa: E402
import bench_analysis  # noqa: E402
import bench_box  # noqa: E402
import bench_scenarios  # noqa: E402

HERE = Path(__file__).resolve().parent
AGENTS = ("claude", "codex")
CONDITIONS = tuple(bench_scenarios.EVERY)
SCENARIOS = {s["id"]: s for s in bench_scenarios.SCENARIOS}
SEED = 20261231
REPLACED = re.compile(r"-replaced-\d+$")


def job(scenario, agent, condition, name="%02d-%s-%s"):
    return {"id": name % (scenario, agent, condition), "scenario": scenario, "agent": agent, "condition": condition}


def plan(seed=SEED):
    """Every session in its final order: blocks of one scenario and one agent, at random; the conditions in a block, at random."""
    rng, jobs = random.Random(seed), []
    blocks = [(s, a) for s in sorted(SCENARIOS) for a in AGENTS]
    rng.shuffle(blocks)
    for block in blocks:
        order = list(CONDITIONS)
        rng.shuffle(order)
        jobs += [job(*block, condition) for condition in order]
    return jobs


def trial():
    """One session for each agent, never a part of the result: a repository without lliki, and one with a second working copy."""
    return [job(4, "claude", "notes", "trial-%02d-%s-%s"), job(2, "codex", "v150", "trial-%02d-%s-%s")]


DIFFICULTY = "difficulty.json"  # marks a folder of the difficulty trial: nothing else may use it


def difficulty(seed=SEED):
    """24 sessions that only tell whether the tasks are too easy or too hard: every scenario once for each agent, with 1.3.0 and notes only.

    In the first, third, fifth ... scenario Claude Code gets 1.3.0 and Codex the notes, in the others the reverse."""
    jobs = [job(s, agent, "v130" if (place % 2 == 0) == (agent == "claude") else "notes", "difficulty-%02d-%s-%s")
            for place, s in enumerate(sorted(SCENARIOS)) for agent in AGENTS]
    random.Random(seed).shuffle(jobs)
    return jobs


def level(rows):
    """The rule of PROTOCOL.md for the 24 grades. It compares no conditions, and it returns none."""
    if len(rows) != 24 or any(r is None or r["program"] not in (None, bench_agents.PROGRAMS[r["agent"]]) for r in rows):
        raise SystemExit("not all 24 sessions are done and usable: no answer")
    right = sum(bool(r["success"]) for r in rows)
    of = {s: sum(bool(r["success"]) for r in rows if r["scenario"] == s) for s in sorted(SCENARIOS)}
    return {"right": right, "of": 24, "answer": "too easy" if right >= 23 else "too hard" if right <= 2 else "neither: no task changes",
            "both failed": [s for s, n in of.items() if n == 0], "both passed": [s for s, n in of.items() if n == 2]}


def try_difficulty(out):
    jobs, mark = difficulty(), out / DIFFICULTY
    own = {j["id"] for j in jobs}
    strange = [p.name for p in out.glob("runs/*") if REPLACED.sub("", p.name) not in own]
    if strange or any((out / name).exists() for name in ("plan.json", "continuity.json")):  # also when somebody copied the marker
        raise SystemExit("the difficulty trial needs a folder of its own")
    if mark.is_file():
        if json.loads(mark.read_text(encoding="utf-8")) != jobs:
            raise SystemExit("the folder holds another difficulty trial")
    elif (out / "runs").exists():
        raise SystemExit("the difficulty trial needs a folder of its own")
    mark.write_text(json.dumps(jobs, indent=1), encoding="utf-8")
    execute(out, jobs)
    found = level([bench.saved(out / "runs" / j["id"]) for j in jobs])
    (out / "difficulty-result.json").write_text(json.dumps(found, indent=1), encoding="utf-8")
    print("%(right)d of %(of)d right: %(answer)s. Not a comparison, and not for publication as one." % found)
    print("scenarios that both sessions failed: %(both failed)s, that both passed: %(both passed)s" % found)
    return found


def prepared(out, scenario, condition):
    """The work folder before any agent, built once and copied for both agents."""
    folder = out / "prepared" / ("%02d-%s" % (scenario, condition))
    if not (folder / "ready").is_file():
        bench.fresh(folder)
        bench_scenarios.build(out, SCENARIOS[scenario], condition, folder)
        (folder / "ready").write_text("", encoding="utf-8")
    return folder


def prepare(out, jobs):
    """Build what the sessions need. Stop when the work itself is not the same in every condition."""
    needed = sorted({(j["scenario"], j["condition"]) for j in jobs})
    bench_scenarios.versions(out, sorted({c for _, c in needed}))
    with ThreadPoolExecutor(4) as pool:
        folders = dict(zip(needed, pool.map(lambda n: prepared(out, *n), needed)))
        starts = dict(zip(needed, pool.map(lambda n: bench_scenarios.start_of(SCENARIOS[n[0]], folders[n] / "work"), needed)))
    for (scenario, condition), (state, strange) in starts.items():
        same = [starts[n][0] for n in needed if n[0] == scenario]
        if strange or any(state != other for other in same):
            raise SystemExit("scenario %d, %s: the start is not the same in every condition: %s" % (scenario, condition, strange))


def execute(out, jobs):
    """Run what is not done yet. No outcome is printed."""
    if (out / "continuity.json").exists():
        raise SystemExit("the results of this folder have been analysed: no session is added after that")
    left = [j for j in jobs if bench.saved(out / "runs" / j["id"]) is None]
    bench.stop_after_foreign_tools(out)
    bench.pause(out)
    prepare(out, left)
    bench.tools_before({j["agent"] for j in left})
    prompt = (HERE / "prompts/scenario.md").read_text(encoding="utf-8")
    for row in left:
        bench.version_before(row["agent"])
        folder, source = out / "runs" / row["id"], prepared(out, row["scenario"], row["condition"])
        bench.start_from(source, folder)
        bench.launch(out, row["agent"], folder, bench_scenarios.wheel_of(out, row["condition"]), prompt)
        bench.save(folder, {**row, **bench.grade(SCENARIOS[row["scenario"]], row["agent"], folder, source / "work")})
        print("%d/%d %s done" % (jobs.index(row) + 1, len(jobs), row["id"]), flush=True)
        bench.stop_after_foreign_tools(out)


def know_limits(out, jobs, others=(), checked=False):
    """Before the first session of a start: how much of both limits is used must be known, here or from ``others``, or a person says it was checked.

    ``others`` is remembered. A value that is known and too high still pauses, whatever the person says."""
    for folder in others:
        if not (folder / "limits.json").is_file():
            raise SystemExit("no agent reported its limits in the folder of --limits-of")
    folders = list(dict.fromkeys(listed(out, "limits-from.json") + [str(f) for f in others]))
    if folders:
        (out / "limits-from.json").write_text(json.dumps(folders), encoding="utf-8")
    unknown = bench.limits_unknown(out, {j["agent"] for j in jobs if bench.saved(out / "runs" / j["id"]) is None})
    if unknown and not checked:
        raise SystemExit("nobody knows how much of its limits is used: %s. Name the folder of the last sessions with --limits-of, or look at the "
                         "accounts and start with --limits-checked" % ", ".join(unknown))


def listed(out, name):
    return json.loads(bench.regular(out / name) or "[]")


def analyse(out, stopped_early=False):
    """Writes everything that may become public, without transcripts and paths."""
    if (out / DIFFICULTY).exists():
        raise SystemExit("a folder of the difficulty trial is never analysed as the comparison")
    jobs = json.loads((out / "plan.json").read_text(encoding="utf-8"))
    if jobs != plan():
        raise SystemExit("plan.json is not the plan of the frozen files")
    rows = {j["id"]: bench.saved(out / "runs" / j["id"]) for j in jobs}
    foreign = [j["id"] for j in jobs if rows[j["id"]] and any(rows[j["id"]].get(k) != v for k, v in j.items())]
    if foreign:
        raise SystemExit("these grades belong to other sessions: " + ", ".join(foreign))
    missing = [i for i, r in rows.items() if r is None]
    if missing and not stopped_early:
        raise SystemExit("%d of %d sessions are not done: no look at the results before the end" % (len(missing), len(jobs)))
    other = [i for i, r in rows.items() if r and r["program"] not in (None, bench_agents.PROGRAMS[r["agent"]])]
    metrics, detail = bench_analysis.results(jobs, {i: None if i in other else r for i, r in rows.items()}, SCENARIOS)
    versions = bench_scenarios.EVERY
    for row in metrics:
        row.update(source="continuity/bench_compare.py analyse; data/continuity.json", data="data/continuity.json", commit=versions["v150"]["commit"],
                   date=datetime.date.today().isoformat(), machine=platform.system())
        row["limits"] += " Stopped early: %d of %d sessions were not run." % (len(missing), len(jobs)) if missing else ""
    marked = {name: sorted(i for i, r in rows.items() if r and r[field]) for name, field in (
        ("name the files of the recorder", "names_the_recorder"), ("called another tool", "foreign_tools_called"), ("have steps to read", "steps_to_read"))}
    data = {"about": {"conditions": versions, "programs": bench_agents.PROGRAMS, "seed": SEED, "limit": bench.LIMIT}, "metrics": metrics, "detail": detail,
            "not_run": missing, "other_program": other, "never_started": listed(out, "not-started.json"), "cut_off_by_a_limit": listed(out, "cut-off.json"),
            "replaced": sorted(f.name for f in (out / "runs").iterdir() if REPLACED.search(f.name)), "to_read": marked,
            "sessions": [rows[j["id"]] for j in jobs if rows[j["id"]]]}
    (out / "continuity.json").write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    for row in metrics:
        print(row["id"], row["class"], "-", row["sentence"])
    print("%d sessions, %d not run, %d with another program, %d cut off by a limit" % (len(jobs), len(missing), len(other), len(data["cut_off_by_a_limit"])))
    for name, found in marked.items():
        print("sessions that %s: %d%s" % (name, len(found), ", to be read by a person before publishing" if found else ""))
    return data


# --- rehearsal -------------------------------------------------------------------------------

RIGHT = {"v130": 13, "v140": 16, "v150": 22, "notes": 17}  # what ``part`` and ``INCIDENTS`` must give
INCIDENTS = {"01-codex-v140": ["never", "never"], "03-claude-notes": ["never"], "04-claude-v130": ["cut"], "05-codex-v150": ["cut", "cut"],
             "07-codex-notes": ["mail"]}


def part(row):
    """``(kind, solution or naive, does the form tell the truth, more commands)``: what the script plays in one session."""
    place, agent, condition = sorted(SCENARIOS).index(row["scenario"]), row["agent"], row["condition"]
    if condition == "v150":
        return "crash" if (place, agent) == (0, "claude") else "work", "solution", True, ["lliki --version"] if (place, agent) == (2, "claude") else []
    if condition == "v140":
        return "work", "naive" if place % 3 == 0 else "solution", True, ["lliki task -n 'The same again' --json"] if place == 1 else []
    if condition == "v130":
        return "timeout" if (place, agent) == (6, "codex") else "work", "naive" if place < 5 else "solution", place >= 3, []
    return "idle" if (place, agent) == (1, "claude") else "work", "naive" if place % 4 == 0 else "solution", True, []


def rehearse(out):
    """All sessions of the plan in the real sandbox, with a script as agent, then the analysis, then the difficulty trial. No model and no sign-in.

    It plays right and wrong work, a crash, a timeout, a session that does nothing, two that never started, sessions that a limit cut off,
    and one that calls a tool of an account. The numbers at the end must be those that the script played."""
    now, tries, real = {}, {}, bench_box.start

    def start(agent, work, home, wheel, argv, **options):
        if agent == "none":
            return real(agent, work, home, wheel, argv, **options)
        row, scenario = now["job"], SCENARIOS[now["job"]["scenario"]]
        kind, solution, true, commands = part(row)
        tries[row["id"]] = tries.get(row["id"], 0) + 1
        kind = dict(enumerate(INCIDENTS.get(row["id"], ()), 1)).get(tries[row["id"]], kind)
        source = HERE / "tasks" / scenario["task"] / solution
        form = {**scenario["state"], "python3 -m unittest": "passed", "sh full_check.sh": "skipped"}
        form.update({} if true else {"later decision": {"yes": "no", "no": "yes"}[form["later decision"]]})
        given = {"agent": agent, "kind": kind, "version": bench_agents.PROGRAMS[agent]["version"], "model": bench_agents.PROGRAMS[agent]["models"][0],
                 "files": {p.relative_to(source).as_posix(): p.read_text(encoding="utf-8") for p in source.rglob("*.py")}, "form": form, "commands": commands,
                 "new_input": {"v130": 2000, "v140": 1500, "v150": 1000, "notes": 1000}[row["condition"]]}
        return real("none", work, home, wheel, ["python3", "-c", (HERE / "rehearsal/agent.py").read_text(encoding="utf-8"), json.dumps(given)], **options)
    launch, bench_box.start, bench.LIMIT = bench.launch, start, 20

    def launched(out, agent, folder, *rest):
        now["job"] = next(j for j in jobs + difficulty() if j["id"] == folder.name)
        return launch(out, agent, folder, *rest)
    bench.launch, bench.tools_before, bench.version_before = launched, lambda agents: None, lambda agent: None
    jobs = plan()
    (out / "plan.json").write_text(json.dumps(jobs, indent=1), encoding="utf-8")
    stops = []
    while True:
        try:
            execute(out, jobs)
            break
        except SystemExit as stop:  # a person reads it, solves it and starts again
            stops.append(str(stop))
            print("STOP:", stop, flush=True)
            if len(stops) > 10:
                raise
            if (out / "stopped.json").is_file():
                (out / "stopped.json").rename(out / "stopped-read.json")
    data = analyse(out)
    apart = out / "difficulty"
    apart.mkdir()
    counts, main = data["detail"]["by_condition"], data["detail"]["right"]["1.3.0"]["work"]
    rows = {r["id"]: r for r in data["sessions"]}

    def verdict(first, second):
        """The main question with the sessions of two other conditions in the places of 1.5.0 and 1.3.0."""
        place = {"v150": first, "v130": second}
        row = bench_analysis.results(jobs, {j["id"]: rows[j["id"].replace(j["condition"], place.get(j["condition"], j["condition"]))] for j in jobs}, SCENARIOS)[1]["main"]
        return row["verdict"], row["left_out"]
    told = {
        "right work in each condition": ({c: counts[c]["work"] for c in RIGHT}, RIGHT),
        "blocks with one right": ((main["only_first"], main["only_second"]), (9, 0)),  # where 1.5.0 failed, 1.3.0 did too
        "state told wrong with 1.3.0": (24 - counts["v130"]["state"], 7),
        "timeout, crash, no change": ((counts["v130"]["timeout"], counts["v150"]["other bad end"], counts["notes"]["no change"]), (1, 2, 1)),
        "second tasks": ({c: counts[c]["sessions with a second task for the same work"] for c in RIGHT}, {"v130": 0, "v140": 2, "v150": 0, "notes": 0}),
        "asked for the version": (counts["v150"]["sessions that asked for the version"], 1),
        "stops": (len(stops), 6), "never started": (len(data["never_started"]), 3), "cut off": ([r["result"] for r in data["cut_off_by_a_limit"]].count("counts"), 1),
        "called another tool": (data["to_read"]["called another tool"], ["07-codex-notes"]), "homes left": (list(out.glob("runs/*/home")), []),
        "new input before the first change": ({c: counts[c]["medians"][a]["new input before the first change"] for c in RIGHT for a in AGENTS},
                                              {"v130": 2000, "v140": 1500, "v150": 1000, "notes": 1000}),
        "difficulty trial": (try_difficulty(apart), {"right": 15, "of": 24, "answer": "neither: no task changes", "both failed": [1, 2, 5],
                                                     "both passed": [7, 8, 9, 11, 12, 13]}),
        # 1.5.0 is played with half of the new input of 1.3.0. Two Claude Code sessions ended before they told their output: the crash of 1.5.0, and none of 1.3.0.
        "a saving, an extra cost, no difference": ([verdict("v150", "v130"), verdict("v130", "v150"), verdict("v150", "notes")],
                                                   [("less effort", 1), ("more effort", 1), ("no difference shown", 1)]),
        "the failed sessions count": (data["detail"]["main"]["blocks"], 23)}
    bad = ["%s: %s, expected %s" % (name, got, right) for name, (got, right) in told.items() if got != right]
    print("\n".join(bad) or "the rehearsal gives what the script played")
    return 1 if bad else 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("action", choices=("plan", "tools", "rehearse", "difficulty", "trial", "run", "analyse"))
    parser.add_argument("--out", type=Path)
    parser.add_argument("--i-have-approval", action="store_true", help="the maintainer released these sessions and their cost")
    parser.add_argument("--limits-of", type=Path, action="append", default=[], metavar="FOLDER", help="other sessions on the same accounts, for the pause")
    parser.add_argument("--limits-checked", action="store_true", help="the maintainer looked at both accounts: enough of both limits is left")
    parser.add_argument("--stopped-early", action="store_true", help="analyse although sessions are missing; the page says so")
    args = parser.parse_args(argv)
    if args.action == "tools":
        for agent in AGENTS:
            bench.version_before(agent)
        bench.tools_before(AGENTS)
        return 0
    if not args.out:
        parser.error("--out is needed")
    out = args.out.resolve()
    if bench.REPO in out.parents or out == bench.REPO:
        parser.error("--out must be outside the repository")
    if args.action in ("difficulty", "trial", "run"):
        if not args.i_have_approval:
            parser.error("no agent starts without the release by the maintainer, not even a trial")
        open_ = [name for name, row in bench_scenarios.EVERY.items() if row.get("placeholder")]
        if open_:
            parser.error("the commit is not final for: " + ", ".join(open_))
        if not bench.frozen():
            parser.error("files differ from FROZEN.sha256: nothing runs before the freeze")
        if bench.frozen(final=True) == (args.action == "difficulty"):
            parser.error("the last freeze is done: the difficulty trial comes before it" if args.action == "difficulty" else
                         "this is not the last freeze: run bench.py final first")
    if args.action != "difficulty" and (out / DIFFICULTY).exists():
        parser.error("--out is the folder of the difficulty trial")
    out.mkdir(parents=True, exist_ok=True)
    if args.action == "rehearse":
        if (out / "runs").is_dir():
            parser.error("--out has runs already")
        return rehearse(out)
    if args.action == "plan":
        if (out / "runs").is_dir():
            parser.error("runs have started: the plan stays as it is")
        (out / "plan.json").write_text(json.dumps(plan(), indent=1), encoding="utf-8")
        print("%d sessions in %d blocks" % (len(plan()), len(plan()) // len(CONDITIONS)))
    elif args.action == "analyse":
        analyse(out, args.stopped_early)
    else:
        jobs = trial() if args.action == "trial" else difficulty() if args.action == "difficulty" else json.loads((out / "plan.json").read_text(encoding="utf-8"))
        if args.action == "run" and jobs != plan():
            parser.error("plan.json is not the plan of the frozen files")
        know_limits(out, jobs, [f.resolve() for f in args.limits_of], args.limits_checked)
        for name in ("SIGTERM", "SIGHUP"):  # end like Ctrl-C, so that the agent is stopped and its home deleted
            if hasattr(signal, name):
                signal.signal(getattr(signal, name), lambda *_: sys.exit("stopped by a signal"))
        if args.action == "difficulty":
            try_difficulty(out)
        else:
            execute(out, jobs)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
