# -*- coding: utf-8 -*-
"""Optional SessionStart hook: reminds Claude when to call the mvadvise skill. See README, "Making Claude use it"."""
import json

TEXT = """# Second opinion: the `mvadvise` skill
If this session has no built-in `advisor` tool, the `mvadvise` skill replaces it (Skill tool, name `mvadvise`).
Call it BEFORE substantive work: before you start writing, before you choose an approach or an interpretation, before you build on an assumption. Get oriented first (find and read the files); that is not substantive work yet. Writing, editing and stating a conclusion are.
Call it also when you are stuck, when you want to change the approach, and when you believe the task is done (save the result first).
On tasks longer than a few steps, call it at least once before choosing the approach and once before saying "done". Do not call it on short tasks where the next step follows from the output you just read."""

if __name__ == "__main__":
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "SessionStart", "additionalContext": TEXT},
                      "suppressOutput": True}))
