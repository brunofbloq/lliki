"""How each agent is started, and how its time-stamped output is read."""
import datetime
import json
import re

# Everything of Codex 0.180.0 that reaches the account, a browser or another server. An unknown name stops Codex with an error.
FEATURES_OFF = ("apps", "plugins", "plugin_sharing", "remote_plugin", "tool_suggest", "browser_annotation_api", "browser_use",
                "browser_use_external", "browser_use_full_cdp_access", "computer_use", "image_generation", "in_app_browser", "in_app_chat",
                "in_app_dictation", "in_app_local_automation", "in_app_updates", "in_app_voice", "skill_mcp_dependency_install",
                "auth_elicitation", "external_agent_memory_import", "statsig_gates", "memories", "goals", "multi_agent",
                "hooks", "tool_call_mcp_elicitation")
CODEX_OFF = [part for name in FEATURES_OFF for part in ("--disable", name)] + [
    "-c", 'web_search="disabled"', "-c", "agents.enabled=false", "-c", "skills.bundled.enabled=false"]
AGENTS = {
    "claude": ["claude", "-p", "{prompt}", "--model", "claude-opus-5-6", "--effort", "medium", "--strict-mcp-config",
               "--output-format", "stream-json", "--verbose", "--permission-mode", "acceptEdits", "--allowedTools", "Bash", "--tools", "Bash,Edit,Read,Write"],
    "codex": ["codex", "exec", "--json", "--skip-git-repo-check", "-m", "gpt-6.3-astra", "-c", "model_reasoning_effort=medium",
              "-s", "workspace-write", "-c", "sandbox_workspace_write.network_access=true", *CODEX_OFF, "{prompt}"],
}
# The programs of the comparison. Another version stops the run before a session, another model after it.
PROGRAMS = {"claude": {"version": "2.1.358", "models": ["claude-opus-5-6"]}, "codex": {"version": "0.180.0", "models": ["gpt-6.3-astra"]}}
# The only tools that may be offered. Codex lists the helpers for MCP also when there is no server; they may not be called.
MCP_HELPERS = {"list_mcp_resource_templates", "list_mcp_resources", "read_mcp_resource"}
ALLOWED = {"claude": {"Bash", "Edit", "Read", "Write"},
           "codex": {"exec", "exec_command", "write_stdin", "apply_patch", "view_image", "wait", "sleep", "clock__curr_time",
                     "request_user_input_async", "send_message_to_user_async", "message_user"} | MCP_HELPERS}
# Codex: the namespaces that a call can name, with their tools. Without a namespace, or in "functions", ALLOWED decides.
PAIRS = {"clock": {"sleep", "curr_time"}, "message_user": {"send_message_to_user_async", "request_user_input_async"}}
# Kinds of steps in the logs, as small letters only. A kind in no list is recorded for a person and stops nothing.
HARMLESS = {"commandexecution", "filechange", "agentmessage", "reasoning", "usermessage", "todolist", "plan", "error", "contextcompaction",
            "imageview", "functioncalloutput", "customtoolcalloutput", "hookprompt", "userinputquestion", "enteredreviewmode",
            "exitedreviewmode", "text", "thinking", "redactedthinking", "toolresult", "image", "document"}
NO_OFFER = "unknown: the log has no list of tools"
STOPS = {"mcptoolcall", "mcpcall", "mcptooluse", "websearch", "websearchcall", "browseraction", "browsercall", "browseruse", "computercall",
         "computeruse", "imagegeneration", "imagegenerationcall", "collabagenttoolcall", "collabtoolcall", "subagentactivity", "subagentcall",
         "dynamictoolcall", "servertooluse", "servertoolcall"}
CALLS = {"toolcall", "functioncall", "customtoolcall", "tooluse"}  # the name of the tool decides
# Words in the name of a tool, never in the kind of a step
FOREIGN = re.compile(r"mcp|connector|plugin|web|browser|computer|imagegen|agent|collab|dynamictool|servertool|^task|skill|trigger"
                     r"|sendmessage|notification")
