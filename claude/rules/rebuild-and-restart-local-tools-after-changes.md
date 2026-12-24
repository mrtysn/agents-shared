# Rebuild and restart local tools after changes

**A change to a tool the user runs is not finished until the running copy has it.** Test first, then run the
repo's own build, bundle or install step yourself, then get the new build running; never hand any of it to the
user, and never a hand-made copy, link or `launchctl` call.

- A background agent, or a menu bar app with no window: restart it through the repo's install path. A windowed app the user is
  iterating on now: `open-app-for-user <App.app>`, never `quiet-open` or a plain `open`. Any other windowed app:
  leave it running and say once "rebuilt; quit and reopen X".
- Check that exactly one copy runs, and that it is the new one.
- A repo that reserves restarting to the user wins: rebuild anyway, then say a restart is needed.

The reasons appear at a session's first install or bundle command.

Provenance: [docs/provenance/rebuild-and-restart-local-tools-after-changes.md](../../docs/provenance/rebuild-and-restart-local-tools-after-changes.md).
