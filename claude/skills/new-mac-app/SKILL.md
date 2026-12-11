---
description: Build a macOS app on the project-lifecycle pipeline — a Swift/AppKit app on the shared MacAppBase package that already builds, self-tests and reports — with the feature the user asked for, installed and open, then create its GitHub repo. Use when the user asks for a new Mac app, menu bar app, a GUI, a window, a button or a dashboard over a local tool, script or its data ("how do I get a GUI for this", "a button to run it", "show the results somewhere"), before proposing a local server page or any other form for it.
argument-hint: '[app name] [window|menu-bar|webview|local-page] [--menu-bar] [--login-agent] [icon]'
allowed-tools: Bash, Read, Write, Edit, AskUserQuestion, Skill
---

# New Mac App Skill

Scaffold a macOS app with `project-lifecycle init mac-app`, build the feature the user asked
for into it, install it and open it, then hand the directory to `/new-repo`. The templates live
in project-lifecycle (`project_lifecycle/init.py`); this skill asks what a person must decide and
runs the commands. Any agent can run the commands without this skill.

**Done is the app installed, open and doing what was asked**, never an empty scaffold with a
list of files to edit next. Size the work by that: the scaffold, build, self-test, signing,
install and icon are already done by `init`, so a GUI over a local tool costs the feature
alone.

## 0. New app, or a window in one that exists

