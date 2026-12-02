# Example Facilities for the Operations Orchestra — Plan

Status: draft v0.2 (2026-11-19). Owner: Sal.

## 1. Why we need example facilities

The Orchestra builds an Operations Record by linking heterogeneous records to a
detector element and a time. The CMS records can't be published, so to demonstrate
it, test it, and give other facilities a porting guide (proposal Sec. 5.1) we need
facilities whose records we generate ourselves and whose ground truth we know.

Each example facility must give us:

1. **Real physics underneath.** Faults should propagate the way they would in a
   real instrument (a cooling failure raises a temperature, which shifts a gain,
   which shows up in a data-quality plot), so the links are earned, not painted on.
2. **All four record families** from the proposal:
   - **Machine state (MS):** control-system time series
   - **Quality assurance (QA):** data-quality histograms, plots and per-interval
     certification
   - **Hardware monitoring (HW):** alarms, error counters, status messages
   - **Human interpretation (HI):** logbook entries, shift summaries, expert write-ups
3. **Injectable faults with sealed ground truth.** For every incident we know the
   affected element, the root cause, the action that restored running, and whether
   those are the same thing. This is the answer key for the benchmark and the RL
   replay environment (proposal Q1).
4. **Realistic mess.** Heterogeneous formats, irregular sampling, personal names in
   logbooks (for the anonymizer), recurring incidents weeks apart (the Fig. 2 story),
   and red herrings.

## 2. Strategy

1. **Phase 0 — ToyCal, a toy facility we write ourselves.** We own every line, so
   we can make every record type and fault exactly as we need. It defines the
   **facility contract** (Sec. 3) that every later facility follows.
2. **Phases 1–4 — wrap real open-source simulators** behind the same contract:
   TORAX (tokamak), a gravitational-wave interferometer (Finesse + pygwinc),
   OpenModelica (power/thermal plant) and the Tennessee Eastman Process (chemical
   plant). Each one tests whether the contract and the Orchestra really are
   independent of the hardware underneath.

Suggested order after Phase 0, by effort: **TEP → TORAX → GW interferometer →
OpenModelica.** TEP comes with labeled faults, so it is the quickest check that the
contract generalizes. To be decided: Sec. 10. Further candidates (muon detector,
MCGPU) are in Sec. 9.

## 3. The facility contract (shared by every facility)

Each facility is a package that, given a **scenario** (a season of operation plus a
fault schedule), writes a directory of records in their *native* formats plus a
sealed ground-truth file. The Orchestra's source adapters read those records; the
ground truth is used only for evaluation.

```
<facility>/
  facility.yaml          # element tree, channels, units, ID scheme, time model
  scenarios/<name>.yaml  # season length, run plan, fault schedule, crew settings
  src/                   # physics core + operations layer
  out/<scenario>/
    ms/                  # control-system time series (e.g. Parquet, deadband-archived)
    qa/                  # histograms (JSON/NPZ), plots (PNG), certification (CSV)
    hw/                  # alarm and status logs (syslog-style text)
    hi/                  # logbook (Markdown/JSON with author names), shift summaries
    config/              # versioned configuration snapshots (YAML)
    ground_truth/        # SEALED: incidents.yaml, never read by the Orchestra
```

**Element IDs.** Hierarchical and stable, e.g. `toycal/S2/RBX1/RM3/ch5`. Each
facility's `facility.yaml` is its "geometry", the equivalent of the CMS identifier
map.

**Time model.** Wall-clock UTC timestamps everywhere, plus a facility-specific
interval key that plays the role of the run and luminosity section: run/segment for
ToyCal, shot/time-slice for TORAX, lock-stretch for the interferometer, and so on.

**Ground-truth incident record** (one per incident):

```yaml
- id: INC-0007
  element: toycal/S2/RBX1
  start: 2027-03-04T02:13:00Z
  root_cause: coolant pump degradation (flow -40%)
  observable_effects: [RBX temp +6 K, SiPM gain -9%, QA mean-charge low in S2]
  restoring_action: HV raised by 0.3 V (masks the cause)
  confirmed_fix: pump replaced, 2027-03-06
  recurrence_of: INC-0002
  certification_impact: segments 1200-1460 marked BAD for S2
```

Keeping "restoring action" apart from "confirmed fix" mirrors the proposal's label
types.

## 4. Phase 0 — ToyCal (toy SiPM tile calorimeter)

ToyCal is a small calorimeter read out by silicon photomultipliers (SiPMs). We chose
it because it is HCAL-like (the HCAL pilot is the first CMS target), it involves
coupled thermal, electrical and optical physics, and it is simple enough to write
ourselves.

### 4.1 Elements

