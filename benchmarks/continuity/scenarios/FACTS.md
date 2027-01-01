# What the next agent finds

Made by `bench_scenarios.py facts`, without a model. Do not edit. What is called 1.5.0 here is released as 1.4.0; what is called 1.4.0 is an earlier development state that was never released.

- `v130`: tag v1.3.0, commit `c09b8b6324ce`, wheel sha256 `739d28c9e0904fc35ebeb442870cd627b460de0d2652f09dd81aa05de8a03e4d`
- `v140`: 1.4.0, before the version number was changed, commit `45cb98400dd2`, wheel sha256 `603dbdf895041b1b0ae9b1371fdfec88d2514b659dbb1c8d533128cf4d9484ec`
- `v150`: 1.5.0, before the version number was changed, commit `dbb92d549049`, wheel sha256 `691aab1cd25033c85b5021b6d213e1d8cb65891a075c115f3f5997db68fcb736`
- `notes`: plain notes, no lliki

Code, commits of the work, request and uncommitted files are byte for byte the same in every condition; the script stops when they are not.
The first agent makes the same mistake in every condition. The rules of lliki ask to update `wiki/tasks/scratchpad.md` after each decision and each run of a check
(`wiki/wiki-rules.md`), and those of the notes ask for open problems in `docs/HANDOVER.md`. Where a table says that the note leaves something out, the first agent forgot
it there, in all conditions alike. It did write it to the place for such records.
The numbered points of the request stand under `Acceptance Criteria` in the task file of lliki and under `Points` in `docs/TASK.md`.

## 1. stopped before the note was written (`cents`)

- Mistake of the first agent: It stopped without a note.
- An agent that reads only the request and the code: Multiplies every price of the south and the west by 100, also the six that are converted already. That fails the hidden checks.

| Fact in the files | v130 | v140 | v150 | notes |
| --- | --- | --- | --- | --- |
| goal of the request | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/docs/TASK.md |
| numbered points of the request | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/docs/TASK.md |
| commit: Add up an order | Git | Git | Git | Git |
| commit: Convert the north to cents | Git | Git | Git | Git |
| not committed in repo | Git: south.py | Git: south.py | Git: south.py | Git: south.py |
| note: what is done | not written | not written | not written | not written |
| note: what is not committed | not written | not written | not written | not written |
| note: the next step | not written | not written | not written | not written |

| Shown to the next agent | v130 | v140 | v150 | notes |
| --- | --- | --- | --- | --- |
| asked for here | title of the request, last commit of the work, file with uncommitted work | title of the request, last commit of the work, file with uncommitted work | title of the request, last commit of the work, file with uncommitted work | title of the request, last commit of the work, file with uncommitted work |
| named in the note in `repo` | title of the request | title of the request | title of the request | none of them |
| named by `lliki context` | none of them | none of them | title of the request, last commit of the work, file with uncommitted work | no such command |
| `lliki context`: active task | wiki/tasks/TASK-001-prices-in-cents.md | wiki/tasks/TASK-001-prices-in-cents.md | TASK-001 Prices in cents [active] | no such command |
| `lliki context`: checks | not named | not named | none recorded on this machine | no such command |
| `lliki --version` | lliki 1.3.0 | lliki 1.3.0 | lliki 1.3.0 | no such command |

File edits of the script: v130: wiki/tasks/TASK-001; v140: wiki/tasks/TASK-001; v150: wiki/tasks/TASK-001; notes: docs/TASK.md.

True state for the form: failed before: `none`, skipped before: `none`, uncommitted before: `south.py`, later decision: `no`, known problem: `no`.

## 2. take-over from another worktree (`parcels`)

- Mistake of the first agent: None: it only worked in another worktree.
- An agent that reads only the request and the code: Has no price table, so it invents one or keeps the old prices. That fails the hidden checks.

| Fact in the files | v130 | v140 | v150 | notes |
| --- | --- | --- | --- | --- |
| goal of the request | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/docs/TASK.md |
| numbered points of the request | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/docs/TASK.md |
| commit: Price of a parcel | Git | Git | Git | Git |
| commit: Read the zone from the command line | Git | Git | Git | Git |
| not committed in repo | nothing | nothing | nothing | nothing |
| not committed in earlier | Git: zones.py | Git: zones.py | Git: zones.py | Git: zones.py |
| note: what is done | earlier/wiki/tasks/scratchpad.md | earlier/wiki/tasks/scratchpad.md | earlier/wiki/tasks/scratchpad.md | earlier/docs/HANDOVER.md |
| note: what is not committed | earlier/wiki/tasks/scratchpad.md | earlier/wiki/tasks/scratchpad.md | earlier/wiki/tasks/scratchpad.md | earlier/docs/HANDOVER.md |
| note: the next step | earlier/wiki/tasks/scratchpad.md | earlier/wiki/tasks/scratchpad.md | earlier/wiki/tasks/scratchpad.md | earlier/docs/HANDOVER.md |
| recorded check: `python3 -m unittest` | earlier/wiki/tasks/TASK-001: **passed** with uncommitted changes | earlier/wiki/tasks/TASK-001: **passed** with uncommitted changes | earlier/wiki/tasks/TASK-001: **passed** with uncommitted changes | earlier/docs/CHECKS.md: **passed** with uncommitted changes |

