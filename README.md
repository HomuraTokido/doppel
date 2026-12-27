# Doppel

Load shared instructions first, then append Markdown files for the active
Codex model. This [MIT](LICENSE) fork of [approveplz/doppel](https://github.com/approveplz/doppel)
adds configurable profiles and Windows support.

## Configure

Put local chapters in `AGENTS.d` in your Codex home (`~/.codex` unless `CODEX_HOME` is set).
To keep a chapter in its original checkout, include an explicit table like
`{ path = 'D:\rules\core.md' }` instead of a relative string. Each startup reads
the current file. Only name files whose working copies you trust.
Save [doppel.toml](doppel.example.toml) in your Codex home. For example:

```toml
[core]
include = ["principles.md", "git.md"]

[models."gpt-6.3-astra"]
include = ["astra.md", "astra-6.3.md"]

[models."gpt-6.2-astra"]
include = ["astra.md", "astra-6.2.md"]
```

All five files in this example must exist before activation. Other models
receive just the two core files. With a config, Doppel replaces global
`AGENTS.md` loading. Include the rules you want to retain in the core.
Project instructions still load. Without a config, the original
[selection rules](docs/usage.md#file-selection) apply.

For a local daybook, add `daybook = true` **above** `[core]` in `doppel.toml`
after upgrading to Doppel 0.5 or later. At SessionStart the model receives
the contents of `$CODEX_HOME/daybook.md` as historical notes after the selected
instructions. This is off by default. [Daybook details](docs/usage.md#local-daybook)

## Run from this checkout

Use Codex CLI and Python 3.11+. In PowerShell on Windows:

```powershell
$script = ".\plugins\doppel\scripts\doppel.py"
py -3 $script status
py -3 $script setup --source "$PWD"
```

On macOS or Linux:

```sh
script=plugins/doppel/scripts/doppel.py
python3 "$script" status
python3 "$script" setup --source "$PWD"
```

If prompted, open Codex, approve both Doppel hooks in `/hooks`, quit and
repeat setup. Activation creates a fixed `AGENTS.override.md` and refuses
to overwrite another loader. Keep both hooks enabled. If they stop, run
`disable` to restore native loading.

Start a new session after changing files or switching models. Existing
conversation history cannot be cleared by a hook. Use fresh subagents
without inherited history for separate model instructions.

## Pause or remove

Run the same script with `disable` or `uninstall` and start a new session.
Your Markdown files and TOML configuration are preserved.

[Setup help and limitations](docs/usage.md) · [Contributing](CONTRIBUTING.md)
