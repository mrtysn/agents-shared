---
description: Continue a session that something outside the conversation cut off. Use when the laptop restarted or crashed, a usage limit reset, or a connection or reply dropped.
argument-hint: [what happened, e.g. laptop restarted]
user-invocable: true
disable-model-invocation: true
allowed-tools: Bash, Read, Glob, Grep, Edit, Write, Agent, SendMessage, Skill, AskUserQuestion, CronList, CronCreate
---

**What happened:** $ARGUMENTS

1. **Orchestrated run.** If a `.private/run-active` marker names this session
   (`session=${CLAUDE_SESSION_ID}`) and has no `closed=` line, run `/orchestrate-a-run resume` instead. A project run's marker is
   `~/.claude/run-markers/${CLAUDE_SESSION_ID}` (`project=<slug>`): run `/orchestrate-a-run resume <slug>`.
2. **Cause and time.** Take the cause from the line above. If empty, compare
   `sysctl -n kern.boottime` with the session's last entry before this prompt.
3. **What was in flight.** For unreported agents run:

       "$AGENTS_SHARED/scripts/session-pending-work.sh" --session ${CLAUDE_SESSION_ID} \
         --transcript "$(find "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/projects" -name ${CLAUDE_SESSION_ID}.jsonl)"

   Read the "killed" and "previous session ended" notices, and `git status` and
   `log` in each repo touched. Check timers, servers, apps, and the scratch files
   the conversation names (a reboot deletes them).
4. **Nothing in flight or lost:** say so in one line and end. No recap.
5. **Check before redoing.** A call with no recorded result may have taken effect.
   Never repeat a push, send or deploy without checking. Find out why a job that
   may have hung did not finish before rerunning it.
6. **Cut-off question.** A result reading "Tool call interrupted" means no answer:
   ask it again with its facts. A question the user rejected is not asked again.
7. **Bring back** only what the remaining work needs: this session's servers and
   timers, and installed apps that are not running. Resume agents by message.
8. **Continue.** Say in a few lines what was lost and what runs again, then carry
   on with the authorized work.
