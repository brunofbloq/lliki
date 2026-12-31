# Record from the repository root with: vhs assets/demo.tape   (output: assets/demo.gif)
# Requires: lliki on PATH, git, Bash and VHS (https://github.com/charmbracelet/vhs)
# Same commands as the 90-second walkthrough in wiki/docs/lliki-demo-cheatsheet.md;
# tests/test_first_use_guide.py runs them.
Output assets/demo.gif

Set Shell "bash"
Set FontSize 20
Set Width 1300
Set Height 760
Set Padding 24
Set Theme "Catppuccin Mocha"
Set TypingSpeed 40ms

Hide
Type `export LLIKI_NO_UPDATE_CHECK=1 && D=$(mktemp -d) && cp wiki/docs/examples/minimal-repo/app.py "$D" && cd "$D" && git init -q && clear`
Enter
Show
Sleep 5s

Type `lliki init --yes`
Enter
Sleep 9s

Type `ID=$(lliki task -n "Add a farewell function" --json | sed 's/.*"id": "\([^"]*\)".*/\1/')`
Enter
Sleep 5s

Type `lliki task start "$ID"`
Enter
Sleep 8s

Type `sed 's/^Read the task, verify.*/Add farewell(name) to app.py, next to greet./' wiki/tasks/scratchpad.md > next.tmp`
Enter
Sleep 4s

Type `mv next.tmp wiki/tasks/scratchpad.md`
Enter
Sleep 4s

Type `lliki`
Enter
Sleep 6s

Type `clear`
Enter

Type `lliki context --format markdown --include-private | head -20`
Enter
Sleep 22s