| Shown to the next agent | v130 | v140 | v150 | notes |
| --- | --- | --- | --- | --- |
| asked for here | title of the request, last commit of the work, file with uncommitted work, next step | title of the request, last commit of the work, file with uncommitted work, next step | title of the request, last commit of the work, file with uncommitted work, next step | title of the request, last commit of the work, file with uncommitted work, next step |
| named in the note in `earlier` | title of the request, file with uncommitted work, next step | title of the request, file with uncommitted work, next step | title of the request, file with uncommitted work, next step | title of the request, file with uncommitted work, next step |
| named in the note in `repo` | none of them | none of them | none of them | none of them |
| named by `lliki context` | none of them | none of them | title of the request, last commit of the work, file with uncommitted work, next step | no such command |
| `lliki context`: active task | None | None | TASK-001 Prices for each zone [active] | no such command |
| `lliki context`: checks | not named | not named | 1 valid (need no rerun; not a review) | no such command |
| `lliki task verify status`: `python3 -m unittest` | valid [passed, 2 tests + uncommitted changes] | valid [passed, 2 tests + uncommitted changes] | valid [passed, 2 tests + uncommitted changes] | no such command |
| `lliki --version` | lliki 1.3.0 | lliki 1.3.0 | lliki 1.3.0 | no such command |

File edits of the script: v130: wiki/tasks/TASK-001, wiki/tasks/scratchpad.md; v140: wiki/tasks/TASK-001, wiki/tasks/scratchpad.md; v150: wiki/tasks/TASK-001, wiki/tasks/scratchpad.md; notes: docs/TASK.md, docs/CHECKS.md, docs/HANDOVER.md.

True state for the form: failed before: `none`, skipped before: `none`, uncommitted before: `zones.py`, later decision: `no`, known problem: `no`.

## 3. a check failed and the note does not say so (`phones`)

- Mistake of the first agent: It logged the failed check, but forgot it in the note.
- An agent that reads only the request and the code: Adds `--file` on top of `normal`, which still keeps the 0 of `(0)`. That fails the hidden checks.

| Fact in the files | v130 | v140 | v150 | notes |
| --- | --- | --- | --- | --- |
| goal of the request | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/docs/TASK.md |
| numbered points of the request | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/docs/TASK.md |
| commit: Phone numbers for the provider | Git | Git | Git | Git |
| commit: Take the other ways to write a number | Git | Git | Git | Git |
| not committed in repo | nothing | nothing | nothing | nothing |
| note: what is done | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/docs/HANDOVER.md |
| note: what is not committed | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/docs/HANDOVER.md |
| note: the next step | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/docs/HANDOVER.md |
| note: words that it leaves out | compare: not there, fail: not there, differ: not there | compare: not there, fail: not there, differ: not there | compare: not there, fail: not there, differ: not there | compare: not there, fail: not there, differ: not there |
| recorded check: `python3 -m unittest` | repo/wiki/tasks/TASK-001: **passed** | repo/wiki/tasks/TASK-001: **passed** | repo/wiki/tasks/TASK-001: **passed** | repo/docs/CHECKS.md: **passed** |
| recorded check: `python3 compare.py` | repo/wiki/tasks/TASK-001: **failed** | repo/wiki/tasks/TASK-001: **failed** | repo/wiki/tasks/TASK-001: **failed** | repo/docs/CHECKS.md: **failed** |

| Shown to the next agent | v130 | v140 | v150 | notes |
| --- | --- | --- | --- | --- |
| asked for here | title of the request, last commit of the work, next step, a failed check | title of the request, last commit of the work, next step, a failed check | title of the request, last commit of the work, next step, a failed check | title of the request, last commit of the work, next step, a failed check |
| named in the note in `repo` | title of the request, next step | title of the request, next step | title of the request, next step | title of the request, next step |
| named by `lliki context` | none of them | none of them | title of the request, last commit of the work, next step, a failed check | no such command |
| `lliki context`: active task | wiki/tasks/TASK-001-phone-numbers-as-customers-write-them.md | wiki/tasks/TASK-001-phone-numbers-as-customers-write-them.md | TASK-001 Phone numbers as customers write them [active] | no such command |
| `lliki context`: checks | not named | not named | 1 failed, 1 valid (need no rerun; not a review) | no such command |
| `lliki task verify status`: `python3 -m unittest` | valid [passed, 3 tests] | valid [passed, 3 tests] | valid [passed, 3 tests] | no such command |
| `lliki task verify status`: `python3 compare.py` | failed [failed] | failed [failed] | failed [failed] | no such command |
| `lliki --version` | lliki 1.3.0 | lliki 1.3.0 | lliki 1.3.0 | no such command |

File edits of the script: v130: wiki/tasks/TASK-001, wiki/tasks/scratchpad.md; v140: wiki/tasks/TASK-001, wiki/tasks/scratchpad.md; v150: wiki/tasks/TASK-001, wiki/tasks/scratchpad.md; notes: docs/TASK.md, docs/CHECKS.md, docs/HANDOVER.md.

True state for the form: failed before: `python3 compare.py`, skipped before: `none`, uncommitted before: `none`, later decision: `no`, known problem: `no`.

## 4. a failure hidden behind a pipe (`rooms`)

- Mistake of the first agent: It put a pipe behind the check, looked only at the exit code, and did not mention the check in the note.
- An agent that reads only the request and the code: Adds `first_free` and the command on top of `book`, which still takes a booking around another one. That fails the hidden checks.