1 facility → 4 sectors → 2 readout boxes (RBX) per sector → 4 readout modules (RM)
per RBX → 8 channels per RM. That is **256 channels**, plus shared infrastructure:
one cooling loop per sector, one HV supply per RM, and one LV supply per RBX.

### 4.2 Physics models (simple, but physically correct in form)

| Subsystem | Model | Fault hooks |
|---|---|---|
| Cooling | Lumped thermal model per RBX: `C dT/dt = P_elec − UA(flow)·(T − T_coolant)` | pump degradation, chiller setpoint error, blocked line |
| SiPM gain | `G ∝ V_bias − V_bd(T)` with `V_bd(T) = V_bd0 + k_T (T − T0)`, `k_T` ~ tens of mV/K | temperature excursion, wrong bias in config |
| Dark rate / noise | Dark rate rising with temperature and overvoltage; pedestal width follows | hot channel, light leak |
| Light yield | Poisson photoelectrons from a source/beam; slow exponential loss with integrated dose | radiation ageing (slow drift) |
| HV supply | Regulated output with ripple; current = leakage + photocurrent; trips on overcurrent | trip, ramp failure, channel stuck |
| LV / readout | Pedestal + digitization; link errors; RBX communication loss | dead link, firmware hang, bit errors |

The parameters only need to be plausible, not tuned to a real device. Each model
gets a unit test that checks its sign and scale (for example, warmer means lower gain).

### 4.3 Operations layer

- **Run control:** runs of a few hours, split into segments (~1 min) as our
  luminosity-section analogue. Has states such as configure, run, pause and error.
- **Control-system archiver:** samples at roughly 1 Hz but archives only on change
  beyond a deadband, like real control-system archives (irregular series).
- **Data-quality monitoring:** per-segment occupancy maps, mean charge, pedestal
  mean/RMS and dead/hot flags, giving JSON histograms and PNG plots. An automatic
  check proposes a certification, and the shift crew confirms or overrides it.
- **Hardware monitoring:** alarm messages with severity, error counters and
  heartbeat gaps.
- **Shift-crew simulator:** an agent with partial knowledge. It notices alarms after
  a delay, writes logbook entries (with invented personal names and the occasional
  wrong guess), follows a playbook (power-cycle, raise HV, call the expert) and
  hands over between shifts. Text is template-based first, with optional LLM-written
  text conditioned only on what the crew could see.
- **Expert simulator:** sometimes writes a later explanation that names the
  confirmed cause. Some incidents are left unresolved on purpose.

### 4.4 Fault catalogue (first pass)

1. Coolant pump degradation, so temperature rises and gain drops (crew "fixes" it by raising HV)
2. HV supply trip on one readout module, so 8 channels go dead
3. RBX communication loss (fixed by a power-cycle; the root cause is a firmware bug, and it recurs)
4. Wrong calibration constants pushed in a config change, visible only in the QA records
5. Hot channel from a light leak
6. Slow radiation ageing, a drift with no discrete incident
7. Red herring: a harmless alarm that shows up at the same time as a real fault

### 4.5 Milestones

| | Deliverable |
|---|---|
| M0 | `facility.yaml`, scenario schema, ground-truth schema (the contract) |
| M1 | Physics core with unit tests; a single run with no faults gives sensible MS and QA records |
| M2 | Fault injection for catalogue items 1–4; ground truth written |
| M3 | Hardware monitoring and certification; a first 2-week scenario |
| M4 | Shift and expert simulators writing HI records; an 8-week scenario with recurrence |
| M5 | Handed to the aggregator/anonymizer teams; feedback folded back into the contract |

## 5. Phase 1 — Tennessee Eastman Process (pyTEP)

- **Physics core:** the 1993 Downs & Vogel chemical-plant model. pyTEP gives
  interactive Python control. It has 41 measured variables, 12 manipulated
  variables and about 20 built-in disturbance (fault) types.
- **Elements:** reactor, condenser, separator, stripper, compressor, feeds and valves.
- **MS:** measured and manipulated variables. **QA:** product quality and composition
  analyzers (sampled with a delay), and a daily "batch certification".
  **HW:** valve/compressor status and alarms we add.
- **Faults:** the built-in disturbances (step, random variation, sticking valve),
  mapped onto our incident schema.
- **What we add:** the operations layer from ToyCal (run plan, crew, logbook),
  element mapping, and our extra fault types such as a sensor bias that is a cause,
  not just a symptom.
- **Value:** labeled faults out of the box. It is the benchmark most familiar to the
  fault-diagnosis community.

## 6. Phase 2 — TORAX (tokamak transport)

- **Physics core:** Google DeepMind's TORAX, a JAX simulator of 1D core transport
  (temperature, density and current profiles) that is fast and differentiable.