Before asking anything else, run `project-lifecycle fleet` and read the installed apps. When an
existing app already covers the area (a session app, a phone app, a repo's own tool), the
request is a window or menu item added there, not a new app: say which app and why, and ask
with AskUserQuestion (add to that app first, recommended when it fits; new app second).

## Required inputs (ask if missing)

Ask with AskUserQuestion, in one call, only for what the user will see or type:

1. **App name** — what Spotlight, the menu bar and the window title show (`Memory Guard`).
   The directory name, the tool slug (`memory-guard`), the bundle id (`local.memory-guard`)
   and the product name (`MemoryGuard`) all derive from it; say so in the question, and offer
   `--tool` only if the user wants a different slug.
2. **Shape** — `window` (a windowed app the user opens and quits; no heartbeat), `menu-bar`
   (a menu bar item over a background job; heartbeat every five minutes), or `webview` (a
   window over a web page, local or remote, with `--url`: title-bar Back, Forward, Home and
   Reload, their menu keys, mouse side buttons and swipe come from MacAppStyle's `WebWindow`,
   never hand-written), or `local-page` (a window over a page bundled with the app, `web/index.html`,
   whose buttons run commands the app declares in `declaredCommands()` and stream their output
   back: the form for a GUI over a script; `--server` when the page needs a local server the app
   starts and waits for). `--menu-bar` adds a menu bar item with "Open <name>" and the
   heartbeat to a window, webview or local-page app. Recommend from what the user described.
3. **Keep it running from login?** — adds a login agent `install` manages. Recommend yes for a
   menu-bar app that watches something, no for a windowed tool.

4. **Icon** — an SF Symbol name and a colour (`#RRGGBB`) for the app's icon, which `init` draws with
   `make-icon`. The user sees it in the Dock and Launchpad, so offer two or three pairs that fit
   what the app does (and differ from the colours of the apps already in `/Applications/personal`),
   recommended first.

Do not ask about the repo here; `/new-repo` asks its own questions.

## Steps

1. **Directory**: the current directory if it is empty or has no `project-lifecycle.json`,
   `Package.swift`, `mac/main.swift` or `CLAUDE.md`; otherwise `mkdir` the slug under the
   current directory and `cd` into it. `init` refuses to overwrite and names what is in the
   way: stop and report, never delete.
2. **Scaffold**:

       project-lifecycle init mac-app --name "<App Name>" --shape <window|menu-bar|webview|local-page> [--menu-bar] [--server] [--url <https://…>] [--login-agent] [--tool <slug>] --icon-symbol <sf-symbol> --icon-color "#RRGGBB"

   Relay the files it wrote.
3. **Prove the scaffold**: `project-lifecycle test` must pass (it compiles the app against the
   shared package and runs the self-test). A failure is reported as is.
4. **Build the feature** the user asked for, in `mac/main.swift` and the files it grows. Every
   control gets a self-test check (the repo's `CLAUDE.md` says so); `project-lifecycle test`
   passes again after it. An app over a script in another repo runs that script and shows its
   output; the script stays the one source of truth for its own rules (limits, guards, state),
   which the app reads and shows, never copies.
5. **Look at it**: `project-lifecycle snapshot --json` renders the window offscreen (never on
   screen) at two sizes, light and dark, into `.build/snapshots/` and lists the PNGs; read each
   with the Read tool, as the visual-check rule requires. Fix what reads badly and render again.
   A menu-bar-only app has no window and no snapshot.
6. **Install and open**: `project-lifecycle install`, then open it for the user with
   `open-app-for-user /Applications/personal/<App Name>.app` (an app the user is meant to use, never
   `quiet-open` or a plain `open`). Check `project-lifecycle status` shows exactly one copy running, the new
   build.
7. **Repo**: invoke `/new-repo` with the Skill tool, passing the slug and a one-line
   description of what the app does. It handles identity, visibility, license and the push.
8. **Report**: what the app does, the directory (absolute path), that it is installed and
   open, and what the self-test and the render checked.

## What the scaffold already does

- One instance (`SingleInstance.replaceOlder`), the AppKit delegate pattern the other apps use
  (`@MainActor` delegate, Swift 5 mode, macOS 13).
- A `README.md`, and an offscreen snapshot behind `<SLUG>_SNAPSHOT` that the `snapshot` verb drives.
- A `local-page` app's bridge runs only the commands its Swift code declares (`BridgeCommand`,
  with typed parameters), never shell from the page; the page calls
  `bridge.run(name, params, {onStdout, onStderr})`, and the last JSON line a command prints comes
  back as `json`. Its `selfTestFailures()` checks every declared command.
- A self-test behind `<SLUG>_SELFTEST=1` that `project-lifecycle test` runs; every control the
  app grows must get a check there (the repo's `CLAUDE.md` says so).
- `Reporter.start(tool:)` to the receiver; a menu-bar app also heartbeats. Events for failures
  are the app author's job: short stable names, nothing routine, nothing personal.
- The icon at `assets/AppIcon.icns`, named in the manifest; `test` and `build` warn when an app has none, and a warning is a defect to fix before the repo step, not to report.
- Local-certificate signing (`Local Dev Signing` from `~/.config/project-lifecycle/config.json`),
  so permission grants survive rebuilds.

## Pitfalls

- **Keychain secrets**: a local certificate has no Team ID, so an item the app opens with `SecItem`
  calls asks for the login password after every rebuild. Write and read it through
  `/usr/bin/security` (the token on `security -i`'s stdin, never in arguments); any program running
  as the user can then read it the same way, so say that to the user.
- **Apple events to another app**: an app that drives another app (`osascript`, `NSAppleScript`,
  opening a terminal tab) needs `NSAppleEventsUsageDescription` under `mac_app.info_plist` in
  `project-lifecycle.json`. Without it macOS refuses with error -1743 and never shows its consent
  prompt. The self-test cannot see this: after `install`, read the key back from the app's
  `Contents/Info.plist`, and tell the user their first click brings up the prompt.
- **Never launch the app to check it**; the self-test and the offscreen render are the checks. A
  windowed app takes focus, and `quiet-open` cannot run one that quits when its window is
  hidden. Step 6 opens it once, finished, for the user to use.
- **The name is the user's**: never pick an app name, and never rename one to make the slug
  nicer; use `--tool` for that.
- **`init` on a non-empty directory**: it only refuses when one of its own files exists, so a
  directory with other sources is fine; a repo that already has `Package.swift` is a migration,
  not an init — see `docs/moving-a-mac-app-onto-project-lifecycle.md` in project-lifecycle.
