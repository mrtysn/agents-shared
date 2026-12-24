# Rebuild and restart: the steps in full

This adds to [rebuild and restart local tools after changes](../../claude/rules/rebuild-and-restart-local-tools-after-changes.md),
which is loaded already.

1. **Test first.** Run the repo's tests or its self-check before building. Never
   tell the user to relaunch something that has not been shown to start.
2. **Rebuild and install** through the repo's own entry point (`bundle.sh`,
   `install.sh`, `./<tool>.zsh --install`, `make install` — whatever its
   `CLAUDE.md` or README names). Not a hand-made copy, link, or `launchctl` call.
3. **Get the new build running, judged by what the tool is:**
   - **Background agent, daemon, or menu bar app with no window** — restart it
     through the repo's install path. It takes no focus.
   - **A windowed app the user is actively iterating on in this session** —
     restart it with `open-app-for-user <App.app>`, never `quiet-open`: quiet-open
     removes the Dock icon and keeps the window from ever coming forward, so the user
     cannot use it ([window focus](../../claude/rules/window-focus.md)). Never a plain `open` either: it
     hands the app this session's environment, which the app passes to all it starts.
   - **A windowed app the user is not iterating on** — leave it running and say
     once: "rebuilt; quit and reopen X".
4. **Check that exactly one copy is running, and it is the new one.** An instance
   opened by hand outside the launch agent survives a reinstall and keeps the old
   build alive beside the new one.
