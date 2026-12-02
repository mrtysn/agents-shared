# Designing an app's keys

**The owner learns keys in an app they drive for hours with the hands on the keyboard, and
ignores them everywhere else.** videowall's keys are used daily and were asked for one by one;
link-keeper's key map went unused ("I dont know any of the keybinds i havent used any yet",
Dec 2026). So design keys for the loop the app is used in, and show each key on its button,
where the hand already goes.

These conventions come from videowall (`keys.js`, the one table every mode reads) and the
owner's own requests there. Follow them in a new app, and keep a second app's keys from
contradicting the first's.

## Conventions

1. **W A S D move between items, in every mode.** The same key does the same thing in every
   mode; a key that means one thing in a mode and another outside it is the bug ("allow ASWD
   to navigate tiles also while not in cinema mode").
2. **Arrows act inside the current item, never between items**: seek and volume on a video,
   scroll on a page. No modifier for that ("ASWD always moves, arrow keys always seek instead of
   putting the seek behind a modifier").
3. **The number row jumps to a place inside the item**, 1 to 9 as 10% to 90%, as YouTube does.
4. **One bare letter per action, chosen by its word**: M mute, F enlarge, E promote, O only
   this one, U reopen what closed, G go to, V mixer, T theatre. No chords for daily actions.
5. **The same key undoes itself.** E promotes and unpromotes; O adds a tile to the set and
   drops it.
6. **Shift is the same letter, made wider**: Shift+E clears every promotion, Shift+U reopens
   many, Shift+O restores the mutes, Shift with a move key carries the item along (swap). Shift
   never names an unrelated action.
7. **A key that reaches outside the app takes Cmd where a stray press could land.** Reload hits
   a live site, so it is Cmd+R outside the focused mode and a bare R only inside it, where the
   hands are on purpose.
8. **Held keys repeat only for continuous adjustments** (move, seek, volume). A one-shot action
   fires once per press, so a held key cannot hammer a site.
9. **Every key has a mouse twin.** Double-click a tile is E; holding the mouse on a tile enlarges
   it as F does, and letting go restores it. The app works mouse-only.
10. **? brings the key list back; Esc backs out one level.**
11. **Feedback is a thin strip at the top or bottom, never a toast** ("I hate toasts in our
    app").
12. **One table is the only source.** The handler, the key list and every button's hint read
    it; two copies drift ("Two copies of this table drifted apart before").

## Before writing a key map

- Name the loop the app is driven in (judge a tile, triage a link) and give its most frequent
  step the strongest key that fits these conventions, not a chord.
- Check the owner's other apps for the same letter: a letter that means "enlarge" in one app
  should not mean "delete" in another.
- Propose the whole map as a table and get it approved before building it.

Provenance: Dec 2 2026, link-keeper. Asked why Open and remove sat behind ⇧4 and a menu, the
owner said they had used none of link-keeper's keys and asked for videowall's keybindings to
be read and the know-how kept "in a file somewhere relevant".
