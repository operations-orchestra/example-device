# Skills: a short guide

A **skill** is a folder of instructions that Claude loads only when it is relevant.
It is how we teach Claude a procedure once ("how we add a new facility") instead of
re-explaining it every session.

## Anatomy

```
skills/
  new-facility-adapter/
    SKILL.md            # required: frontmatter + instructions
    templates/          # optional: files the instructions point to
    scripts/            # optional: code Claude can run instead of rewriting it
```

`SKILL.md` starts with YAML frontmatter:

```markdown
---
name: new-facility-adapter
description: Scaffold a new example facility for the Operations Orchestra ... Use when ...
---

# Instructions in Markdown ...
```

- **`name`**: lowercase with hyphens; it matches the folder name.
- **`description`**: the most important line. Claude always sees every skill's
  name and description, and uses the description to decide whether to load the
  skill. Say **what** it does and **when** to use it, using words people actually
  type.
- **Body**: loaded only when the skill is used. Write it for a capable colleague who
  doesn't know our project. Give steps, conventions and pitfalls, and leave out what
  Claude already knows.
- **Extra files**: read only when the body points to them ("progressive
  disclosure"). Put long references and templates here to keep `SKILL.md` short.

## Where skills live and how they load

| Location | Scope |
|---|---|
| `~/.claude/skills/<name>/` | Personal, all your Claude Code projects |
| `<repo>/.claude/skills/<name>/` | Project: anyone who clones the repo |
| `<plugin>/skills/<name>/` | Bundled in a plugin; shows up as `plugin-name:skill-name` |

This `planning/` folder is a **plugin** (see `../.claude-plugin/plugin.json`), so its
skills load with:

```bash
claude --plugin-dir ./planning     # run from the example-device repo root
```

Use a skill by describing the task (Claude matches the description) or by naming it
directly with `/new-facility-adapter`. In the Claude desktop app (Cowork), skills
can be saved to your account so they load in every session. Ask Claude to propose
one, or upload the skill folder as a zip in the app's skills settings.

## Exercises

1. **Read and run** `new-facility-adapter/SKILL.md`. Ask Claude "start a new example
   facility for TEP" and check that it picks up the skill. If it doesn't, the
   description needs work.
2. **Write `inject-fault` yourself** from the idea in `PLAN.md` Sec. 11: frontmatter,
   then steps (physics hook → scenario entry → ground-truth record → unit test).
3. **Add a script.** Give `contract-check` a `scripts/check_out_dir.py` and have
   `SKILL.md` tell Claude to run it rather than inspecting files by hand.
4. **Tune triggering.** Write five requests that *should* load a skill and five that
   shouldn't, and adjust the description until they do. The `skill-creator` skill
   can run this as an eval.
