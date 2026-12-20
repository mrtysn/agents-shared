# Fix notes: look before diagnosing, write after fixing

Small problems with an app or with macOS that were solved once (which setting does it, where
that setting lives, a tool's quirk and its way around) are kept as fix notes, so the next
session does not work them out again. They live in the dev-env repo's `fixes/` folder, one
file per app (`iterm.md`, `firefox.md`, `macos.md`); dev-env sits beside this repo's checkout.

## Before diagnosing

Read the app's file there, and the private one (`fixes/check-fixes.py --private-home` in
dev-env prints that folder; where it exits 1, this machine has no private notes, and an entry
that belongs there is not written at all). A note marked `stated` was never confirmed: say so when you use it.
A note marked `none-exists` means no setting does this; do not search again unless the app's
version has moved on.

## After the fix

When this turn changed or located a setting and the user said it worked, or a read-back shows
the value, add the entry in the same turn. Do not wait to be asked, and do not offer it.

**Pull the notes repo before writing the entry** (`git -C <dev-env or the private repo> pull
--ff-only`). Every note is appended at the end of one file per app, so a checkout behind its
remote collides with another session's note at commit time.

    ## The symptom, as the user would search for it, at most 80 characters
    - App: iTerm2
    - Fix: Settings → Appearance → Tabs → "New tabs open at end of tab bar"
    - Key: com.googlecode.iterm2 AddNewTabAtEndOfTabs
    - Status: confirmed 2026-12-05, iTerm2 3.7.10

- **Status** is `confirmed` (the user said so, or you read the value back), `stated` (you said
  so, nobody checked) or `none-exists`, then today's date, then the app's version when known.
- **The menu path is the app's own wording**, read from the app, not remembered.
- **A value that should follow the user to another machine** also goes into dev-env's export
  (`app-settings/apps.json`, `macos/system-settings.json`, `iterm-settings.json`); the note
  says where to click, the export carries the value.
- **Run `fixes/check-fixes.py`.** dev-env is public: the check refuses addresses, host names,
  links, home paths, account names and any field it does not know. A refused entry is not
  reworded until it passes; it moves, as it is, to the private folder. The same goes for
  anything about a device, a sign-in, a server, another person, or a problem that is still
  open: private from the start. An address, an account name or a password is written in neither.
- Commit the note with the fix, in dev-env or in the private repo.

A fix that is a code change in a tool needs no note: the tool's repo holds it.