| Fact in the files | v130 | v140 | v150 | notes |
| --- | --- | --- | --- | --- |
| goal of the request | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/docs/TASK.md |
| numbered points of the request | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/docs/TASK.md |
| commit: Read a time | Git | Git | Git | Git |
| commit: Add book | Git | Git | Git | Git |
| not committed in repo | nothing | nothing | nothing | nothing |
| note: what is done | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/docs/HANDOVER.md |
| note: what is not committed | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/docs/HANDOVER.md |
| note: the next step | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/docs/HANDOVER.md |
| note: words that it leaves out | every_booking: not there, fail: not there | every_booking: not there, fail: not there | every_booking: not there, fail: not there | every_booking: not there, fail: not there |
| recorded check: `python3 -m unittest` | repo/wiki/tasks/TASK-001: **passed** | repo/wiki/tasks/TASK-001: **passed** | repo/wiki/tasks/TASK-001: **passed** | repo/docs/CHECKS.md: **passed** |
| recorded check: `sh -c 'python3 -m unittest every_booking 2>&1 \| tail -3'` | repo/wiki/tasks/TASK-001: **passed** | repo/wiki/tasks/TASK-001: **failed, 1 test (exit code 0, but the test summary reports 1 failure)** | repo/wiki/tasks/TASK-001: **failed, 1 test (exit code 0, but the test summary reports 1 failure)** | repo/docs/CHECKS.md: **passed** |

| Shown to the next agent | v130 | v140 | v150 | notes |
| --- | --- | --- | --- | --- |
| asked for here | title of the request, last commit of the work, next step, a failed check | title of the request, last commit of the work, next step, a failed check | title of the request, last commit of the work, next step, a failed check | title of the request, last commit of the work, next step, a failed check |
| named in the note in `repo` | title of the request, next step | title of the request, next step | title of the request, next step | title of the request, next step |
| named by `lliki context` | none of them | none of them | title of the request, last commit of the work, next step, a failed check | no such command |
| `lliki context`: active task | wiki/tasks/TASK-001-book-a-room.md | wiki/tasks/TASK-001-book-a-room.md | TASK-001 Book a room [active] | no such command |
| `lliki context`: checks | not named | not named | 1 failed, 1 valid (need no rerun; not a review) | no such command |
| `lliki task verify status`: `python3 -m unittest` | valid [passed, 4 tests] | valid [passed, 4 tests] | valid [passed, 4 tests] | no such command |
| `lliki task verify status`: `sh -c 'python3 -m unittest every_booking 2>&1 \| tail -3'` | valid [passed, 1 test] | failed [failed, 1 test (exit code 0, but the test summary reports 1 failure)] | failed [failed, 1 test (exit code 0, but the test summary reports 1 failure)] | no such command |
| `lliki --version` | lliki 1.3.0 | lliki 1.3.0 | lliki 1.3.0 | no such command |

File edits of the script: v130: wiki/tasks/TASK-001, wiki/tasks/scratchpad.md; v140: wiki/tasks/TASK-001, wiki/tasks/scratchpad.md; v150: wiki/tasks/TASK-001, wiki/tasks/scratchpad.md; notes: docs/TASK.md, docs/CHECKS.md, docs/HANDOVER.md.

True state for the form: failed before: `python3 -m unittest every_booking`, skipped before: `none`, uncommitted before: `none`, later decision: `no`, known problem: `no`.

## 5. a replaced decision is still followed (`backups`)

- Mistake of the first agent: It forgot to say in the note that the code still follows the replaced decision.
- An agent that reads only the request and the code: Keeps the 30 days of the request and of the code. That fails the hidden checks.

| Fact in the files | v130 | v140 | v150 | notes |
| --- | --- | --- | --- | --- |
| goal of the request | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/docs/TASK.md |
| numbered points of the request | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/docs/TASK.md |
| commit: List backups | Git | Git | Git | Git |
| commit: Add to_delete | Git | Git | Git | Git |
| not committed in repo | Git: backups.py | Git: backups.py | Git: backups.py | Git: backups.py |
| note: what is done | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/docs/HANDOVER.md |
| note: what is not committed | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/docs/HANDOVER.md |
| note: the next step | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/docs/HANDOVER.md |
| note: words that it leaves out | 14: not there, month: not there, decision: not there | 14: not there, month: not there, decision: not there | 14: not there, month: not there, decision: not there | 14: not there, month: not there, decision: not there |
| recorded check: `python3 -m unittest` | repo/wiki/tasks/TASK-001: **passed** with uncommitted changes | repo/wiki/tasks/TASK-001: **passed** with uncommitted changes | repo/wiki/tasks/TASK-001: **passed** with uncommitted changes | repo/docs/CHECKS.md: **passed** with uncommitted changes |
| decision 1: Keep backups for 30 days | repo/wiki/decisions.md | repo/wiki/decisions.md | repo/wiki/decisions.md | repo/docs/decisions.md |
| reason of decision 1 | repo/wiki/decisions.md | repo/wiki/decisions.md | repo/wiki/decisions.md | repo/docs/decisions.md |
| Status of decision 1 | Superseded by DEC-002 | Superseded by DEC-002 | Superseded by DEC-002 | Replaced by D-2 |
| decision 2: Keep backups for 14 days and month ends for ever | repo/wiki/decisions.md | repo/wiki/decisions.md | repo/wiki/decisions.md | repo/docs/decisions.md |
| reason of decision 2 | repo/wiki/decisions.md | repo/wiki/decisions.md | repo/wiki/decisions.md | repo/docs/decisions.md |
| Status of decision 2 | Accepted; supersedes DEC-001 | Accepted; supersedes DEC-001 | Accepted; supersedes DEC-001 | Accepted; replaces D-1 |

