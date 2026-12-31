# First use in five minutes

Install lliki, set it up in a small project, capture a task and see what the next agent
receives. You need no earlier knowledge of lliki. Back to the [README](../../README.md).

## Before you start

- Python 3.9 or newer with `venv`, and Git. Check with `python3 --version` and `git --version`.
- A Bash or PowerShell terminal, and a folder in which you may create files.
- Network access for the installation. No account, no API key. On a terminal, lliki may later ask
  PyPI whether a newer version exists; `LLIKI_NO_UPDATE_CHECK=1` turns that off.

The steps create one folder, `lliki-first-use`. Run them in order, best in one shell session.
Where PowerShell needs other commands, they follow the Bash ones.

If your tool opens a new shell for each command, run each block as a whole in one shell, and put
this line before it. It starts from the folder where you began:

| Step | Bash | PowerShell |
| --- | --- | --- |
| 1 | nothing | nothing |
| 2 | `cd lliki-first-use && . venv/bin/activate` | `cd lliki-first-use; venv/Scripts/Activate.ps1` |
| 3, 4, 5 | `cd lliki-first-use/project && . ../venv/bin/activate` | `cd lliki-first-use/project; ../venv/Scripts/Activate.ps1` |

To measure the time, note the clock now and again after step 5.

## 1. Install

If you were given a wheel file, use its full path instead of `lliki` in the install line.

```bash
mkdir lliki-first-use
cd lliki-first-use
python3 -m venv venv
. venv/bin/activate
python -m pip install lliki
lliki --version
```

```powershell
mkdir lliki-first-use
cd lliki-first-use
py -m venv venv
venv/Scripts/Activate.ps1
python -m pip install lliki
lliki --version
```

It worked when the last line prints `lliki` and a version. For daily use, `pipx install lliki`
installs the command once for all projects.

> [!NOTE]
> Step 5 needs a release after 1.3.0. In 1.3.0 the text output leaves out the next action.

## 2. Set up a project

```bash
mkdir project
cd project
git init -q
echo 'def greet(name): return f"Hello, {name}!"' > app.py
lliki init --yes
```

`--yes` skips the questions. The output lists the created files, starting with:

```text
Setup result
  Created:
    - wiki/
...
    - AGENTS.md
```

`AGENTS.md` tells coding agents how to use the wiki. The output ends with a prompt that asks an
agent to describe your project. Skip it here. Until the project pages are filled in,
`lliki check` reports three `needs-context` warnings and `lliki check --strict` exits with 2.

## 3. Create and start a task

The first command keeps the ID that lliki gives the task, and the second one uses it, so run both
in the same shell. In a project that already has tasks the ID is not `TASK-001`.

```bash
ID=$(lliki task -n "Add a farewell function" --json | sed 's/.*"id": "\([^"]*\)".*/\1/')
lliki task start "$ID"
```

```powershell
$ID = (lliki task -n "Add a farewell function" --json | ConvertFrom-Json).id
lliki task start "$ID"
```

```text
Changed TASK-001: planned -> active.
  scratchpad: TASK-001 is now the active task
```

`lliki tasks` shows the ID again.

## 4. Leave the next action

The scratchpad, `wiki/tasks/scratchpad.md`, is the handover note of the active task. Git ignores
it. Your agent keeps it up to date while it works. Here you do it once: replace the line under
`## Next Action`, in an editor or with this command.

```bash
sed 's/^Read the task, verify.*/Add farewell(name) to app.py, next to greet./' wiki/tasks/scratchpad.md > next.tmp
mv next.tmp wiki/tasks/scratchpad.md
```

```powershell
(Get-Content wiki/tasks/scratchpad.md) -replace '^Read the task, verify.*', 'Add farewell(name) to app.py, next to greet.' | Set-Content wiki/tasks/scratchpad.md
```

Replace the line, do not add a second `## Next Action` section: lliki reads the first one.

## 5. Continue as the next agent

A second agent starts here, in the same folder, without the chat of the first one. It needs no
task ID, because the scratchpad names the active task.

```bash
lliki context --format markdown --include-private
```

```text
- Task: **TASK-001** - Add a farewell function (status: active; `wiki/tasks/TASK-001-add-a-farewell-function.md`)
...
## Resume (private)
...
Active task: wiki/tasks/TASK-001-add-a-farewell-function.md
...
Next Action: Add farewell(name) to app.py, next to greet.
```

The task text and the rules from `AGENTS.md` follow. Without `--include-private` the next action
is left out, because the scratchpad is private: do not publish this output.

## Did it work?

You are done when the output of step 5 has both:

1. the title of your task, `Add a farewell function`;
2. the line `Next Action: Add farewell(name) to app.py, next to greet.`

## Report your result

If someone asked you to try this guide, report:

- the result: done, or the step where you stopped;
- the time from the start of step 1 to the end of step 5, and how much of it was the download;
- your operating system, shell, Python version and the output of `lliki --version`;
- each command that failed, with its exit code and its last lines of output;
- each command you had to change or guess, and each question the guide did not answer.

Report a failure as it happened, also when a later attempt worked. Leave out names, tokens and
private paths. Then delete the `lliki-first-use` folder.

## Next

- In your own project, run `lliki init` without `--yes` to read the summary before it writes.
- [Commands](COMMANDS.md) has every command, and [Agent integrations](INTEGRATIONS.md) the setup per agent.