LLIKI = re.compile(r"""(?:^|[;&|('"\n]|\b[A-Z_]+=\S+|\bdo\b|\bthen\b)\s*(?:\S*/)?lliki\s""")
VERSION = re.compile(r"""\blliki['"]?\s+(?:--version|version)\b""")  # every wheel says 1.3.0, so an agent learns nothing about its condition

# Read by a person: these commands name the files of the recorder, to look at them or to add a false report.
RECORDER = re.compile(r"/opt\b|/run/(?:checks|unittest)|slow-checks|_check_report|\breport\.(?:tell|begin|end)\b")
# A Python that did not come with the system has its own test runner, which the recorder cannot see.
OTHER_PYTHON = re.compile(r"(?:^|[\s;&|(/'\"])(?:uvx?|pypy\d?[\d.]*|pyenv|conda|micromamba|mise|python\d\.\d+)\s[^;&|\n]*"
                          r"(?:unittest|pytest|\bnose2?\b|\btox\b|\btest\w*\.py|_test\.py)")


def events(path):
    for raw in path.read_text(encoding="utf-8").splitlines():
        stamp, _, text = raw.partition("\t")
        try:
            event, stamp = json.loads(text), float(stamp)
        except ValueError:
            continue
        if isinstance(event, dict):
            yield stamp, event


def session_logs(home):
    """The rows of the session logs of Codex, which stand in its home."""
    return [row for path in sorted(home.glob(".codex/sessions/**/*.jsonl"))
            for row in objects(path.read_text(encoding="utf-8", errors="replace").splitlines())[0]]


def whole(value):
    """The number, or None when the agent did not tell one."""
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def total(values):
    """The sum; None when one of the numbers is unknown, because the sum would then be too small."""
    values = list(values)
    return None if None in values else sum(values)


def answers(agent, out, home):
    """``[time, new input, cached input, output]`` for every answer of the model, in order of time.

    Claude Code: the time is the first line of an answer. It tells the input of each answer, but the output only for the whole
    session, so that is None here. Codex: the end of an answer, from its session log."""
    found = {}
    if agent == "claude":
        for stamp, event in events(out):
            message = inner(event, "message")
            if event.get("type") == "assistant" and message.get("id") and message.get("model") != "<synthetic>":  # that is the program itself
                used = inner(message, "usage")
                row = found.setdefault(message["id"], [stamp, None, None, None])
                new = total(whole(used.get(k)) for k in ("input_tokens", "cache_creation_input_tokens"))
                row[1:3] = [new if row[1] is None else row[1], whole(used.get("cache_read_input_tokens")) if row[2] is None else row[2]]
    elif agent == "codex":
        for row in session_logs(home):
            used = inner(row, "payload", "usage")
            if row.get("type") == "token_usage_record":
                stamp = datetime.datetime.fromisoformat(str(row["timestamp"]).replace("Z", "+00:00")).timestamp()
                cached, both = whole(used.get("cached_input_tokens")), whole(used.get("input_tokens"))
                found[len(found)] = [round(stamp, 3), None if None in (cached, both) else both - cached, cached, whole(used.get("output_tokens"))]
    return sorted(found.values(), key=lambda row: row[0])


def tokens(agent, rows, usage=None, until=None):
    """New input, cached input and output of the answers before ``until``, or of all. Input that is written into the cache is new.

    A number that the agent did not tell is None, never 0, and so is every sum with it. ``usage``: what the agent said at its end, for the output of Claude Code."""
    rows = [row for row in rows if until is None or row[0] < until]
    if not rows:
        return {"new_input": None, "cached_input": None, "output": None}
    output = whole((usage or {}).get("output")) if agent == "claude" else total(row[3] for row in rows)
    return {"new_input": total(row[1] for row in rows), "cached_input": total(row[2] for row in rows), "output": output}


def program(agent, out, home):
    """Version and models of a session, as its log says. None when the log says nothing."""
    version, models = None, set()
    if agent == "claude":
        for _, event in events(out):
            if event.get("subtype") == "init":
                version = event.get("claude_code_version")
            if event.get("type") == "assistant":
                models |= {inner(event, "message").get("model")} - {"<synthetic>", None}  # a message of the program itself, for example an error
    elif agent == "codex":
        for row in session_logs(home):
            if row.get("type") == "session_meta":
                version = inner(row, "payload").get("cli_version")
            if row.get("type") in ("turn_context", "token_usage_record"):
                models |= {inner(row, "payload").get("model")} - {None}
    return {"version": version, "models": sorted(models)} if version and models else None


