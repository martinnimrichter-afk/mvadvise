---
name: mvadvise
description: Use when the built-in advisor tool is not available and substantive work is about to start (writing code, a plan, a document, a config change), when stuck on recurring errors, when considering a change of approach, or before declaring a multi-step task done. Also on "/mvadvise", "MVADVISE", "ask the adviser", "second opinion".
---

# MVADVISE - a second opinion before the work and before "done"

A strong Claude model sees a condensed transcript of this session. Two models from Ollama Cloud see only your brief. You decide.

`MVADVISE_HOME` below is the folder with the cloned repository. In PowerShell write `$env:MVADVISE_HOME`. If the variable is not set, ask the user where it is.

## When
- **Before substantive work:** after orientation (files read, state known), but before you write anything or commit to an approach.
- **Before "done":** save the result first (file, commit), then ask. Attach the diff.
- **When stuck**, or when you want to change the approach.
- A task of a few steps where the next one follows from the output does not need it.

## Steps
1. Write the brief to a temporary file:
   ```
   # Task        what should exist and for whom
   # State       what is verified and how; what is only an assumption
   # Intent      what you want to do now
   # Questions   2-4 specific ones
   ```
   **Keep it general: roles instead of names, no customers, patients, contacts or passwords.** The brief goes to third
   parties. The guard in the script knows only patterns and the user's names file; it will not recognise other names.
2. Run it (allow a timeout of 330 s):
   ```
   python "$MVADVISE_HOME/mvadvise.py" --brief "<file>" [--attach "<change.diff>"]
   ```
   Attachments go to the Claude adviser only. For a routine question `--claude-only` is enough.
3. Read every answer in full. Decide on each point: holds / does not hold / verify. **Verify any claim about the user's
   system in the code or live before you change something because of it.** Agreement between models is not proof.
4. When the advice contradicts what you found, do not skip over it: ask once more with both facts.
5. Tell the user in one sentence what the consultation changed.

## When something fails
- `Claude (...) (DID NOT RUN)`, exit code 1: there was no consultation. Try once more, then go on and tell the user.
- `not sent, the brief contains: ...`: rewrite the brief in general terms and run it again. Do not work around the guard.
- An Ollama Cloud model failed or was too slow: the Claude adviser is enough, but do not read the silence as agreement.
