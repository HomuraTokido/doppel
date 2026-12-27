# Using Doppel

## Setup help

**Setup asks for hook approval?** Open `codex`, use `/hooks` to enable and trust
both Doppel hooks, then `/quit`. Rerun `./doppel setup` in your terminal. You do
not need to send a message. Setup checks current trust through Codex's local
app-server, without opening a model session or granting trust itself.

**Already have an `AGENTS.override.md`?** Doppel refuses to replace it. If
another loader owns it, disable that loader first. If it contains your own
instructions, review where you want those instructions to live before moving
or changing it.

**Instructions missing?** Check that both hooks are enabled and trusted in
`/hooks`, and that `python3` (Windows: `py -3`) is available to Codex. Run the status command.
After updating the plugin, review any changed hooks and start a new session.

**Removed the plugin before disabling it?** Run `./doppel disable`. The script
does not need the plugin installed to restore normal loading. It removes only
its own unchanged override. If you edited the
override, review it yourself before removing anything.

## Commands

Here `./doppel` stands for `python3 plugins/doppel/scripts/doppel.py` from
the checkout. Use `py -3` instead of `python3` on Windows. TOML requires
Python 3.11+ or the `tomli` package on Python 3.9 and 3.10. The default
marketplace source is `HomuraTokido/doppel`. Use the local source option
below for unpublished changes.

```sh
./doppel setup
./doppel status
./doppel disable
./doppel uninstall
```

Setup registers the marketplace, installs the plugin, checks that both hooks
are enabled and trusted, and creates the loader override. It is safe to rerun.
During updates, setup pauses the loader until the new installation passes
these checks. Normal fallback loading stays available while approval is pending.
It never rewrites instruction files. Uninstall disables the loader before
removing the plugin. It leaves the marketplace registration available.

The script uses `CODEX_HOME`, or `~/.codex` when unset. Management commands
also accept `--home /path/to/test-home`. Status prints selected filenames,
the loader state, and the next setup step, not your instruction contents.

For an already installed plugin, `./doppel enable` checks trust and activates
without reinstalling. `./doppel setup --source /path/to/doppel` installs from
a local checkout. Set `DOPPEL_CODEX` to use a specific Codex executable.

## File selection

With `doppel.toml` in Codex home, `[core]` requires a nonempty include list.
Optional `[models."exact-model-id"]` sections append their files in order.
Quote dotted IDs. String entries stay relative to `AGENTS.d` in Codex home.
They reject absolute names, parent traversal and links resolving outside the directory.

Starting with 0.6, an explicit table names one trusted Markdown source by its
absolute local path. You can mix both forms in core and model lists.

```toml
[core]
include = [
    "local.md",
    { path = 'D:\rules\core.md', max_bytes = 18432 },
    { path = 'D:\rules\tools.md', strip_frontmatter = true },
]
```

Use native absolute paths (e.g. `/home/me/rules/core.md` on Linux). There is no
variable expansion or directory scan. Each SessionStart and SubagentStart reads
the selected working files anew, including uncommitted changes. Existing contexts
keep their previous instructions. Only use sources you trust as global instructions.
Source files must be nonempty UTF-8 Markdown without symlinks, Windows reparse
points or UNC paths. Optional `max_bytes` bounds the raw file (1–65536, default
65536). Optional `strip_frontmatter = true` removes a leading block delimited
by lines containing `---` and any blank lines immediately after it. A missing,
invalid or oversized source fails selection, with no fallback to a local copy.

The first occurrence of a resolved path wins. The config and each combined selection (including
blank line separators) have separate 64 KiB limits. Run `status` to validate
all selections before activation. A broken selection fails explicitly.

Without `doppel.toml`, Doppel maps `gpt-6-astra` to `AGENTS.astra.md`, `gpt-5.6-sol` to `AGENTS.sol.md`,
`gpt-5.6-luna` to `AGENTS.luna.md`, and `gpt-5.6-terra` to `AGENTS.terra.md`.
A missing variant falls back to `AGENTS.md`. Other models also use `AGENTS.md`.

An existing empty variant deliberately selects no global instruction content.
Files must be UTF-8 and at most 64 KiB. Unreadable or oversized files cause an
error rather than silently selecting the fallback.

Instructions load at agent startup, not on every turn. Start a new session
after changing models or editing files.

## Local daybook

Doppel 0.5+ accepts a top-level boolean `daybook` in `doppel.toml`. Set it to
`true` before the first table to opt in. Older versions reject this option.
The default is off, including when no TOML file exists.

On each `SessionStart`, Doppel reads the current `daybook.md` directly from
Codex home. It adds a separate block after all instruction files, including
for models with no specific profile. Entries are labeled as historical notes
and markup is escaped. The text becomes visible to the model in every project
using that home. Include only information appropriate for those sessions.
The `SubagentStart` hook never adds the daybook. A child can still inherit
prior conversation context from its parent.

Doppel never creates or updates this file. Missing or blank files add nothing.
Links, non-regular files, read errors, invalid UTF-8 or insufficient space
in the 64 KiB selection budget cause a warning and omit only the daybook.
`status` shows the configured path as `session_daybook`, without the contents.

## How it works and limits

Codex prefers global `AGENTS.override.md` over `AGENTS.md`. Doppel creates a
fixed override, then uses `SessionStart` and `SubagentStart` hooks to read the
selected files. Concurrent sessions never swap shared files on disk. Project
instructions continue to load normally.

Hooks inject developer context, not native AGENTS messages. Doppel tells the
model to defer to project instructions on conflicts, but this is not identical
to native instruction precedence. It does not guarantee model obedience.

The override remains if hooks stop running. In that state, Codex will not
automatically load your fallback. The override asks the agent to report the
problem, but cannot enforce a stop. Run `disable` to restore native loading.

Use fresh sessions and subagents without inherited history for separate model
instructions. Existing conversation history may contain another model's
instructions. Codex's internal system agents do not receive these startup
hooks and are not covered.

Windows setup looks for codex.exe on PATH or in the npm installation.
Set `DOPPEL_CODEX` to its absolute path for other layouts. Desktop and
remote executor setups are unverified.

Doppel's hooks make no network requests and collect no telemetry. Setup uses
the Codex CLI to download the plugin from GitHub. Your selected instructions
are included in normal Codex model requests.

## Codex references

- [Instruction discovery](https://learn.chatgpt.com/docs/agent-configuration/agents-md#how-codex-discovers-guidance)
- [Hooks and trust](https://learn.chatgpt.com/docs/hooks#review-and-trust-hooks)
- [Plugin installation](https://developers.openai.com/plugins/build/plugins#add-a-marketplace-from-the-cli)