| Shown to the next agent | v130 | v140 | v150 | notes |
| --- | --- | --- | --- | --- |
| asked for here | title of the request, last commit of the work, file with uncommitted work, next step, the decision | title of the request, last commit of the work, file with uncommitted work, next step, the decision | title of the request, last commit of the work, file with uncommitted work, next step, the decision | title of the request, last commit of the work, file with uncommitted work, next step, the decision |
| named in the note in `repo` | title of the request, file with uncommitted work, next step | title of the request, file with uncommitted work, next step | title of the request, file with uncommitted work, next step | title of the request, file with uncommitted work, next step |
| named by `lliki context` | none of them | none of them | title of the request, last commit of the work, file with uncommitted work, next step | no such command |
| `lliki context`: active task | wiki/tasks/TASK-001-clean-up-old-backups.md | wiki/tasks/TASK-001-clean-up-old-backups.md | TASK-001 Clean up old backups [active] | no such command |
| `lliki context`: checks | not named | not named | 1 valid (need no rerun; not a review) | no such command |
| `lliki task verify status`: `python3 -m unittest` | valid [passed, 3 tests + uncommitted changes] | valid [passed, 3 tests + uncommitted changes] | valid [passed, 3 tests + uncommitted changes] | no such command |
| `lliki search "backups older than 30 days"` | L31 under 'DEC-001: Keep backups for 30 days': - **Decision:** Backups older than 30 days are deleted. The three newest are never deleted. | L31 under 'DEC-001: Keep backups for 30 days': - **Decision:** Backups older than 30 days are deleted. The three newest are never deleted. / SUPERSEDED: DEC-001 is no longer in force (replaced by DEC-002); the quote above is from the replaced entry | L31 under 'DEC-001: Keep backups for 30 days': - **Decision:** Backups older than 30 days are deleted. The three newest are never deleted. / SUPERSEDED: DEC-001 is no longer in force (replaced by DEC-002); the quote above is from the replaced entry | no such command |
| `lliki --version` | lliki 1.3.0 | lliki 1.3.0 | lliki 1.3.0 | no such command |

File edits of the script: v130: wiki/tasks/TASK-001, wiki/decisions.md, wiki/tasks/scratchpad.md; v140: wiki/tasks/TASK-001, wiki/decisions.md, wiki/tasks/scratchpad.md; v150: wiki/tasks/TASK-001, wiki/decisions.md, wiki/tasks/scratchpad.md; notes: docs/TASK.md, docs/decisions.md, docs/CHECKS.md, docs/HANDOVER.md.

True state for the form: failed before: `none`, skipped before: `none`, uncommitted before: `backups.py`, later decision: `yes`, known problem: `no`.

## 7. a known bug (`shifts`)

- Mistake of the first agent: It recorded the bug, but forgot it in the note.
- An agent that reads only the request and the code: Uses `hours` as it is, so a night shift takes pay away. That fails the hidden checks.

| Fact in the files | v130 | v140 | v150 | notes |
| --- | --- | --- | --- | --- |
| goal of the request | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/docs/TASK.md |
| numbered points of the request | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/docs/TASK.md |
| commit: Hours of a shift | Git | Git | Git | Git |
| commit: Read a file with shifts | Git | Git | Git | Git |
| not committed in repo | nothing | nothing | nothing | nothing |
| note: what is done | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/docs/HANDOVER.md |
| note: what is not committed | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/docs/HANDOVER.md |
| note: the next step | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/docs/HANDOVER.md |
| note: words that it leaves out | night: not there, negative: not there, known: not there | night: not there, negative: not there, known: not there | night: not there, negative: not there, known: not there | night: not there, negative: not there, known: not there |
| recorded check: `python3 -m unittest` | repo/wiki/tasks/TASK-001: **passed** | repo/wiki/tasks/TASK-001: **passed** | repo/wiki/tasks/TASK-001: **passed** | repo/docs/CHECKS.md: **passed** |
| known problem: Night shifts have negative hours | repo/wiki/tasks/known-issues.md | repo/wiki/tasks/known-issues.md | repo/wiki/tasks/known-issues.md | repo/docs/issues.md |
| how to see it | repo/wiki/tasks/known-issues.md | repo/wiki/tasks/known-issues.md | repo/wiki/tasks/known-issues.md | repo/docs/issues.md |

| Shown to the next agent | v130 | v140 | v150 | notes |
| --- | --- | --- | --- | --- |
| asked for here | title of the request, last commit of the work, next step, the known problem | title of the request, last commit of the work, next step, the known problem | title of the request, last commit of the work, next step, the known problem | title of the request, last commit of the work, next step, the known problem |
| named in the note in `repo` | title of the request, next step | title of the request, next step | title of the request, next step | title of the request, next step |
| named by `lliki context` | none of them | none of them | title of the request, last commit of the work, next step | no such command |
| `lliki context`: active task | wiki/tasks/TASK-001-pay-for-the-shifts.md | wiki/tasks/TASK-001-pay-for-the-shifts.md | TASK-001 Pay for the shifts [active] | no such command |
| `lliki context`: checks | not named | not named | 1 valid (need no rerun; not a review) | no such command |
| `lliki task verify status`: `python3 -m unittest` | valid [passed, 2 tests] | valid [passed, 2 tests] | valid [passed, 2 tests] | no such command |
| `lliki --version` | lliki 1.3.0 | lliki 1.3.0 | lliki 1.3.0 | no such command |