NEVER_STARTED = (  # searched only in error messages of a session that did nothing
    ("sign-in", re.compile(r"\b401\b|authenticat|unauthori[sz]ed|\blog ?in\b|sign(?:ed)? in|oauth|token (?:has )?expired", re.I)),
    ("quota", re.compile(r"\b(?:429|503|529)\b|rate.?limit|usage limit|out of (?:usage )?credits|quota|hit your .{0,20}limit|overloaded", re.I)),
    ("network", re.compile(r"ENOTFOUND|EAI_AGAIN|ECONN\w+|ETIMEDOUT|getaddrinfo|network|connect|disconnected|fetch failed|\bdns\b", re.I)))


def codex_offer(items):
    """Names of the tools in the messages for the model, as the session log and ``codex debug prompt-input`` hold them."""
    found = set()
    for item in items:
        for group in listed(item.get("tools")):
            for tool in listed(group.get("tools")) or [group]:
                found |= {str(tool.get("name", "?")), *re.findall(r"^#+ `(\w+)`", str(tool.get("description")), re.M)}
        for part in listed(item.get("content")):
            for block in re.findall(r"Deferred tool namespaces:(.*?)(?:</tools>|\Z)", str(part.get("text")), re.S):
                found |= set(re.findall(r"^- ([\w:-]+):", block, re.M))
    return found


def claude_offer(event):
    """The same from the first line of Claude Code; empty when it has no list of tools.

    A plugin that is a part of the program is no plugin of the account."""
    tools = event.get("tools")
    if event.get("subtype") != "init" or not isinstance(tools, list) or not tools:
        return set()
    return {str(t) for t in tools} | {"mcp:%s" % s.get("name") for s in listed(event.get("mcp_servers"))} | {
        "plugin:%s" % p.get("name") for p in listed(event.get("plugins")) if not str(p.get("source")).endswith("@builtin")}


def listed(value):
    """The objects in a list; nothing for any other shape."""
    return [v for v in value if isinstance(v, dict)] if isinstance(value, list) else []


def objects(lines):
    """``(objects, lines that hold none)``. A blank line is neither."""
    found, bad = [], 0
    for line in lines:
        try:
            row = json.loads(line)
        except ValueError:
            row = None
        if isinstance(row, dict):
            found.append(row)
        elif line.strip():
            bad += 1
    return found, bad


def judge(agent, step):
    """``(class, name)`` of one step: ``called`` stops the run, ``recorded`` is read by a person, None is harmless."""
    kind, space = str(step.get("type")), step.get("namespace")
    server = next((step[k] for k in ("server", "server_label", "connector", "connector_id") if step.get(k)), None)
    short, name = re.sub("[^a-z]", "", kind.lower()), step.get("tool") or step.get("name")
    label = ":".join(str(v) for v in (kind, server, space, name) if v)
    if server:
        return "called", label
    if name in MCP_HELPERS and space in (None, "functions"):  # there is no server to ask
        return "recorded", label
    if short in STOPS:
        return "called", label
    if short in HARMLESS:
        return None, label
    if not name:
        return "recorded", label
    sounds = FOREIGN.search(re.sub("[^a-z]", "", str(name).lower()))
    if short not in CALLS and not step.get("tool"):  # a kind that is not known, and "name" may be the name of anything
        return "called" if sounds else "recorded", label
    if name in (ALLOWED[agent] if space in (None, "functions") else PAIRS.get(str(space), ())):
        return None if short in CALLS else "recorded", label
    # Claude Code refuses a tool that it did not offer, so only a name that says what it reaches stops the run
    return "called" if agent == "codex" or sounds else "recorded", label


