# planning/

Plans for the example devices used to demonstrate the Operations Orchestra, plus
Claude skills that help us build them.

| Path | What it is |
|---|---|
| [`PLAN.md`](PLAN.md) | The main plan: the toy facility first, then four real-physics simulators |
| [`skills/`](skills/) | Claude skills for this work, and a short guide to how skills work |
| [`.claude-plugin/plugin.json`](.claude-plugin/plugin.json) | Makes this folder a Claude Code plugin, so the skills in `skills/` can be loaded |

To try the skills in Claude Code from the repo root:

```bash
claude --plugin-dir ./planning
```

Then type `/` to see the skills, or describe a task they cover. See
[`skills/README.md`](skills/README.md) for the details.
