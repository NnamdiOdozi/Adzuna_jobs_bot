# Follow a bulletin from fetched jobs to email

Every new daily run writes a readable report on its GitHub Actions page. Open
**Actions → Daily London job shortlist → the run → Summary**. Beneath the workflow
details, **Daily job bulletin** shows counts, ranking method, observed email
status, selected jobs and all fetched jobs. Existing completed runs cannot have
new summary text inserted retrospectively.

## Two numbers, with different purposes

**Fetched #** follows arrival order across the provider batches in that run.
**Email #** follows the selected shortlist's order, matching the email's existing
numbering. For example, email position 1 can refer to fetched vacancy 37. Both
numbers appear together; the provider's job ID remains the durable identifier.
Numbers start again in each run and do not replace duplicate history.

The downloaded **job-run-report** artifact contains:

| File | Purpose |
| --- | --- |
| `summary.md` | The readable run report |
| `candidates.json` | Original normalized vacancies with fetched numbers |
| `assessments.json` | Model decisions and probabilities linked to fetched numbers |
| `shortlist.json` | Selected records with both fetched and email numbers |
| `report.json` | Counts, method, model, assessment records and delivery stage |
| `email.txt` | Exact prepared email body, without sender/recipient headers |

Each saved daily model assessment also has `title` and `vacancy` fields containing
the title and full description supplied by the provider, matched by job ID.
This includes the advert
wording, not just its title, and is not shortened to the model's input limit.
Some providers supply excerpts rather than complete web-page text. The field is
added when saving results, so it does not require more model tokens or API calls.

The original **job-candidates** and **job-ranking-receipts** artifacts remain
available for replay. Their schemas are unchanged. Normalized vacancy snapshots
preserve the fields the bot uses, rather than the untouched provider response.
Comparison reports also show fetched counts and link each selected position to
its original fetched number.

## What delivery status establishes

The report is first saved before email submission. It is updated after Gmail
accepts the message and again after normal delivery history is saved. A failed
submission is labelled **failed or unknown**, because a network error does not
prove that nobody received a message. Gmail acceptance is not inbox confirmation.
Preview sends nothing; sender-only tests preserve normal delivery history.
Reporting failures are logged without retrying email. The Actions report step
tries to explain incomplete runs from available snapshots and assessment records.

## Permanent copies in this repository

**Preserve run evidence** runs separately after a completed default-branch daily
or comparison run. It commits approved files under `archive/<London-date-time>/`,
with a manifest containing source identity and file fingerprints. It never
executes downloaded files or changes agent permissions. Archive data is public.
There is no automatic deletion; artifacts still expire after 90 days.

Names such as `2026-11-18_06-30-45_GMT` use the source run's creation time,
converted to the configured `permanent_archive.timezone` (`Europe/London`). The
manifest retains the original UTC time and GitHub run ID. Existing numeric
folders remain readable; a second run in the same second gets an ID suffix.

Open **Code → archive → the dated folder** to browse permanent files. For new
daily runs, open **job-run-report → summary.md** to read the bulletin directly.
To preserve an older run before its artifacts expire, open **Actions → Preserve
run evidence → Run workflow**, enter its numeric **source_run_id**, and run it.
That downloads existing evidence only: no job search, model call or email.
It cannot recover an expired artifact or an email body never captured.

To compare an archived batch later, use its source ID in **Compare finance job
rankings**, leaving **fresh_search** off. Explicit IDs use committed snapshots
before attempting artifact downloads. Ranking comparisons still consume model
credits when their model jobs are enabled.
Open `manifest.json` and copy its `source_run_id` for that input; the date-time
folder name is for browsing, while the ID identifies the original GitHub run.

Archive publication has bounded retries and its own visible failure status, so
it cannot block the email that already ran. It accepts only default-branch
sources. Up to 100 archive runs can queue; additional runs need manual recovery.
The archive is not currently monitored by the Cloudflare delivery watchdog.
Hashes establish unchanged file contents, not model correctness or job truth.
Filename restrictions do not guarantee absence of contact information in public
advert text; raw runner logs and email headers are deliberately excluded.

## Weekly quality review

