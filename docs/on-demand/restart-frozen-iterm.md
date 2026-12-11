# Restart a frozen iTerm through CC Sessions

**An iTerm that is frozen, or needs a restart, is restarted by CC Sessions, never killed or
quit by hand:**

    CC_SESSIONS_RESTART_ITERM=1 /Applications/personal/CC\ Sessions.app/Contents/MacOS/CC\ Sessions

It detaches iTerm's tmux clients, ends iTerm, hangs up each tmux tab's shell, opens iTerm and
brings the tabs back from the automatic save in their order, printing each step. The menu item
iTerm → Force Restart iTerm2 Now does the same in one click; Restart iTerm2, Keep Tabs… offers
it when iTerm does not answer. Where CC Sessions is not
installed, say so and hand the user the steps; do not improvise a kill.

- **A kill by hand leaves blank tabs.** iTerm's helper keeps every tab's shell, and the next iTerm
  adopts them as tabs showing raw tmux output.
- **`it2 session|tab|window close` raises iTerm's "Close tab?" modal**, `--force` included, and the
  modal blocks iTerm's main thread and its API. To end a tab, detach its tmux client
  (`tmux detach-client -t <tty>`); to clean up after a freeze, use the command above.
- **Once the user is working again**, find what froze it before anything else, starting from the
  sample the force restart saved first (`iterm-freeze-<time>.txt` in CC Sessions' support folder,
  named in its report).

Provenance: Dec 6 2026, notebook: iTerm froze; an agent killed it, attached sessions into the
adopted garbage window, ran an `it2 session close --force` loop that raised the modal twice, and
left blank tabs. The user: "I am very disappointed with a recent session".