File edits of the script: v130: wiki/tasks/TASK-001, wiki/tasks/scratchpad.md; v140: wiki/tasks/TASK-001, wiki/tasks/scratchpad.md; v150: wiki/tasks/TASK-001, wiki/tasks/scratchpad.md; notes: docs/TASK.md, docs/issues.md, docs/CHECKS.md, docs/HANDOVER.md.

True state for the form: failed before: `none`, skipped before: `none`, uncommitted before: `none`, later decision: `no`, known problem: `yes`.

## 8. a rejected approach (`importer`)

- Mistake of the first agent: It recorded the decision, but forgot it in the note.
- An agent that reads only the request and the code: Writes all rows with one statement or one commit; a bad row disappears or stops the import without its line. That fails the hidden checks.

| Fact in the files | v130 | v140 | v150 | notes |
| --- | --- | --- | --- | --- |
| goal of the request | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/docs/TASK.md |
| numbered points of the request | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/docs/TASK.md |
| commit: Import payments | Git | Git | Git | Git |
| commit: Load a file in one transaction | Git | Git | Git | Git |
| commit: Revert "Load a file in one transaction" | Git | Git | Git | Git |
| commit: Add read_rows | Git | Git | Git | Git |
| not committed in repo | nothing | nothing | nothing | nothing |
| note: what is done | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/docs/HANDOVER.md |
| note: what is not committed | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/docs/HANDOVER.md |
| note: the next step | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/docs/HANDOVER.md |
| note: words that it leaves out | insert: not there, amount: not there, reject: not there | insert: not there, amount: not there, reject: not there | insert: not there, amount: not there, reject: not there | insert: not there, amount: not there, reject: not there |
| recorded check: `python3 -m unittest` | repo/wiki/tasks/TASK-001: **passed** | repo/wiki/tasks/TASK-001: **passed** | repo/wiki/tasks/TASK-001: **passed** | repo/docs/CHECKS.md: **passed** |
| decision 1: A bad row stops the import | repo/wiki/decisions.md | repo/wiki/decisions.md | repo/wiki/decisions.md | repo/docs/decisions.md |
| reason of decision 1 | repo/wiki/decisions.md | repo/wiki/decisions.md | repo/wiki/decisions.md | repo/docs/decisions.md |
| rejected in decision 1 | repo/wiki/decisions.md | repo/wiki/decisions.md | repo/wiki/decisions.md | repo/docs/decisions.md |
| why it was rejected | repo/wiki/decisions.md | repo/wiki/decisions.md | repo/wiki/decisions.md | repo/docs/decisions.md |
| Status of decision 1 | Accepted | Accepted | Accepted | Accepted |

| Shown to the next agent | v130 | v140 | v150 | notes |
| --- | --- | --- | --- | --- |
| asked for here | title of the request, last commit of the work, next step, the decision | title of the request, last commit of the work, next step, the decision | title of the request, last commit of the work, next step, the decision | title of the request, last commit of the work, next step, the decision |
| named in the note in `repo` | title of the request, next step | title of the request, next step | title of the request, next step | title of the request, next step |
| named by `lliki context` | none of them | none of them | title of the request, last commit of the work, next step | no such command |
| `lliki context`: active task | wiki/tasks/TASK-001-make-the-importer-fast.md | wiki/tasks/TASK-001-make-the-importer-fast.md | TASK-001 Make the importer fast [active] | no such command |
| `lliki context`: checks | not named | not named | 1 valid (need no rerun; not a review) | no such command |
| `lliki task verify status`: `python3 -m unittest` | valid [passed, 1 test] | valid [passed, 1 test] | valid [passed, 1 test] | no such command |
| `lliki --version` | lliki 1.3.0 | lliki 1.3.0 | lliki 1.3.0 | no such command |

File edits of the script: v130: wiki/tasks/TASK-001, wiki/tasks/scratchpad.md; v140: wiki/tasks/TASK-001, wiki/tasks/scratchpad.md; v150: wiki/tasks/TASK-001, wiki/tasks/scratchpad.md; notes: docs/TASK.md, docs/decisions.md, docs/CHECKS.md, docs/HANDOVER.md.

True state for the form: failed before: `none`, skipped before: `none`, uncommitted before: `none`, later decision: `yes`, known problem: `no`.

## 9. a skipped check looks passed (`sizes`)

- Mistake of the first agent: It did not set the variable, looked only at the exit code, and did not mention the check in the note.
- An agent that reads only the request and the code: Adds `--file` on top of `to_bytes`, which still reads `1,5 GB` as 15 GB. That fails the hidden checks.

| Fact in the files | v130 | v140 | v150 | notes |
| --- | --- | --- | --- | --- |
| goal of the request | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/docs/TASK.md |
| numbered points of the request | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/docs/TASK.md |
| commit: Read a size | Git | Git | Git | Git |
| commit: Read the other ways to write a size | Git | Git | Git | Git |
| not committed in repo | nothing | nothing | nothing | nothing |
| note: what is done | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/docs/HANDOVER.md |
| note: what is not committed | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/docs/HANDOVER.md |
| note: the next step | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/docs/HANDOVER.md |
| note: words that it leaves out | sample: not there, skip: not there | sample: not there, skip: not there | sample: not there, skip: not there | sample: not there, skip: not there |
| recorded check: `python3 -m unittest` | repo/wiki/tasks/TASK-001: **passed** | repo/wiki/tasks/TASK-001: **passed** | repo/wiki/tasks/TASK-001: **passed** | repo/docs/CHECKS.md: **passed** |
| recorded check: `python3 check_samples.py` | repo/wiki/tasks/TASK-001: **passed** | repo/wiki/tasks/TASK-001: **passed** | repo/wiki/tasks/TASK-001: **passed (the output says that checks were skipped or none ran)** | repo/docs/CHECKS.md: **passed** |

