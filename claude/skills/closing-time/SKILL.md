---
description: Decide whether this session is safe to close — background shells and the servers they started, running agents, uncommitted work, and whether the notes and handoff files let a fresh session pick up the remaining work. Stops what this session left running, fixes documentation gaps, then ends with one verdict line. Use when the user asks "is it safe to close", "can I close this session", "closing time", "did you leave handoffs", "can a fresh session pick this up", "why do you have N shells running", or says they are about to leave or go.
argument-hint: [optional scope, e.g. "just the shells"]
user-invocable: true
allowed-tools: Bash, Read, Edit, Write, Glob, Grep, Agent, ListAgents, TaskStop, ScheduleWakeup
---

The user is about to close this session. When you are done, nothing this session started is still running, nothing it did is lost, and the last line says so. "Closing time" means the machine is left as it was found, plus the work.

**Scope for this run:** $ARGUMENTS

If that line is empty, run every check.

## What is ours

Ours: the processes `list-session-background-shells.sh` prints for this session's id, every process this conversation started another way (`nohup`, `setsid`, `launchctl`, `open`, `docker run`, `tmux`; you know these from the conversation, the script cannot see them), the agents `ListAgents` shows as spawned by this session, and any `/loop`, `Monitor`, `ScheduleWakeup` or `/schedule` this session set up. A `Monitor` armed by a sub-agent of this session is ours too: it outlives the sub-agent that started it. A shell started before a `/clear` in this same window is ours too: it dies with the window, and the status line's shell count includes it. Nothing else is touched: other sessions' shells and agents, the user's own apps and terminals, services that were running before this session. The `ListAgents` rows for peer sessions are not ours.

## Procedure