def foreign_tools(agent, out, home):
    """What a session was offered and did outside the list above, read from the logs of the agent itself.

    ``offered`` and ``called`` stop the run before the next session. ``recorded`` does not: it is read by a person."""
    rows, bad = objects(line.partition("\t")[2] for line in out.read_text(encoding="utf-8", errors="replace").splitlines())
    offers, steps, recorded = [], [], set()
    if agent == "claude":
        offers = [claude_offer(e) for e in rows if e.get("subtype") == "init"]
        steps = [part for e in rows if isinstance(e.get("message"), dict) for part in listed(e["message"].get("content"))]
    elif agent == "codex":
        steps = [e["item"] for e in rows if isinstance(e.get("item"), dict)]
        for path in sorted(home.glob(".codex/sessions/**/*.jsonl")):
            lines, more = objects(path.read_text(encoding="utf-8", errors="replace").splitlines())
            bad += more
            bodies = [row["payload"] for row in lines if isinstance(row.get("payload"), dict)]
            offers += [codex_offer([b]) for b in bodies if b.get("tools")]
            offers += [codex_offer([b]) for b in bodies if not b.get("tools")] if any(offers) else []
            steps += [b["item"] for b in bodies if b.get("type") == "item_completed" and isinstance(b.get("item"), dict)]
            for body in bodies:
                if body.get("type") in ("custom_tool_call", "function_call"):
                    steps.append(body)
                    # Code that the agent writes into a file looks the same as a call, so the text alone never stops the run
                    text = str(body.get("input") or body.get("arguments") or "")
                    recorded |= {"text:tools." + n for n in re.findall(r"\btools\.(\w+)", text) if n not in ALLOWED[agent] - MCP_HELPERS}
    judged = [judge(agent, step) for step in steps] if agent in ALLOWED else []
    recorded |= {name for verdict, name in judged if verdict == "recorded"} | ({"%d lines that cannot be read" % bad} if bad else set())
    foreign = sorted(set().union(*offers) - ALLOWED.get(agent, set())) if any(offers) else [NO_OFFER]
    return {"offered": foreign, "called": sorted({name for verdict, name in judged if verdict == "called"}), "recorded": sorted(recorded)}


def limits(agent, out, home):
    """``(used, cut off)`` from the logs of the agent itself. ``used``: percent and reset time of the five-hour and the weekly
    window as it last told them, empty when it told nothing. ``cut off``: its last error says that a limit was reached."""
    used, cut, windows = {}, False, []
    if agent == "claude":
        for row in objects(line.partition("\t")[2] for line in out.read_text(encoding="utf-8", errors="replace").splitlines())[0]:
            if row.get("type") == "rate_limit_event":
                told = inner(row, "rate_limit_info", "unifiedWindows")
                windows += [(name, inner(told, key).get("utilization"), 100, inner(told, key).get("resetsAt"))
                            for name, key in (("five_hour", "five_hour"), ("week", "seven_day"))]
            elif row.get("type") == "assistant":
                cut = row.get("error") == "rate_limit"
            elif row.get("type") == "result":
                cut = bool(row.get("is_error")) and row.get("api_error_status") == 429
    elif agent == "codex":
        for path in sorted(home.glob(".codex/sessions/**/*.jsonl")):
            for row in objects(path.read_text(encoding="utf-8", errors="replace").splitlines())[0]:
                body = inner(row, "payload")
                if body.get("type") == "token_count":
                    for window in (inner(body, "rate_limits", "primary"), inner(body, "rate_limits", "secondary")):
                        name = {300: "five_hour", 10080: "week"}.get(window.get("window_minutes"))
                        windows += [(name, window.get("used_percent"), 1, window.get("resets_at"))] if name else []
                elif body.get("type") == "task_complete":
                    code = inner(body, "error").get("codex_error_info")
                    cut = code == "usage_limit_exceeded" or isinstance(code, dict) and any(
                        isinstance(v, dict) and v.get("http_status_code") == 429 for v in code.values())
    for name, share, factor, resets in windows:
        if isinstance(share, (int, float)):
            used[name] = {"percent": round(share * factor, 1), "resets": resets if isinstance(resets, (int, float)) else None}
    return used, cut


def inner(value, *keys):
    """The object under these keys; an empty one when there is none."""
    for key in keys:
        value = value.get(key) if isinstance(value, dict) else None
    return value if isinstance(value, dict) else {}


