---
name: new-facility-adapter
description: Scaffold a new example facility (toy facility or a wrapped simulator such as TORAX, Finesse/pygwinc, OpenModelica, or the Tennessee Eastman Process) that emits Operations Orchestra records under the shared facility contract. Use when starting a new facility, wrapping a new simulator, or asked to "add a device/facility" to example-device.
---

# New facility adapter

Every example facility follows the contract in `planning/PLAN.md` Sec. 3. Read that
section first; it is the source of truth if this skill and the plan disagree.

## Steps

1. **Confirm scope with the user:** the facility name (lowercase, used as the
   element-ID root), which simulator supplies the physics, and the first 3–5 fault
   types.
2. **Create the layout** under `example-device/<facility>/`:
   `facility.yaml`, `scenarios/`, `src/`, `tests/`, and a `README.md`. Never commit
   `out/`; add it to `.gitignore`.
3. **Write `facility.yaml`:**
   - an element tree with stable hierarchical IDs (`<facility>/<level1>/<level2>/...`)
   - every channel with units, its element, and which record family it feeds
     (`ms`, `qa`, `hw`, `hi`)
   - the time model: what plays the role of *run* and *segment* for this facility
4. **Map the physics to records.** For each record family, write down which
   simulator outputs feed it and what we must add ourselves. The usual gaps are
   diagnostics/noise, hardware alarms, and all HI records. Put this table in the
   facility README.
5. **Fault hooks.** For each fault, name the simulator parameter or input it
   changes, its observable effects in each record family, and how it is written to
   `ground_truth/incidents.yaml`. Keep `restoring_action` separate from
   `confirmed_fix`.
6. **Smoke scenario.** Add `scenarios/smoke.yaml` (one short run, one fault) and a
   test that runs it and checks: every record family is non-empty, every record
   carries an element ID and a UTC timestamp, and `ground_truth/` exists but is not
   referenced by any other output.
7. **Update `planning/PLAN.md`:** tick off what is done and add any new open questions.

## Conventions

- UTC ISO-8601 timestamps everywhere.
- Records keep their *native* style (irregular time series, free-text logs). Don't
  normalize them; that is the Orchestra's job.
- Logbook text uses invented personal names, so the anonymizer has work to do.
- Pin simulator versions in the facility's dependency file and record them in
  `out/<scenario>/manifest.yaml`.
- Check the simulator's license before redistributing its code or outputs.