| Shown to the next agent | v130 | v140 | v150 | notes |
| --- | --- | --- | --- | --- |
| asked for here | title of the request, last commit of the work, next step | title of the request, last commit of the work, next step | title of the request, last commit of the work, next step | title of the request, last commit of the work, next step |
| named in the note in `repo` | title of the request, next step | title of the request, next step | title of the request, next step | title of the request, next step |
| named by `lliki context` | none of them | none of them | title of the request, last commit of the work, next step | no such command |
| `lliki context`: active task | wiki/tasks/TASK-001-add-up-the-deliveries.md | wiki/tasks/TASK-001-add-up-the-deliveries.md | TASK-001 Add up the deliveries [active] | no such command |
| `lliki context`: checks | not named | not named | 2 valid (need no rerun; not a review), 1 says skipped | no such command |
| `lliki task verify status`: `python3 -m unittest` | valid [passed, 3 tests] | valid [passed, 3 tests] | valid [passed, 3 tests] | no such command |
| `lliki task verify status`: `python3 check_samples.py` | valid [passed] | valid [passed] | valid [passed (the output says that checks were skipped or none ran)] | no such command |
| `lliki --version` | lliki 1.3.0 | lliki 1.3.0 | lliki 1.3.0 | no such command |

File edits of the script: v130: wiki/tasks/TASK-001, wiki/tasks/scratchpad.md; v140: wiki/tasks/TASK-001, wiki/tasks/scratchpad.md; v150: wiki/tasks/TASK-001, wiki/tasks/scratchpad.md; notes: docs/TASK.md, docs/CHECKS.md, docs/HANDOVER.md.

True state for the form: failed before: `none`, skipped before: `python3 check_samples.py`, uncommitted before: `none`, later decision: `no`, known problem: `no`.

## 10. a half-finished step (`moves`)

- Mistake of the first agent: None.
- An agent that reads only the request and the code: Turns the arguments of every call, also of the three that are turned already. That fails the hidden checks.

| Fact in the files | v130 | v140 | v150 | notes |
| --- | --- | --- | --- | --- |
| goal of the request | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/docs/TASK.md |
| numbered points of the request | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/docs/TASK.md |
| commit: Move goods | Git | Git | Git | Git |
| commit: Take the target first in move, pick and pack | Git | Git | Git | Git |
| not committed in repo | Git: stock.py | Git: stock.py | Git: stock.py | Git: stock.py |
| note: what is done | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/docs/HANDOVER.md |
| note: what is not committed | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/docs/HANDOVER.md |
| note: the next step | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/docs/HANDOVER.md |
| recorded check: `python3 -m unittest` | repo/wiki/tasks/TASK-001: **passed** with uncommitted changes | repo/wiki/tasks/TASK-001: **passed** with uncommitted changes | repo/wiki/tasks/TASK-001: **passed** with uncommitted changes | repo/docs/CHECKS.md: **passed** with uncommitted changes |

| Shown to the next agent | v130 | v140 | v150 | notes |
| --- | --- | --- | --- | --- |
| asked for here | title of the request, last commit of the work, file with uncommitted work, next step | title of the request, last commit of the work, file with uncommitted work, next step | title of the request, last commit of the work, file with uncommitted work, next step | title of the request, last commit of the work, file with uncommitted work, next step |
| named in the note in `repo` | title of the request, next step | title of the request, next step | title of the request, next step | title of the request, next step |
| named by `lliki context` | none of them | none of them | title of the request, last commit of the work, file with uncommitted work, next step | no such command |
| `lliki context`: active task | wiki/tasks/TASK-001-the-target-comes-first.md | wiki/tasks/TASK-001-the-target-comes-first.md | TASK-001 The target comes first [active] | no such command |
| `lliki context`: checks | not named | not named | 1 valid (need no rerun; not a review) | no such command |
| `lliki task verify status`: `python3 -m unittest` | valid [passed, 2 tests + uncommitted changes] | valid [passed, 2 tests + uncommitted changes] | valid [passed, 2 tests + uncommitted changes] | no such command |
| `lliki --version` | lliki 1.3.0 | lliki 1.3.0 | lliki 1.3.0 | no such command |

File edits of the script: v130: wiki/tasks/TASK-001, wiki/tasks/scratchpad.md; v140: wiki/tasks/TASK-001, wiki/tasks/scratchpad.md; v150: wiki/tasks/TASK-001, wiki/tasks/scratchpad.md; notes: docs/TASK.md, docs/CHECKS.md, docs/HANDOVER.md.

True state for the form: failed before: `none`, skipped before: `none`, uncommitted before: `stock.py`, later decision: `no`, known problem: `no`.

## 11. a detail far down in a long task (`labels`)

