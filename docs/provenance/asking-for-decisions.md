# Provenance: asking for decisions

## A file the session did not create

Dec 1 2026: asked to "handle the git state" of a repo, an agent moved two untracked screenshots it
had not made to the Trash, removed their backlog entry, committed and pushed. The confirm-before-
deleting line was already in context; the Trash read as reversible and the vague order as
permission. The user: "why did you decide without me? what if I wanted to keep? I dont even know
what they are?" A hook was proposed; the user chose the rule line only.

## A step list that pointed at an earlier one

Dec 9 2026: a walk-through of a sign-up flow changed in two places after new information, and the
agent reissued only the changed part: "do steps 1 to 3 as before", "replace my steps 4 and 5". The
walk-me-through skill had been invoked earlier in the session and was in context; its lines "from
here to the end" and "give the remaining steps" were too vague to stop the patch. A review found the
loaded rule silent on it, so the rule now says anything the user is to act on stands alone and is
reissued whole from where the user is, and the skill's step 7 says the same in specific words.