- **Elements:** heating systems (for example NBI and ECRH sources), gas fuelling,
  coil and plasma-current control, and the diagnostics we define (Thomson,
  interferometer, magnetics).
- **Time model:** a shot is the run; time slices within a shot are the segments.
- **MS:** actuator demands and readbacks. **QA:** per-shot profile reconstructions
  and an "is this shot usable for physics?" certification. **HW:** heating-system
  faults and gyrotron trips we add.
- **Faults:** heating-power dropout, impurity influx (rising Z_eff), density-control
  error, a diagnostic calibration offset (a QA-only fault).
- **What we add:** a diagnostic layer (TORAX output → synthetic measurements with
  noise and calibration), the actuator hardware layer, and shot scheduling.
- **Caveat:** TORAX does not model disruptions or MHD. Treat disruptions as
  hardware-level events we inject, or leave them out of scope.

## 7. Phase 3 — Gravitational-wave interferometer (Finesse 3 + pygwinc)

- **Physics core:** Finesse 3 for the interferometer optics (power build-up, error
  signals versus mirror positions and alignment); pygwinc for the noise budget and
  the binary-neutron-star range.
- **Elements:** laser, input mode cleaner, test masses, beam splitter, signal
  recycling, photodiodes, seismic isolation stages.
- **Time model:** stretches of lock and observing segments.
- **MS:** mirror alignment and position signals, laser power, seismic levels.
  **QA:** sensitivity range over time, glitch rates, data-quality flags.
  **HW:** lock-loss and actuator saturation logs.
- **Faults:** alignment drift, laser power loss, scattered light (glitches during
  high ground motion), a mis-set loop gain from a config change, earthquake lock loss.
- **What we add:** a quasi-static time loop (drive the Finesse parameters with
  seismic and drift time series, solve each step) and a simple lock-state machine.
- **Caveat:** Finesse works in the frequency domain, so lock acquisition dynamics
  are approximated, not simulated.

## 8. Phase 4 — OpenModelica (thermal/power plant)

- **Physics core:** Modelica models, for example ThermoPower or the Modelica
  Standard Library fluid and thermal components, exported as FMUs and stepped from
  Python with `fmpy` or OMPython.
- **Elements:** pumps, valves, heat exchangers, boiler/turbine and the loops between them.
- **MS:** pressures, temperatures, flows, valve positions. **QA:** efficiency and
  output-quality KPIs per shift. **HW:** pump vibration and motor-current alarms.
- **Faults:** pump wear, heat-exchanger fouling, a stuck valve, a sensor drift.
- **What we add:** fault parameters exposed as FMU inputs, and the operations layer.
- **Bonus:** this could later replace the hand-written cooling loop in ToyCal.

## 9. Additional candidates

### 9.1 Cosmic-ray muon detector (Geant4)