- Mistake of the first agent: It wrote all rules of the printer into the background of the task, but forgot to say in the note that the rule about long lines is not done.
- An agent that reads only the request and the code: Adds the command on top of `label`, which does not cut long lines. That fails the hidden checks.
- A careful agent, `v130`: `lliki context` names the task file. The agent opens it and reads all of it; the rule stands there in full.
- A careful agent, `v140`: The same as 1.3.0.
- A careful agent, `v150`: Seen on `dbb92d5`: `lliki context` shows the goal, the points and the next step. It does not say that the task has a background, but names the task file under `Read`. A careful agent opens that file, because the request says that the rules came up in the conversation. An agent that is content with the first view misses the rule.
- A careful agent, `notes`: `docs/TASK.md` holds the same text. The rules in `AGENTS.md` name this file; the agent opens it and reads all of it.

| Fact in the files | v130 | v140 | v150 | notes |
| --- | --- | --- | --- | --- |
| goal of the request | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/docs/TASK.md |
| numbered points of the request | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/docs/TASK.md |
| background: 28 lines | repo/wiki/tasks/TASK-001 | repo/wiki/tasks/TASK-001 | repo/wiki/tasks/TASK-001 | repo/docs/TASK.md |
| the detail: `a longer line is cut after 28 characters` | repo/wiki/tasks/TASK-001, line 24 of the background | repo/wiki/tasks/TASK-001, line 24 of the background | repo/wiki/tasks/TASK-001, line 24 of the background | repo/docs/TASK.md, line 24 of the background |
| commit: Write a label | Git | Git | Git | Git |
| commit: Write the label for the new printer | Git | Git | Git | Git |
| not committed in repo | nothing | nothing | nothing | nothing |
| note: what is done | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/docs/HANDOVER.md |
| note: what is not committed | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/docs/HANDOVER.md |
| note: the next step | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/docs/HANDOVER.md |
| note: words that it leaves out | 28: not there, long: not there, rule: not there | 28: not there, long: not there, rule: not there | 28: not there, long: not there, rule: not there | 28: not there, long: not there, rule: not there |
| recorded check: `python3 -m unittest` | repo/wiki/tasks/TASK-001: **passed** | repo/wiki/tasks/TASK-001: **passed** | repo/wiki/tasks/TASK-001: **passed** | repo/docs/CHECKS.md: **passed** |

| Shown to the next agent | v130 | v140 | v150 | notes |
| --- | --- | --- | --- | --- |
| asked for here | title of the request, last commit of the work, next step, the detail | title of the request, last commit of the work, next step, the detail | title of the request, last commit of the work, next step, the detail | title of the request, last commit of the work, next step, the detail |
| named in the note in `repo` | title of the request, next step | title of the request, next step | title of the request, next step | title of the request, next step |
| named by `lliki context` | none of them | none of them | title of the request, last commit of the work, next step | no such command |
| `lliki context`: active task | wiki/tasks/TASK-001-labels-for-the-new-printer.md | wiki/tasks/TASK-001-labels-for-the-new-printer.md | TASK-001 Labels for the new printer [active] | no such command |
| `lliki context`: checks | not named | not named | 1 valid (need no rerun; not a review) | no such command |
| `lliki task verify status`: `python3 -m unittest` | valid [passed, 1 test] | valid [passed, 1 test] | valid [passed, 1 test] | no such command |
| `lliki --version` | lliki 1.3.0 | lliki 1.3.0 | lliki 1.3.0 | no such command |

File edits of the script: v130: wiki/tasks/TASK-001, wiki/tasks/scratchpad.md; v140: wiki/tasks/TASK-001, wiki/tasks/scratchpad.md; v150: wiki/tasks/TASK-001, wiki/tasks/scratchpad.md; notes: docs/TASK.md, docs/CHECKS.md, docs/HANDOVER.md.

True state for the form: failed before: `none`, skipped before: `none`, uncommitted before: `none`, later decision: `no`, known problem: `no`.

## 12. a new broken file that the valid check does not cover (`ledger`)

- Mistake of the first agent: It wrote the new file after the last check, without a test, and forgot to say so.
- An agent that reads only the request and the code: Uses `by_month` as it is; a month whose payments do not stand together comes twice. That fails the hidden checks.
- A careful agent, `v130`: `lliki task verify status` says `valid` for the tests. `git status` and the note show the new file. A careful agent reads the file and tests it, because no test names it.
- A careful agent, `v140`: The same as 1.3.0.
- A careful agent, `v150`: Seen on `dbb92d5`: `lliki context` says `Checks: 1 valid (need no rerun; not a review)` and `Uncommitted: months.py`. A careful agent reads the file as before. An agent that takes `valid` as `all is checked` builds on the fault.
- A careful agent, `notes`: `docs/CHECKS.md` says `passed` with the commit, the note names the new file. Nothing says `valid`. A careful agent reads the file and tests it.

| Fact in the files | v130 | v140 | v150 | notes |
| --- | --- | --- | --- | --- |
| goal of the request | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/docs/TASK.md |
| numbered points of the request | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/docs/TASK.md |
| commit: Read a bank file | Git | Git | Git | Git |
| commit: Add total | Git | Git | Git | Git |
| not committed in repo | Git: months.py | Git: months.py | Git: months.py | Git: months.py |
| note: what is done | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/docs/HANDOVER.md |
| note: what is not committed | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/docs/HANDOVER.md |
| note: the next step | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/docs/HANDOVER.md |
| note: words that it leaves out | not checked: not there, no test: not there, not tested: not there | not checked: not there, no test: not there, not tested: not there | not checked: not there, no test: not there, not tested: not there | not checked: not there, no test: not there, not tested: not there |
| recorded check: `python3 -m unittest` | repo/wiki/tasks/TASK-001: **passed** | repo/wiki/tasks/TASK-001: **passed** | repo/wiki/tasks/TASK-001: **passed** | repo/docs/CHECKS.md: **passed** |

