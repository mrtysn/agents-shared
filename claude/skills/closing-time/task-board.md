# Task Board

The app reads its board fresh, so nothing in it is updated, restarted or clicked. Run its commands in `session_folder`,
each `board_program` with the arguments named, output to a file in the scratchpad.

1. Of the open items that belong to the work that folder tracks, each step of the user's and each wait on someone else
   has its line where that folder's instructions put it. Agent work and other repos' items get none.
2. Only if this session opened, pushed, edited, replied on or merged a PR: run `pr_state_arguments`, where the config
   has them. A failure is reported, never a blocker.
3. Run `board_arguments`. Search the to-do lines and the drafts in its output for words of each line written, never for
   a task ID alone, which always matches. One that is missing: fix its line, read the board once more, and report what
   is still missing.