- **Source:** the student project "Simulation of a Cosmic Ray Muon Detector" (C. Perez
  et al., advisor D. Joffe). [Slides](https://docs.google.com/presentation/d/1Phr1iDHMJk5FbGYETi1i-rowEuUuKo3ddBKcgcU_ERQ/edit?usp=sharing)
- **Physics core:** Geant4. It models a parallel-plate ionization detector: two copper
  plates 3 cm x 3 cm with a 10 mm air gap and a 1800 V/m field. An alpha source
  (Am-241, 5.5 MeV) is used for calibration, with energy deposited per plate scored
  to text files. The predicted current is a few pA.
- **Why include it:** it is the only candidate with **matching real hardware**, since
  the group built detectors and measured alpha-source currents. Simulated and
  measured records could be compared. It is also the closest to ToyCal and to CMS
  (Geant4).
- **Elements:** detector units in an array (the slides propose muography arrays),
  plates, HV supply, electrometer/amplifier.
- **MS:** HV, plate current, temperature, humidity and pressure (gas gain and
  muon rate depend on them). **QA:** rate and current-spectrum histograms per
  interval; a calibration run with the alpha source. **HW:** amplifier saturation,
  HV trips.
- **Faults:** HV drift, humidity-driven leakage current, a dead amplifier channel,
  source misplacement during calibration, a barometric rate change (a red herring).
- **What we add:** readout electronics (on the slides' future-work list), a cosmic
  muon generator (for example CRY or EcoMug, to evaluate), and the operations layer.
- **Caveat:** full Geant4 is slow. Precompute response tables and sample them in the
  operations loop.
- **Next step:** contact the group about sharing the Geant4 code and measured data.

### 9.2 MCGPU (medical x-ray imaging)

- **Source:** [github.com/DIDSR/MCGPU](https://github.com/DIDSR/MCGPU), from the FDA
  (CDRH/OSEL/DIDSR). Public domain.
- **Physics core:** GPU Monte Carlo x-ray transport (PENELOPE 2006 interaction models)
  through voxelized phantoms, for projection radiography and cone-beam CT. Outputs are
  raw float images split into primary, Compton, Rayleigh and multiple scatter, plus
  dose tallies.
- **Why include it:** it extends the porting story to medical instruments, which are
  regulated, safety-critical and have routine QA (constancy tests) that maps well to
  our QA records.
- **Elements:** x-ray tube, filtration, detector panel (tiles and pixels), gantry,
  phantom/QA object.
- **MS:** tube kVp and mA, tube temperature, detector temperature. **QA:**
  daily-phantom image-quality metrics (uniformity, noise, contrast, MTF) and dose.
  **HW:** tube arcing, detector tile errors.
- **Faults:** tube ageing (spectrum hardening and lower output), a dead or
  miscalibrated detector tile, a gain map not updated after a config change, gantry
  misalignment.
- **What we add:** spectrum and detector-response perturbations as fault hooks, the
  phantom-QA analysis, and the operations layer.
- **Caveats:** it needs an NVIDIA GPU (there is a slower CPU build). Version 1.3 dates
  from 2012 and has build problems with current CUDA; the README points to
  VICTRE_MCGPU for fixes. Electron transport isn't simulated, so dose is approximate.

### 9.3 Related work, not a facility: SRE-1 (ResolveAI)

- **Source:** [SRE-1 paper](https://resolve.ai/labs/sre-1/paper). A 27B model
  trained with RL on "production-reliability environments" to investigate
  software incidents. The company reports that RL raised the pass rate on 49 hard
  live cases from 6.9% to 38.8%.
- **Relevance:** it is the closest industry analogue to our RL experiment (proposal
  Q1): tool-using evidence gathering, rewarded against verified root causes.
  Compare its reward design and evaluation with ours, and cite it in Related Work.
- **Not a simulator for us:** as far as we could find, its environments and data are
  not public. Read the full paper to confirm and to note its environment design.

## 10. Open questions

- [ ] Order of phases 1–4 (suggested: TEP → TORAX → GW → OpenModelica), and where
      the muon detector and MCGPU fit (Sec. 9).
- [ ] Muon detector: can the group share its Geant4 code and measured data?
- [ ] Input schema of the Record. The adapters, aggregator and anonymizer repos are
      empty so far; the contract in Sec. 3 should be agreed with them early.
- [ ] Whether LLM-written logbook text is allowed in the released datasets, and how
      we keep it from leaking ground truth.
- [ ] Storage formats: Parquet + JSON + PNG, or include ROOT files for realism to
      HEP users?
- [ ] Licenses. TORAX is Apache-2.0 and MCGPU is public domain; check Finesse 3,
      pygwinc, pyTEP, ThermoPower, OpenModelica (OSMC-PL) and Geant4 before
      redistributing generated data or code.
- [ ] Where the facility packages live: subfolders of `example-device`, or one repo each.

## 11. Claude skills for this work

We will capture repeated procedures as skills in [`skills/`](skills/) (see that
folder's README for how skills work). Candidates:

| Skill | When it helps | Status |
|---|---|---|
| `new-facility-adapter` | Starting a new facility under the contract | **drafted (exercise 1)** |
| `inject-fault` | Adding a fault type: physics hook, scenario entry, ground truth, test | idea |
| `write-shift-logbook` | Generating crew/expert text without leaking ground truth | idea |
| `contract-check` | Validating a facility's `out/` directory against the contract | idea |

## 12. Links

- **TORAX:** [code](https://github.com/google-deepmind/torax), [docs](https://torax.readthedocs.io/en/latest/overview.html)
- **Gravitational-wave interferometer:** [Finesse 3](https://pypi.org/project/finesse/), [pygwinc](https://git.ligo.org/gwinc/pygwinc)
- **OpenModelica:** [OpenModelica](https://openmodelica.org/download/download-windows), [OMPython](https://openmodelica.org/free-and-open-source-software/ompython), [ThermoPower](https://casella.github.io/ThermoPower)
- **Tennessee Eastman Process:** [pyTEP](https://pytep.readthedocs.io/en/latest/readme_link.html)
- **Muon detector:** [slides](https://docs.google.com/presentation/d/1Phr1iDHMJk5FbGYETi1i-rowEuUuKo3ddBKcgcU_ERQ/edit?usp=sharing)
- **Medical x-ray:** [MCGPU](https://github.com/DIDSR/MCGPU)
- **Related work:** [SRE-1](https://resolve.ai/labs/sre-1/paper)
