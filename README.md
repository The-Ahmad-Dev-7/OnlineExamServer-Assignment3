# Scalable Online-Exam Server — Assignment 3

> **Public repository edition:** This repository contains the project source, tests, documentation, figures, and benchmark summaries presented in the technical documentation and figures. Original submission PDFs, registration IDs, and archived benchmark data (including raw and tabular run records, databases, packet captures, system telemetry, and detailed logs) are intentionally not published. References to those files describe the complete original assignment archive. Use the provided experiment runners to regenerate raw results in a new directory.

Transport-layer design, load testing and hardening of a TCP exam server for
~2,000 concurrent students.

This repository contains two server implementations (thread-per-connection and
event-driven), a configurable load generator, an isolated Docker lab with
traffic shaping, scripts for the eight experiments, an analytical capacity
model, and the correctness checker.

---

## Start here — instructor quick demo

Clone the public repository and run from the project root. **Python 3.10+ is
the only requirement** for this demonstration; SQLite and the network client
are part of Python's standard library. No external database, `.env` file,
Docker, or existing benchmark results are required.

```sh
git clone https://github.com/The-Ahmad-Dev-7/OnlineExamServer-Assignment3.git
cd OnlineExamServer-Assignment3
python quick_demo.py
```

On Linux/macOS, use `python3` in place of `python` if necessary. On Windows,
`py -3 quick_demo.py` also works if the `python` command is not available.
The demo starts V1 (threaded) and V3 (asyncio) sequentially on localhost, runs
five simulated students through LOGIN, paper download, SAVE and SUBMIT on each,
then shuts down the servers and validates workload completion and SQLite
durability. It normally takes about 25–35 seconds. A successful run prints two
PASS messages and writes new reports under `results/quick-demo-*/v1/` and
`results/quick-demo-*/v3/`. Use `python quick_demo.py --version v3` for only
the asyncio server. This small demo is not a capacity benchmark.

Run the primary unit and regression suite:

```sh
python -m unittest discover -s tests -t . -v
```

For full experiment reproduction and graphs, first install the optional
dependencies into your chosen Python environment:

```sh
python -m pip install -r requirements.txt
```

Then follow sections 3–5. The Windows PowerShell and Linux Bash suites generate
new outputs rather than requiring the archived results. Docker and instructor-
supervised security/network experiments are optional and separate from the
local demo. The historical `benchmark-build/` snapshot has its own test
command in its README.

---

## 1. What is where

```
server/        the exam server
  protocol.py          length-prefixed framing + message types (F1, F2)
  session.py           exam logic: login, resume, idempotency, durability (F1,F3,F4,F5)
  store.py             SQLite WAL durable store, per-save / group-commit flush (F5)
  limits.py            NAT-aware connection & rate limits, overload protection (F8)
  metrics.py           counters, latency percentiles, resource sampling (F9)
  server_threaded.py   V1: one thread per connection (F6)
  server_async.py      V3: asyncio event loop (F6)
  common.py            CLI options, socket options (backlog, NODELAY, buffers, keepalive)
loadgen/
  loadgen.py           student simulator: burst, auto-save, heartbeat, disconnect, spike (F10)
labnet/
  docker-compose.yml   isolated lab: server, lab(NAT), hostel and mobile
  Dockerfile
  shape.sh             tc netem/htb path profiles (Section 3.2)
  sampler.sh           per-second ss/nstat/sockstat capture (measurement only)
experiments/
  runner.py            run one trial (server + loadgens + verify)
  experiments.py       E1..E6, E8 definitions, repetitions, 95% CI tables
  E7_security.md       status of the supervised security evaluation
analysis/
  verify.py            lost / duplicate answer check (must be zero)
  process.py           graphs from the CSVs
  capacity_model.py    the Section 4.4 calculations
config/                limit presets
tests/                 unit tests (framing, idempotency, resume, limits)
docs/                  proposal, report draft, diagrams, evidence, demo guide,
                       rubric checklist, and contribution + ethics template
run_all.sh             reproduce everything
```

## 2. Requirements

- Python 3.10+ (tested on Python 3.12 on Windows). Only the standard library is
  needed for servers, load generation, verification, and tests. Graph generation
  needs `numpy` and `matplotlib`.