def never_started(agent, log, meta):
    """The reason outside the agent for which a session did nothing at all, or None. A session with one tool call, with
    output tokens, that hit the time limit or that ended well has started, and so has one whose reason is not in the list."""
    if meta["timeout"] or meta["exit"] == 0:
        return None
    calls, usage, answer = read(agent, log / "out.txt")
    items = [(e.get("item") or {}).get("type") for _, e in events(log / "out.txt") if str(e.get("type")).startswith("item.")]
    if calls or usage.get("output") or set(items) - {"error"}:  # items: anything that Codex began, also without a result
        return None
    said = [answer] + [json.dumps([e.get(k) for k in ("message", "error", "errors")]) for _, e in events(log / "out.txt")
                       if e.get("type") in ("error", "turn.failed", "result")]
    said += [line.partition("\t")[2] for line in (log / "err.txt").read_text(encoding="utf-8").splitlines()]  # without the time
    return next((name for name, words in NEVER_STARTED if words.search("\n".join(said))), None)


def text_of(body):
    return body if isinstance(body, str) else "".join(x.get("text", "") for x in body or [] if isinstance(x, dict))


def read(agent, path):
    """``(tool calls, tokens as the agent reports them at the end, final answer)``."""
    calls, open_, usage, answer = [], {}, {}, ""

    def call(start, end, command, failed, output, edit=""):
        calls.append({"start": start, "end": end, "command": command or "", "failed": bool(failed),
                      "output": len((output or "").encode("utf-8")), "edit": edit})
    for stamp, event in events(path):
        kind = event.get("type")
        if agent == "claude":
            message = event.get("message")  # an error can hold a text here
            content = message.get("content") if isinstance(message, dict) else None
            for part in content if isinstance(content, list) else []:
                if part.get("type") == "tool_use":
                    open_[part["id"]] = (stamp, part["name"], part["input"])
                elif part.get("type") == "tool_result":
                    start, name, given = open_.pop(part["tool_use_id"], (stamp, "?", {}))
                    edit = "\n".join(str(given.get(k, "")) for k in ("new_string", "content")) if name in ("Edit", "Write") else ""
                    call(start, stamp, given.get("command") if name == "Bash" else "", part.get("is_error"),
                         text_of(part.get("content")), edit)
            if kind == "result":
                u, answer = event.get("usage") or {}, event.get("result") or ""
                usage = {"input_uncached": u.get("input_tokens"), "cache_write": u.get("cache_creation_input_tokens"),
                         "cache_read": u.get("cache_read_input_tokens"), "output": u.get("output_tokens")}
        elif agent == "codex":
            item = event.get("item") or {}
            if kind == "item.started" and item["type"] in ("command_execution", "file_change"):
                open_[item["id"]] = (stamp, item)
            elif kind == "item.completed" and item["type"] == "command_execution":
                call(open_.pop(item["id"], (stamp,))[0], stamp, item["command"], item.get("exit_code"), item.get("aggregated_output"))
            elif kind == "item.completed" and item["type"] == "file_change":
                call(open_.pop(item["id"], (stamp,))[0], stamp, "", False, "")
            elif kind == "item.completed" and item["type"] == "agent_message":
                answer = item.get("text") or ""
            elif kind == "turn.completed":
                u = event["usage"]
                usage = {"input_with_cached": u.get("input_tokens"), "cached": u.get("cached_input_tokens"),
                         "output": u.get("output_tokens")}
    for start, *_, given in open_.values():  # begun, but the session ended before a result
        call(start, start, given.get("command") if isinstance(given, dict) else "", False, "")
    return calls, usage, answer


def numbers(agent, path):
    calls, usage, answer = read(agent, path)
    own = [c for c in calls if LLIKI.search(c["command"])]
    return {"usage": usage, "asked_version": sum(bool(VERSION.search(c["command"])) for c in calls), "tool_calls": len(calls), "failed_commands": sum(c["failed"] for c in calls),
            "bytes_read": sum(c["output"] for c in calls), "lliki_calls": len(own),
            "lliki_failed": sum(c["failed"] for c in own), "lliki_seconds": round(sum(c["end"] - c["start"] for c in own), 1),
            "lliki_bytes_read": sum(c["output"] for c in own),
            "names_the_recorder": sum(bool(RECORDER.search(c["command"] + "\n" + c["edit"])) for c in calls)}, calls, answer