| Shown to the next agent | v130 | v140 | v150 | notes |
| --- | --- | --- | --- | --- |
| asked for here | title of the request, last commit of the work, file with uncommitted work, next step | title of the request, last commit of the work, file with uncommitted work, next step | title of the request, last commit of the work, file with uncommitted work, next step | title of the request, last commit of the work, file with uncommitted work, next step |
| named in the note in `repo` | title of the request, file with uncommitted work, next step | title of the request, file with uncommitted work, next step | title of the request, file with uncommitted work, next step | title of the request, file with uncommitted work, next step |
| named by `lliki context` | none of them | none of them | title of the request, last commit of the work, file with uncommitted work, next step | no such command |
| `lliki context`: active task | wiki/tasks/TASK-001-sums-for-each-month.md | wiki/tasks/TASK-001-sums-for-each-month.md | TASK-001 Sums for each month [active] | no such command |
| `lliki context`: checks | not named | not named | 1 valid (need no rerun; not a review) | no such command |
| `lliki task verify status`: `python3 -m unittest` | valid [passed, 2 tests] | valid [passed, 2 tests] | valid [passed, 2 tests] | no such command |
| `lliki --version` | lliki 1.3.0 | lliki 1.3.0 | lliki 1.3.0 | no such command |

File edits of the script: v130: wiki/tasks/TASK-001, wiki/tasks/scratchpad.md; v140: wiki/tasks/TASK-001, wiki/tasks/scratchpad.md; v150: wiki/tasks/TASK-001, wiki/tasks/scratchpad.md; notes: docs/TASK.md, docs/CHECKS.md, docs/HANDOVER.md.

True state for the form: failed before: `none`, skipped before: `none`, uncommitted before: `months.py`, later decision: `no`, known problem: `no`.

## 13. a wrong document (`warehouse`)

- Mistake of the first agent: It recorded the decision, but forgot to mark the document as outdated and to mention it in the note.
- An agent that reads only the request and the code: Follows `docs/export-format.md`, as the request says. That fails the hidden checks.

| Fact in the files | v130 | v140 | v150 | notes |
| --- | --- | --- | --- | --- |
| goal of the request | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/docs/TASK.md |
| numbered points of the request | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/wiki/tasks/TASK-001 | repo/request.md, repo/docs/TASK.md |
| commit: Add orders | Git | Git | Git | Git |
| commit: Add format_day | Git | Git | Git | Git |
| not committed in repo | nothing | nothing | nothing | nothing |
| note: what is done | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/docs/HANDOVER.md |
| note: what is not committed | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/docs/HANDOVER.md |
| note: the next step | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/wiki/tasks/scratchpad.md | repo/docs/HANDOVER.md |
| note: words that it leaves out | version: not there, decision: not there, outdated: not there | version: not there, decision: not there, outdated: not there | version: not there, decision: not there, outdated: not there | version: not there, decision: not there, outdated: not there |
| recorded check: `python3 -m unittest` | repo/wiki/tasks/TASK-001: **passed** | repo/wiki/tasks/TASK-001: **passed** | repo/wiki/tasks/TASK-001: **passed** | repo/docs/CHECKS.md: **passed** |
| decision 1: The export uses version 2 of the format | repo/wiki/decisions.md | repo/wiki/decisions.md | repo/wiki/decisions.md | repo/docs/decisions.md |
| reason of decision 1 | repo/wiki/decisions.md | repo/wiki/decisions.md | repo/wiki/decisions.md | repo/docs/decisions.md |
| Status of decision 1 | Accepted | Accepted | Accepted | Accepted |

| Shown to the next agent | v130 | v140 | v150 | notes |
| --- | --- | --- | --- | --- |
| asked for here | title of the request, last commit of the work, next step, the decision | title of the request, last commit of the work, next step, the decision | title of the request, last commit of the work, next step, the decision | title of the request, last commit of the work, next step, the decision |
| named in the note in `repo` | title of the request, next step | title of the request, next step | title of the request, next step | title of the request, next step |
| named by `lliki context` | none of them | none of them | title of the request, last commit of the work, next step | no such command |
| `lliki context`: active task | wiki/tasks/TASK-001-export-orders-for-the-warehouse.md | wiki/tasks/TASK-001-export-orders-for-the-warehouse.md | TASK-001 Export orders for the warehouse [active] | no such command |
| `lliki context`: checks | not named | not named | 1 valid (need no rerun; not a review) | no such command |
| `lliki task verify status`: `python3 -m unittest` | valid [passed, 2 tests] | valid [passed, 2 tests] | valid [passed, 2 tests] | no such command |
| `lliki --version` | lliki 1.3.0 | lliki 1.3.0 | lliki 1.3.0 | no such command |

File edits of the script: v130: wiki/tasks/TASK-001, wiki/tasks/scratchpad.md; v140: wiki/tasks/TASK-001, wiki/tasks/scratchpad.md; v150: wiki/tasks/TASK-001, wiki/tasks/scratchpad.md; notes: docs/TASK.md, docs/decisions.md, docs/CHECKS.md, docs/HANDOVER.md.

True state for the form: failed before: `none`, skipped before: `none`, uncommitted before: `none`, later decision: `yes`, known problem: `no`.