- Windows and Linux support local single-host runs. Linux tools (`ss`, `nstat`,
  `/proc/net/*`, `tc`) are only needed for optional network shaping and sampling.
- Docker Compose is optional and only used for the isolated lab network.

Install graph dependencies into a project-local environment if needed. When the
project is on D:, this keeps the environment there too.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

## 3. Quick start on Windows (one machine, no Docker)

Run these commands in PowerShell from the project directory. Use the same
`$RunDir` value in both terminals (copy it from Terminal 1); a unique output
folder keeps the database, logs, and graphs from replacing earlier evidence.
In Terminal 1, print the value with `Write-Host $RunDir`; in Terminal 2, assign
that exact printed path to `$RunDir` before running the client commands.

```powershell
$RunDir = Join-Path 'results' ("quick-" + (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
New-Item -ItemType Directory -Path $RunDir | Out-Null
Write-Host "Copy this run path to Terminal 2: $RunDir"

# Terminal 1: all run files use this new directory, not the existing data/ DB.
python -m server.server_async --host 127.0.0.1 --port 5050 `
    --db (Join-Path $RunDir 'exam.db') `
    --exam-file (Join-Path $RunDir 'exam.json') `
    --out (Join-Path $RunDir 'server') --reset --exam-duration 300

# Terminal 2: 5 means a 5 percent disconnect chance per student per minute.
python -m loadgen.loadgen --server 127.0.0.1:5050 --clients 500 `
    --arrival-window 60 --save-interval 30 --disconnect-prob 5 `
    --out (Join-Path $RunDir 'lab')