Cloudflare triggers the weekly review every Saturday at 02:00 Europe/London.
On 2026-12-07 the owner ran the daily email manually, then had Cloudflare
trigger a second send-mode run at 08:30 to test the timer. The once-a-day
guard stopped it, so it shows `no_new_report` (owner-confirmed). Runs since
commit 84c4e7d record such stops explicitly as `skip_reason: already_sent`.

The native GitHub schedule was removed on 2026-12-05 after the owner confirmed
Cloudflare deployment. To run it manually, open **Actions → Weekly job quality
review → Run workflow**. It reviews the most recently completed Monday–Friday,
using saved archives and each source commit's configuration, not live searches.

The workflow inventories the latest completed week and prepares a compact
reading bundle before giving the Copilot agent a 12-minute,
24-turn limit. For a material finding the agent also edits
the working tree; a patch is captured and a credential-free job validates it
(only `config.toml`, `prompts/`, existing `jobs_bot/*.py` except
the weekly-review/context helpers and their tests; no renames, deletions, binaries or
oversized patches) and runs `python -m unittest discover -s tests`. A separate
publisher saves report-only results directly under `reports/weekly/` on main,
without an approval step. If there is a validated patch, it opens a pull request
containing the report and proposed changes instead. The review must declare `Material findings: yes|no`; a
material finding with no change, or a change without a finding, fails
publication and alerts you rather than opening a report-only pull request.
Proposed fixes are unproven until you review them and Code checks pass. The
publisher never merges. Missing or
invalid evidence is labelled **review incomplete**. Gmail acceptance does not
establish inbox delivery, and the archive inventory cannot prove that no run
went unarchived. Agent, inventory or publication failures appear on the Actions
run and trigger one Ntfy alert naming the failed stage and linking the run;
success sends no notification. GitHub must allow Actions to create pull
requests. The review does not call Adzuna, JSearch, Exa or Jev, send email, or
change daily delivery history. Proposed source edits remain unmerged for your review.

Add these **repository Actions secrets** (Settings → Secrets and variables →
Actions); they are separate from the Cloudflare Worker's secrets:

| Secret | Purpose |
|---|---|
| `COPILOT_GITHUB_TOKEN` | Personal Copilot token for the review agent (the only secret passed to it) |
| `NTFY_URL` | Ntfy server base address, HTTPS, no topic |
| `NTFY_TOPIC` | Topic you subscribe to; only the final alert job sees it |

If the Ntfy secrets are missing, the alert job fails visibly instead of
sending. Notification delivery is unverified until you test it. The workflow
cannot be dispatched until it exists on the default branch. After merging, run
**Actions → Weekly job quality review → Run workflow** on the default branch,
confirm the agent job authenticates, a report/proposed-change PR opens, and that a
deliberate failure test (use a separate controlled test, not removal of a working credential)
produces an Ntfy alert.

### Keeping weekly reviews useful without rereading everything

The reviewer starts with `artifacts/weekly/bundle.md`. Python assembles it from
current policies, [accepted lessons](WEEKLY_REVIEW_LESSONS.md), eight real
[protected examples](weekly_review_cases.json), the latest week's compact job
records and up to six older review excerpts. Those excerpts are explicitly
unapproved suggestions. The reviewer cannot edit accepted lessons or its own
limits. Changes to lessons need a separate owner-approved edit, so an agent's
recommendation cannot become policy just through repetition.

[config.weekly-review.toml](../config.weekly-review.toml) caps the initial bundle
at 80,000 words and further advert reading at 250,000 characters across at
most 50 distinct adverts. These are explicit word/character counts, not model
tokens. The review has two tiers. Identical listings with the same daily
decision are grouped; each group gets a light verdict from an expanded summary
line with requirement extracts, and 50 chosen by `jobs_bot/weekly_sample.py`
(Jev's close calls, title-rule removals, missing Exa text, salary close calls
and 10 seeded random controls) are read in full. Copilot writes one verdict
per group to `verdicts.json`; the published report states deep and light
coverage and lists any missing references. The initial digest must contain every vacancy summary; exceeding the word
cap fails visibly with the required size, rather than dropping later weekdays.
The digest includes
both selected and nonselected jobs. To investigate a concern the reviewer asks
for a specific C/P reference, retrieves archived wording and checks protected
examples affected by its proposed fix. Missing or omitted evidence limits the
review's conclusion; “nothing material to improve” remains an acceptable result.

