# Record with: vhs assets/demo.tape   (output: assets/demo.gif)
# Requires: lliki on PATH, git, and charmbracelet/vhs (https://github.com/charmbracelet/vhs)
Output assets/demo.gif

Set FontSize 22
Set Width 1200
Set Height 700
Set Padding 24
Set Theme "Catppuccin Mocha"
Set TypingSpeed 40ms

Hide
Type "cd $(mktemp -d) && git init -q && clear"
Enter
Show

Type "lliki init --default --non-interactive"
Enter
Sleep 3s

Type "lliki task -n 'Implement API'"
Enter
Sleep 2s

Type "lliki decisions new --title 'Use a file lock' --decision 'File lock' --context 'Two writers'"
Enter
Sleep 2s

Type "lliki context --task TASK-001"
Enter
Sleep 5s
