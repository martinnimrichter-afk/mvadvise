# MVADVISE — a second opinion for Claude Code

Before substantive work, and again before it says "done", Claude Code writes a short brief and asks advisers from different vendors what it has missed. Claude reads the answers, checks them against reality and decides.

It was written as a replacement for the advisor tool built into Claude Code, which [is deprecated and turns off on January 5, 2027](https://code.claude.com/docs/en/advisor) for subscriptions and Console accounts.

Sister projects: [mvur](https://github.com/martinnimrichter-afk/mvur) (several vendors *review* a diff, Claude judges) and [mvbs](https://github.com/martinnimrichter-afk/mvbs) (several vendors *brainstorm* on a blind brief, Claude moderates).

## Who sees what

| Adviser | Gets | Through |
|---|---|---|
| A strong Claude model (default `fable`) | condensed transcript of the session + attachments + brief | `claude -p`, no tools, your existing Claude Code login |
| Kimi and GLM (highest version on offer) | **the brief only** | Ollama Cloud API, your key |

- The transcript is condensed to 400,000 characters: the newer half in detail, the older part shortened. It follows compactions, so the adviser sees what Claude really has in context. Messages you type while Claude is working are included. System reminders and thinking are left out.
- Known key formats, bearer tokens and `password=…` values are replaced with `[REDACTED]` in the transcript and in attachments. It is pattern matching, not a guarantee.
- **Guard:** before the brief goes to Ollama Cloud it is checked for e-mail addresses, phone numbers, keys and passwords, plus your own names file and patterns. On a hit, or when the check itself cannot run, nothing is sent to Ollama Cloud and only the Claude adviser answers. It matches patterns, so it stops the common formats, not every possible one.
- The guard cannot know the names of your customers. The skill tells Claude to write the brief with roles instead of names; keep that rule.
- The log (`log.jsonl`) holds sizes and timings, never text.

## Requirements

- Python 3.10+, standard library only
- [Claude Code](https://code.claude.com/docs) on `PATH`, logged in, with access to the adviser model
- optional: an [Ollama Cloud](https://ollama.com) API key. Without it only the Claude adviser runs.

Developed and used on Windows. Nothing in it is Windows-specific by design, but other platforms are untested.

If `ANTHROPIC_API_KEY` is set in the environment, check which account `claude -p` bills before you use this often: every consultation sends a long transcript.

## Install

```
git clone https://github.com/martinnimrichter-afk/mvadvise
cd mvadvise
```

1. Set the environment variable `MVADVISE_HOME` to this folder.
2. Copy `skill/mvadvise/` to `~/.claude/skills/mvadvise/`.
3. For Ollama Cloud, set `OLLAMA_API_KEY`, or copy `config.example.json` to `config.json` and point `ollama.key_file` to a file that holds only the key. Keep that file outside the repository.
4. Recommended: create a names file (one name per line, `#` for comments) with people who must never appear in a brief, and set `guard.names_file` in `config.json`. Case, accents and word order do not matter.
5. Check it. This prints what the guard found and which models would be asked, and asks nobody:

```
python mvadvise.py --brief examples/brief.md --check
```

Restart Claude Code so that it picks up the skill.

## Use

In Claude Code: `/mvadvise`, or let Claude call it. By hand:

```
python mvadvise.py --brief brief.md                        # everyone
python mvadvise.py --brief brief.md --attach change.diff   # the diff goes to the Claude adviser only
python mvadvise.py --brief brief.md --claude-only          # skip Ollama Cloud
python mvadvise.py --show-history                          # what the Claude adviser would see; sends nothing
```

The session is found through `CLAUDE_CODE_SESSION_ID`, which Claude Code sets for the commands it runs. Outside a session, pass `--transcript <file.jsonl>`. Exit code 1 means the Claude adviser did not answer.

Answers come in the language of the brief. The Claude adviser may follow the `language` setting of your Claude Code instead: with it set to Czech, it answered an English brief in Czech.

The Claude adviser has 300 s, the others 150 s. They run in parallel; a slow or failed one is reported and never holds up the rest.

## Making Claude use it

A skill is only useful if Claude remembers to call it. In a small trial (one task, three runs each, a Czech version of the text) Claude called the skill on its own in 0 of 3 runs with a short rule in `CLAUDE.md`, 2 of 3 with a longer rule, and 3 of 3 with the longer text injected at session start. Three runs is an indication, not a measurement.

`hook/session_start.py` does the last one. To enable it, add this to `~/.claude/settings.json` with your own path:

```json
{"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "python \"C:/path/to/mvadvise/hook/session_start.py\""}]}]}}
```

## Configuration

`config.json` is optional and gitignored; it overrides only the values it names (see `config.example.json`).

| Key | Meaning |
|---|---|
| `advisor_model` | model for `claude --model`: an alias (`fable`, `opus`) or a full ID |
| `ollama.families` | one adviser per entry; the regex matches IDs from `GET /v1/models`, the first group is the version and the highest wins |
| `ollama.api_key_env`, `ollama.key_file` | where the key is; the environment variable wins |
| `guard.names_file` | names that must not leave; once set, a missing or empty file blocks Ollama Cloud |
| `guard.extra_patterns` | `{"label": "regex"}`, e.g. national ID or customer number formats |

## Tests

```
python -m pytest -q
```

No test touches the network, the `claude` binary or your configuration.

## License

MIT