The inventory artifact includes `context_manifest.json` (counts, omissions and
limits) and `context_index.json` (references to saved evidence). The draft
artifact includes `context_usage.json` when the reader was used. Archive
completeness and limitations on older-context reading are reported separately.
The published
report has an adjacent `.context.json` preserving that accounting beyond artifact
expiry. The report explains substantive findings; counts alone do not prove the
reviewer understood the adverts or judged suitability correctly. Copilot still
has repository tools, so reader limits are not a hard cap on total model context
or spending. Human approval of proposed changes remains necessary.

To inspect the same bundle locally, run `python -m jobs_bot.weekly_review` from
the repository root. To read one indexed advert, run
`python -m jobs_bot.weekly_context_read C001 --directory artifacts/weekly`.
These commands use saved files and Git history only. They make no API calls,
send no email and leave normal seen/delivery history untouched. Missing required
policies/lessons or an oversized mandatory section fails visibly rather than
silently discarding accepted instructions. GitHub's existing failure alert path
still needs the separately configured Ntfy secrets; it is not changed here.

Accepted lessons and every included earlier review are mandatory reading. The
agent supplies `context_ack.json` with the bundle fingerprint, exact quotations
and explanations of their relevance. Independent verification compares them
with the original inventory artifact before publishing. Missing or unsupported
acknowledgements block publication. This proves source linkage, not comprehension;
the owner still judges whether the proposed changes apply the lessons sensibly.

Weekly artifact downloads automatically retry once after 20 seconds, configured
under `[transfer]` in `config.weekly-review.toml`. This only repeats the file
transfer, not Copilot inference. A second failure stops the stage and uses the
existing failure-alert job. Missing/expired artifacts and permission failures
will usually still fail on retry; the retry is intended for temporary connection
failures such as GitHub's observed ECONNRESET. Inference, tests and publication
are not automatically repeated, avoiding duplicate paid reviews or pull requests.


## Operational errors and retries

Every new daily attempt uploads `job-operations/operations.json` after history
persistence. The independent archive writer preserves it under the matching
`archive/<London timestamp>/job-operations/` folder with its fingerprint. This
includes failed test-gate, recovery, search/ranking and history-publication steps,
even when search never started. An interrupted step remains marked running if
its final result could not be saved.

Only approved event names, reason/state codes, timestamps, numeric metadata and
exit statuses are retained. A dedicated pipe from Python's logger separates
these events from email or vacancy text printed to the console. Raw messages,
exception bodies, URLs, environment displays, headers and command arguments are
not archived. The archive independently validates the schema before publishing.
The record is operational evidence, not a complete copy of the Actions log.

The weekly bundle groups matching warnings/errors, retaining their phases,
counts and attempt numbers, alongside recorded command outcomes and evidence
links. Copilot must discuss the operational section even after successful
recovery. A publication check requires a nonempty section, but cannot prove that
the agent interpreted every event correctly. Older missing logs mean unknown;
we do not reconstruct or claim error-free historical runs.

`config.weekly-review.toml` allows 80,000 words for the existing vacancy pack,
5,000 separate words for operational evidence and 85,000 overall. These are word
budgets, not exact token counts or the model's full conversation size. Overflow
stops the weekly preparation with an explanation; it never silently removes jobs
or errors and does not affect the daily email. Full safe events remain archived.

`config.toml` sets the output directory, artifact name, event count and line-byte
limits under `[operations]`. Exceeding capture limits increments
`discarded_events`; reviews must acknowledge the missing evidence. Logging/disk
failures warn without suppressing normal work. A broken pipe, lost runner or
cancelled upload can prevent full evidence preservation, so this cannot prove
that every application/library message was captured.

The collector is also usable locally, without GitHub YAML:

```bash
python3 -m jobs_bot.operational_logs search -- python3 -m jobs_bot
```

That example performs a real preview and can consume search/enrichment/model
credits. The tests below are offline, with no job-provider calls or emails:

```bash
check-coverage
python3 -m unittest discover -s tests -p operational_integration.py
```

The central coverage runner deliberately blocks subprocesses. Unit tests use a
fake process boundary; the same assertions run against real local processes in
the separate integration suite, explicitly included in GitHub Code checks.
