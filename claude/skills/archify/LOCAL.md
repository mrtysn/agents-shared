# Local override of upstream archify

`override.patch` changes `SKILL.md` only, in two fenced places: where diagrams are written
(`$DEV_ROOT/notebook/archify/`) and the *Depth and grouping* advice. The code is upstream's, so a normal
sync updates it.

Until 3.2 we also carried an object `detail` (summary, points, links) with its own viewer panel, and a
straight-link fix. Upstream has both since 3.5: `detail` is plain text there, and its router passes our
straight-link tests unpatched. A diagram saved with the object form needs its `detail` rewritten as text
before it can be rendered again.

`source.json` leaves out `modules/code-analysis/test/` and raises the sync's size limit: the
code-analysis module is most of the skill, and `draft`, `build` and `finalize` import it.