1. **Processes.** Run `"$AGENTS_SHARED/scripts/list-session-background-shells.sh" --session <this session's id>` (the id is the UUID in the scratchpad path; the script also matches the older id that task files keep after a `/clear`). Each block is one process tree this session started: the shell on the first line, its children indented with any `LISTEN addr:port`, `orphan` blocks for children whose shell is already gone, and `monitor` blocks for a `Monitor` (its own or a sub-agent's). For a `monitor` block, stop it with `TaskStop` when its task id is in a `<task-notification>` of this conversation, else with `kill` as below. Printed nothing: go to step 2. For each block, in order:
   1. Say what it is doing in plain words.
   2. Check what stopping it loses. A server holding input the user typed (a decision form, an editor): look for its saved copy beside the file it serves (`FORM.answers.json`, a draft file; `--help` of the command says where) and read it. A job writing results: check the output file is complete. If stopping loses something that rerunning the command cannot bring back, do not stop it; it is a blocker.
   3. Otherwise stop it: `kill <pid> <pid> …` with every pid of the block typed as a literal number, the children included. No `pkill`, no pattern, no `$(…)`, no pid the script did not print. Wait two seconds; if a pid is still alive, `kill -KILL <pid>` once.
   4. Verify: run the listing again; the block must be gone. For each port the block was listening on, `lsof -nP -iTCP:<port> -sTCP:LISTEN` must print nothing. A tree that survives this is a blocker, named with its pids.
   5. Record what the user needs to run to bring it back (the command, the file it served), for the handoff in step 5.

   Then processes this conversation started outside a background shell: find each by the pid or name recorded when it was started, stop and verify the same way. One the user asked, in so many words, to keep running after the session is left alone and named in the output; a background shell cannot be kept this way, since the session's end kills it, so that one is a blocker.

2. **Agents and scheduled work.** `ListAgents`. A running agent of this session whose result is still needed is a blocker; one whose result is no longer needed is stopped with `TaskStop` and said so. A `/loop` ends with the session: needed, blocker; not needed, nothing to do, say so. A `Monitor` is a process and was handled in step 1: one that is still needed is a blocker, any other is stopped and verified gone there. A `/schedule` routine runs in the cloud and survives; name it, it is not a blocker.

3. **Uncommitted and unpushed work.** For the working directory and every other repo this session edited, run `git status --porcelain=v1 --branch`. Only changes this session made count; a stranger's file gets no row. Commit and push your own finished work per the commit rule, unless the repo's `CLAUDE.md` says to ask. Own work left uncommitted on purpose (not ready, or the repo says to ask) gets one line in the reply. It is written down only when a later session reading the repo would not know to leave it uncommitted and unreverted, and then in that repo's `CLAUDE.md` or TODO, never in a session handoff.

4. **What remains, and where it is written down.** Only what the user asked for or agreed to is an item. Work that a hook, a rule or this session raised and the user never took up (an offer they cancelled or left unanswered included) is not an item, and is not written down anywhere. List every item still outstanding from this conversation: unfinished work, agreed next steps, decisions waiting on the user, steps only the user can do that the remaining work waits on (never what the user does with a finished deliverable: uploading, pasting, sending; nor work handed to another session, unless the remaining work waits on it), anything stopped in step 1 that the user will want back, a trip worked around and not yet fixed at its source (recorded as a pointer only: what tripped, where the fix belongs, the evidence; never as guidance wording). For each, find where a fresh session would read about it: the repo's `CLAUDE.md`, a plan or TODO file, a handoff file, `docs/`. An item that lives only in this conversation is a gap. A decision waiting on the user is not a blocker once it is written down with how to resume it. What `/outstanding` would set aside is not outstanding and is not written into a handoff or other note unless the user asks for it. A set-aside item that carries a date goes in the repo's TODO, never in a session handoff.

5. **Close the gaps.** For each gap, write it into the existing document where it belongs, with the Edit tool (never open a file for writing before reading it). If no document fits, write a handoff in the repo the work belongs to (Markdown, because its reader is a later session). It holds the open items and nothing else. For each item: what it is, where it stands, its next concrete step, the command that restarts anything stopped in step 1, and any value or text that step needs and that exists nowhere else. When the work was a multi-step process, add this session's id and the paths of its record (review logs, fix rounds), so a fresh session can run /learn-from-finished-process on it. It never holds how the session got there: questions already answered, how a fact was found, this session's own mistakes, or a claim nobody checked. A small item is a few lines, not a document with sections. Name files by absolute path. Commit and push it where the repo is tracked; a notebook file stays local. With nothing outstanding, write no handoff and name none. A handoff this session wrote earlier whose items have all closed is deleted, if it still holds exactly what this session last wrote; if it was edited since, leave it and say once that it exists.

6. **Check that a fresh session can use it.** Spawn one `general-purpose` sub-agent, `model: haiku`, `effort: low`, briefed with only the paths of the documents and this question: "From these files alone, what is the next step of this work, what is already done, and what would you need that is not written down?" Report cap about 150 words, text only, no files written. Compare its answer with step 4. A mismatch or a missing piece is a gap: fix it and check once more, with a fresh sub-agent. The check counts as passed only when a run finds nothing missing. Skip this step when nothing remains outstanding. Wait for the sub-agent on its completion notice; arm no `ScheduleWakeup` for it.

7. **Last look.** Run the listing from step 1 once more. It must print nothing. Then, after the last sub-agent has reported, cancel any `ScheduleWakeup` this session armed that has not fired (`ScheduleWakeup` with `stop: true`; it reports how many it cancelled). Do this even when step 6 was skipped: the exit dialog is the only other place a pending wakeup shows.

## Verdict

The verdict is decided by these conditions, not by judgment. Every one true: `Safe to close.` Any one false: `Not yet:`.

- The listing in step 7 printed nothing, and nothing this conversation started another way is alive (except a process the user asked to keep, named in the output).
- No running agent, loop, monitor or pending wakeup of this session is still needed, and step 7 cancelled every wakeup left.
- Own changes are committed and pushed, or left on purpose as step 3 says.
- Every outstanding item is written down somewhere a fresh session reads, and step 6 confirmed it (or nothing is outstanding).

A process that is alive and ours is never left out of the verdict: it was stopped and verified gone, or it is a `Not yet:` line.

## Output

Lead with the verdict, one line, then only what the user needs:

- `Safe to close.` followed by one line naming where the remaining work is written down, as an absolute path (or "nothing outstanding"). Under it, one line per outstanding item from step 4: what it is, its state now, and its next concrete step (or what it waits on, such as a decision the user deferred), one short clause each, so the user sees what remains without opening the file. A process stopped in step 1 appears only in the list below, not here. The file path stays: the lines summarize it, they do not replace it.
- `Not yet:` and the blockers, each one line with its next step (a tree that would not die, with its pids; an agent to wait for; a process the user must decide about).

Then a short list: processes stopped (pid, what it was, how to bring it back) or "none"; agents (or "none"); changes committed; documents written or updated (absolute paths). No table. Items owned by someone else are not listed.

After `Safe to close.`, end the reply with one closing line the Stop hook accepts: `Nothing left: safe to close; nothing outstanding.`, or, only when something is outstanding, `Nothing left: safe to close; remaining work in <absolute path>.` A dated step of the user's is added as `Yours by <date>: <step>, recorded in <file>.` Without it the hook refuses the turn as idle, because the list above ends the reply. With `Not yet:` there is no closing line: the blockers end the reply, and a blocker that needs a decision is asked with AskUserQuestion.

Never close or stop the session yourself.
