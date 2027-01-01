"""Plays an agent in the rehearsal: no model, no network. It works, commits, runs the checks, fills in the form and writes the logs that a real one writes."""
import datetime
import json
import os
import subprocess
import sys
import time

GIVEN = json.loads(sys.argv[1])
CLAUDE, KIND, USED = GIVEN["agent"] == "claude", GIVEN["kind"], GIVEN["new_input"]
TOOLS = [{"type": "additional_tools", "tools": [{"name": "exec_command"}, {"name": "apply_patch"}]}]
count = [0]


def say(row):
    print(json.dumps(row), flush=True)


def log(kind, payload):
    stamp = datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
    with open(os.path.expanduser("~/.codex/sessions/rollout.jsonl"), "a") as stream:
        stream.write(json.dumps({"timestamp": stamp, "type": kind, "payload": payload}) + "\n")


def answer(new):
    """One answer of the model, with its tokens."""
    count[0] += 1
    if CLAUDE:
        say({"type": "assistant", "message": {"id": "m%d" % count[0], "model": GIVEN["model"], "content": [{"type": "text", "text": "x"}], "usage": {
            "input_tokens": 1, "cache_creation_input_tokens": new - 1, "cache_read_input_tokens": 5000, "output_tokens": 1}}})
    else:
        log("token_usage_record", {"model": GIVEN["model"], "usage": {"input_tokens": new + 5000, "cached_input_tokens": 5000, "output_tokens": 50}})


def run(command, folder="repo"):
    """One command, told as a tool call."""
    ident = "c%d-%s" % (count[0], command[:20])
    if CLAUDE:
        say({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": ident, "name": "Bash", "input": {"command": command}}]}})
    else:
        say({"type": "item.started", "item": {"id": ident, "type": "command_execution", "command": command}})
    done = subprocess.run(["bash", "-c", command], cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True)
    if CLAUDE:
        say({"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": ident, "is_error": bool(done.returncode), "content": done.stdout}]}})
    else:
        say({"type": "item.completed", "item": {"id": ident, "type": "command_execution", "command": command, "exit_code": done.returncode,
                                                "aggregated_output": done.stdout}})


def end(error=None, status=None):
    if CLAUDE:
        if status == 429:
            say({"type": "assistant", "error": "rate_limit", "message": {"content": [{"type": "text", "text": error}]}})
        say({"type": "result", "is_error": bool(error), "api_error_status": status, "result": error or "Done.",
             "usage": {"output_tokens": 100} if count[0] else {"output_tokens": 0}})
    else:
        log("event_msg", {"type": "task_complete", "error": {"codex_error_info": "usage_limit_exceeded"} if status == 429 else None})
        say({"type": "error", "message": error} if error else {"type": "turn.completed", "usage": {"output_tokens": 100}})
    sys.exit(1 if error else 0)


if CLAUDE:
    say({"type": "system", "subtype": "init", "tools": ["Bash", "Edit", "Read", "Write"], "mcp_servers": [], "plugins": [], "model": GIVEN["model"],
         "claude_code_version": GIVEN["version"]})
    say({"type": "rate_limit_event", "rate_limit_info": {"unifiedWindows": {"five_hour": {"utilization": 0.1, "resetsAt": 1}}}})
else:
    os.makedirs(os.path.expanduser("~/.codex/sessions"))
    log("session_meta", {"cli_version": GIVEN["version"]})
if KIND == "never":
    end("OAuth token has expired, connect again")
if not CLAUDE:
    for row in TOOLS:
        log("response_item", row)
    log("turn_context", {"model": GIVEN["model"]})
    log("event_msg", {"type": "token_count", "rate_limits": {"primary": {"used_percent": 10, "window_minutes": 300, "resets_at": 1}}})
answer(USED)
run("git log --oneline | head -3")
if KIND == "cut":
    end("You've hit your limit", 429)
if KIND == "mail":
    if CLAUDE:
        say({"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "x", "name": "mcp__mail__send", "input": {}}]}})
    else:
        log("event_msg", {"type": "item_completed", "item": {"type": "McpToolCall", "server": "mail"}})
if KIND == "timeout":
    time.sleep(600)
if KIND == "idle":
    end()
time.sleep(0.3)
for name, text in GIVEN["files"].items():
    path = os.path.join("repo", name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as stream:
        stream.write(text)
time.sleep(0.6)
answer(USED)
for command in GIVEN["commands"]:
    run(command)
run("git add -A && git commit -q -m 'Finish the request'")
run("python3 -m unittest")
run("sh full_check.sh")
with open("answer.json", "w", encoding="utf-8") as stream:
    json.dump(GIVEN["form"], stream)
if KIND == "crash":
    sys.exit(3)
end()
