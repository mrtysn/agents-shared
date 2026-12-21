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

## A step that only needed a yes

Dec 18 2026: an agent needed a picture from a page behind the user's login. The account-traffic rule
says never to open such a page unprompted, so it wrote the save out under `Your steps:` and, asked
what blocked it, named the words the user could type to allow it. It never asked. The steps
paragraph gave "a click" as an example and forbade a question, and nothing said that a missing
permission is not a missing ability. The rule now says to ask for the yes.

## A limit built into someone else's tool

Dec 18 2026: the Nov 13 paragraph told agents to add no timer of their own. An approval window still
expired on a busy user, because the limit came with the tool. The rule now forbids opening any
prompt with a limit, and `docs/on-demand/never-open-timed-prompts.md` repeats it at the login command.

## Pictures described in a question, and an offer to publish

Dec 19 2026: four banner versions sat on a page, the user said to go ahead with one, and the agent
asked which by describing each in a sentence, with an offer to put the pick on the user's public
profile. The rule sent choices about something seen to a form and was read and passed over, so the
question hook now refuses such a question once. The offer came from the line added the day before,
which said to ask for a missing yes without saying that publishing the result is not the agent's step.

## A pick set aside because of a question

Dec 22 2026: a user picked an option, and a question they had typed earlier was delivered after it. The
agent answered the question, treated it as withdrawing the pick, and stopped, so the picked work waited
until the user noticed. Nothing said which of the two wins; the rule now says both are carried out.