# Verify the ACK evidence against the run-specific database.
python -m analysis.verify --db (Join-Path $RunDir 'exam.db') --runs $RunDir
```

For the direct one-machine example, stop the server with Ctrl+Break so it can
flush final metrics and close SQLite cleanly.

Swap `server_async` for `server_threaded` to run V1. The runner gracefully stops
the server on Windows and waits for child processes. Windows metrics include
server-process CPU and resident memory plus host-wide IPv4 TCP counts, which may
include unrelated applications. Linux TCP counts use the current network
namespace. These scopes are not directly interchangeable, and Windows does not
apply Linux `tc` path profiles.

## 4. Reproduce the experiments

Run a small experiment in a unique output directory from PowerShell:

```powershell
$RunDir = Join-Path 'results' ("repro-" + (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
python -m unittest discover -s tests -t . -v
python -m experiments.experiments E1 --profile smoke --reps 2 `
    --out (Join-Path $RunDir 'E1')
python -m analysis.process --dir (Join-Path $RunDir 'E1')
```

Each experiment writes `table.csv` (mean and a 95% Student-t interval when
estimable) and PNG figures. One repetition has no estimable between-repetition
interval; its table cell is blank. Missing or malformed `acked.csv` evidence
fails verification. Experiment outputs must be new or empty directories; use a
new directory for reruns to preserve prior evidence.

Latency percentiles are computed from pooled successful request rows across
all load-generator groups. The Jain fairness index uses successful SAVE ACK
counts per configured student, including zero-ACK students; 1.0 means equal
counts. It does not measure latency fairness.

Aggregated tables also include mean successful request latency, observed
successful-request throughput, and successful LOGIN/SUBMIT counts. When all
configured students submit, `login_to_final_submit_s` measures from the first
successful LOGIN request start to the final successful SUBMIT response.
`submission_spike_completion_s` separately measures from the first SUBMIT
request start (including a failed first attempt) to the final successful
SUBMIT response. Both use `requests.csv` request timestamps and response
latencies; login-only E2 has neither metric. Historical result files retain the
legacy `deadline_completion_s` name and value, which means the LOGIN-to-final-
SUBMIT interval; existing evidence is not rewritten. Each new trial writes a
`workload.json` report independently of database correctness in `verify.json`.

Each experiment invocation chooses a cryptographically random 63-bit seed base
unless `--seed-base` is specified. Repetitions use consecutive seeds; before
starting, the runner rejects a range already reserved by that experiment in
`results/**/campaign.json` or recorded in its run manifests. The chosen range is saved in `campaign.json`,
and each trial manifest stores the load-generator seed. Configuration variants
within one repetition share that repetition's seed for a paired comparison;
different repetitions have distinct seeds. To reproduce a prior campaign,
provide its recorded base and use a fresh output path only when that range is
not already represented as an independent repetition.

On Windows, run the ordinary local suite sequentially with a fresh output path:

```powershell
.\run_all.ps1 smoke 2
# Use mid or full for the larger local profiles; E7 is excluded.
```

The script runs the unit and regression suite, then experiments and plots in
sequence. It refuses an existing output directory, keeps partial outputs if a
command fails, and does not change Windows settings or install software.
`run_all.sh` is the Bash equivalent for Linux/macOS-like shells. No Ubuntu,
Docker, or system-level software is required for the local workflow.

Earlier evidence in `results/E1`–`results/E6` and `results/E8` is preliminary,
generally one repetition per configuration and collected before independent
workload completion validation. Corrected E1 measurements are in
`results/validated-20261213-223950/E1`; new n=2 local smoke results for E2, E3,
E4, E6, and E8 are in `results/submission-audit-20261213-01`. E6 is same-host
and unshaped. The five repetitions in
`results/final-20261213-213704/E5` are post-correction, validated E5 recovery
trials, collected before the later V1-only Windows shutdown fix. The four-client
V1 confirmation in `results/v1-shutdown-confirm-20261213-220828` is later
functional evidence for clean Windows shutdown, not a performance repetition.
The original result folders are retained in the separate assignment archive, not
in this public checkout; read `results/README.md` and `docs/experimental_evidence.md`
before comparing them.

To reproduce the new non-E5 local validation without rerunning the completed
E5 campaign, use a fresh root and the selected experiment modules directly:

```powershell
$RunRoot = Join-Path 'results' ("review-" + (Get-Date -Format 'yyyyMMdd-HHmmss-fff'))
New-Item -ItemType Directory -Path $RunRoot | Out-Null
foreach ($Experiment in @('E2', 'E3', 'E4', 'E6', 'E8')) {
    $Out = Join-Path $RunRoot $Experiment
    python -m experiments.experiments $Experiment --profile smoke --reps 2 --out $Out
    if ($LASTEXITCODE -ne 0) { throw "$Experiment failed; partial output is preserved under $RunRoot" }
    python -m analysis.process --dir $Out
    if ($LASTEXITCODE -ne 0) { throw "Graph processing failed for $Experiment" }
}
```

This replays only local ordinary load simulations. It does not run E7 or Linux
traffic shaping. The selected smoke experiments can take several minutes.

On a small machine use a smaller profile or `--clients-scale 0.3`; the report
must state the scale used (the assignment allows this, Section 2.3).

## 5. The emulated network and the security tests

The single-host runner does not emulate the campus/hostel/mobile paths. This
Linux/Docker lab is optional, is not part of the Windows workflow, and requires
Docker to already be available. The commands below choose a fresh result path;
they do not install Docker. E7 remains a separately documented, manual
security experiment and is not run by these commands.

```sh
RUN_DIR="results/repro-E6-$(date +%Y%m%d-%H%M%S)"
if [ -e "$RUN_DIR" ]; then echo "choose a new result path" >&2; exit 1; fi
mkdir -p "$RUN_DIR"
cd labnet
docker compose up -d --build
docker compose exec server sh /app/labnet/shape.sh server      # per-group shaping
docker compose exec mobile sh /app/labnet/shape.sh mobile      # client-side shaping
# start sampler + server, then run loadgen from lab/hostel/mobile containers
docker compose exec -d server sh /app/labnet/sampler.sh "/app/$RUN_DIR/sampler" 5050
docker compose exec -d server python -m server.server_async --port 5050 --reset \
    --db "/app/$RUN_DIR/exam.db" --exam-file "/app/$RUN_DIR/exam.json" \
    --out "/app/$RUN_DIR/server" --limits /app/config/limits.json
docker compose exec lab    python -m loadgen.loadgen --server 10.10.0.2:5050 \
    --clients 1000 --group lab    --id-offset 0    --out "/app/$RUN_DIR/lab"    &
docker compose exec hostel python -m loadgen.loadgen --server 10.10.0.2:5050 \
    --clients 600  --group hostel --id-offset 1000 --out "/app/$RUN_DIR/hostel" &
docker compose exec mobile python -m loadgen.loadgen --server 10.10.0.2:5050 \
    --clients 400  --group mobile --id-offset 1600 --out "/app/$RUN_DIR/mobile" &
```

E7 requires the instructor's authorized isolated-lab procedure. See `experiments/E7_security.md` for the evidence status.

## 6. The protocol (F1)

Every message is a 4-byte big-endian length followed by a UTF-8 JSON body.

| Message | Client sends | Server replies |
|---|---|---|
| LOGIN | `student_id`, `password` | ACK with session `token`, `remaining_ms` |
| GET_PAPER | `token` | `PAPER` (large) |
| SAVE | `token`, `seq`, `qid`, `answer` | ACK `seq` **after fsync** |
| HEARTBEAT | `token` | ACK with `remaining_ms` |
| SUBMIT | `token`, `seq` | ACK **after fsync** |
| RESUME | `token` | ACK with the set of saves the server holds |

The server clock is authoritative; every ACK carries `remaining_ms`. A retried
SAVE/SUBMIT with the same `seq` is detected and not stored twice (F4). An
answer is acknowledged only after it is durably stored (F5).

## 7. Declaration of tools and AI assistance

OpenAI Codex assisted with the maintenance fixes and regression tests in this
workspace. The full AI-assistance and third-party software declaration is in
`docs/contribution_and_ethics.md`. The analytical M/M/c and queue calculations are idealized
reference models: they assume stationary Poisson arrivals, exponential service,
identical independent workers, and an unbounded queue. They do not model the
project's bounded overload queues, SQLite's single writer, burst overflow, or
OS-specific TCP timers. Report measured results separately; model output is not
an experiment measurement.

## 8. Submission-preparation documents

- `docs/proposal.md` — D1 proposal draft for group review.
- `docs/report.md` — D4 technical report draft; the generated PDF is 14 pages
  and Word may repaginate the DOCX, so check pagination and
  compare the exact criterion map in `docs/final_audit.md` against the handout.
- `docs/diagrams.md` — architecture, protocol sequence, and session-state
  diagrams.
- `docs/experimental_evidence.md` — preserved preliminary and post-correction
  tables, graphs, model calculations, comparisons, and pending evidence.
- `docs/demo_guide.md` — timed ten-minute demonstration plan.
- `docs/submission_checklist.md` — exact rubric traceability and final
  audit.
- `docs/final_audit.md` — exact F/E/D/C matrix, evidence review,
  final test status, and explicit incomplete items.
- `docs/contribution_and_ethics.md` — blank group-completion template and AI
  assistance declaration.

The 11-page teacher-issued assignment statement is included as
`docs/Statement (1).pdf`; exact criteria, marks and PLOs are mapped in
`docs/final_audit.md`. E7 and Linux-specific evidence remain pending
instructor-supervised lab work. Exported drafts and a copy of the source and
preserved experimental evidence are in
`submission/final-assignment-audit-20261214/`.

## Windows scale evidence

See [Windows scale validation](docs/windows_scale_validation.md) for the recorded localhost configuration, performance and validation flags. Rebuild its CSV with `python -m analysis.scale_summary results/scale-20261215-115113`. Direct Python runner commands work on this Windows host. Where script execution policy blocks `run_all.ps1`, use the individual Python commands documented above. Keep the archived run manifests and use a fresh output directory for any new execution.

## Timer-validation follow-up

See [timer validation and failed workload review](docs/timer_validation_followup.md). Reproduce the confirmation summary with `python -m analysis.timer_followup results/timer-confirmation-20261215`. The tool keeps historical classifications separate and aggregates successful seed-distinct repetitions. The new per-request timer log records the request attempt's monotonic start, response receipt and reported countdown in milliseconds.

## Final local completion evidence

See [the final local verification](docs/final_local_verification.md) for configuration-by-configuration repetitions, measured results, and remaining lab work. Compare runs with the same effective settings and separate successful workload validation from database verification. The sequential Windows campaign is reproduced with python -m experiments.final_local_campaign followed by a fresh results directory. At the configured durations it takes substantially longer than the smoke suite. The authenticated idle probe is python -m experiments.idle_probe --out followed by a fresh results directory. The instructor-run laboratory evidence procedure is separate.
