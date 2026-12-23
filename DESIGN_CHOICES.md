# Design choices

## 2026-12-23 — Archive operational evidence without capturing email text

The daily workflow wraps existing commands with a collector. A dedicated logger
pipe carries only allowlisted metadata; stdout remains unchanged and cannot
forge events from a vacancy description. The pure schema is separate from the
collector so the archive can validate it without importing command-running code.
The collector is the only operations.json writer; the archive preserves its
validated original bytes and fingerprint. Failed/unfinished steps and recovered
warnings remain available to the weekly review, including post-email history
publication trouble. Evidence-write failure warns without blocking normal work.

The weekly context has separate word allowances: 80,000 for the existing pack,
5,000 for operations and 85,000 overall. Repeated warnings retain counts, phases
and attempt numbers. Overflow is explicit and does not silently discard evidence.
Publication requires a nonempty operational section; that proves presence, not
correct interpretation. Missing historical logs remain unknown. Real GitHub
upload/scheduled execution is not established by the offline checks.

Unit tests respect the central coverage gate's subprocess prohibition. The same
assertions run with real local processes in a separate offline integration suite
that Code checks explicitly runs. No coverage threshold or audit safeguard was
relaxed. Jev lint was used for advisory review and numeric evidence is in the
central user-level log; its judgments are not proof of correctness.


## 2026-12-23 — Bound retries without repeating a whole search

JSearch uses three attempts with two 300-second waits. Valid empty lists and
temporary request/download failures share that budget. All-empty exhaustion sends
one honest empty-results email and records the day as delivered. Search failures
send a technical notice only to the sender after attempts finish, leave delivery
history unchanged and still fail visibly in Actions.

Daily Exa calls retry after 10 and 30 seconds, then use original descriptions.
Jev retries only the failed batch after 10 and 30 seconds, preserving earlier
decisions and enriched adverts in memory. Every Jev attempt, including existing
context-limit splits, consumes the shared ten-call and 600-second limits. Invalid
credentials and invalid classification outputs are not transient failures.

The Worker retains 06:45 recovery and 07:00 alerts. Before recovery, it checks
today's daily workflow runs on the configured branch. Active/queued runs prevent
another dispatch. Unreadable or incomplete run listings mean unknown, not absence.
The alert distinguishes unfinished work from no run or a finished run without a
delivery record. Deploying this requires updating the pasted Cloudflare Worker;
committing Python alone does not deploy it. No timing variables need changing.

These checks do not establish provider availability, billing rules, inbox delivery
or exactly-once email delivery. After a completely failed run, later recovery can
still repeat paid search/enrichment; cross-run resumption is outside this change.
A 06:45 skipped recovery has no additional retry slot if that active run later
fails. New behaviour is verified offline, without paid calls or email delivery.

## 2026-11-16 — Explicit daily Qwen and small Adzuna result top-up

The user selected Jev for the next normal delivery and requested Qwen as another
config-only choice. `rules`, `jev` and `qwen` now route through the same daily
orchestrator. Qwen reuses the existing Nebius transport but constrains output to
one named slot per advert, with categorical suitability and finite ordinal
scores. Candidate filtering, history, delivery guards and email formatting are
unchanged. `[agentic].model` independently selects the experimental agent driver;
it is now Qwen, while its previously reported runtime incompatibility remains open.

Adzuna responses with 25 or fewer raw jobs trigger one JSearch top-up before
model assessment. The threshold is configurable, with zero disabling top-up.
Record source batches and the final combined pool, then rank once; retain source-
specific relevance handling when rules are selected. A flag prevents a second
JSearch request after an empty top-up. Failed top-ups preserve the existing
explicit failure notice and never mark unsent primary jobs as emailed.
The shared candidate limit is 150 to accommodate up to 25 plus 80 raw jobs.

Recent live logs for 10, 11, 13 and 16 November each requested 400 and returned
50. These observations do not establish whether a response cap or search yield
caused the counts. Top-up uses actual returned count, not an inferred cause.
All checks for this change use mocks; no new paid API trial or email is needed.

## 2026-11-16 — Jev in the existing daily workflow, with an explicit switch

Use the existing `[ranking].method` selector rather than another workflow or
redundant enable flag: `rules` is off, `jev` enables probability-based assessment.
Python still owns providers, history, the daily guard and email composition.
No default activation was made. The linked Qwen Instruct model was evaluated
separately with short structured outputs; the legacy Nebius/agentic experiment
was not silently repurposed or claimed compatible with the new receipt format.
Qwen's first face-off request allowed an unbounded result array and exhausted
its allowance. The successful trial used named answer slots and temperature 0.7;
do not attribute the improvement to reasoning mode or just one of those changes.

Jev questions contain one advert each and share only profile/policy context.
Editable category criteria live in one JSON file. Short per-request identifiers
map back to the original adverts locally. Rank acceptable choices by combined
strong/possible probability across every batch, then break ties with strong-fit
probability; category probabilities do not measure interview odds. Include
graduate investment training and relevant complaints work, and never invent
professional accreditation or applicant experience. Review uncertain cohorts.

The daily selector is the sole writer of ranking receipts. They use a directory
separate from candidate snapshots so archive replay cannot mistake assessment
JSON for a vacancy batch. Model errors remain failures, preserve valid completed
batches and leave delivery history unchanged. Automatic inference retries were
not originally added; see the 2026-12-23 hardening update at the top. Valid JSON
and complete probability distributions do not prove correct interpretation.
The evidence and limitations are in `reports/finance_model_faceoff_2026-11-16.md`.

## 2026-11-16 — Preserve safe evidence when model ranking fails

The first local 40-job evaluation failed without enough evidence to distinguish
an HTTP rejection, output truncation, invalid response or timeout. The generic
failure artifact also lost earlier validated batches, leaving usage uncertain.
`RankingFailure` now carries only locally selected categories, numeric status,
allowlisted completion reasons, token counts and response character counts.
Raw provider bodies, headers, exception text and credentials are never persisted.
Experiment failures save this metadata and the partial receipt while remaining
failed; partially completed assessments are not presented as a successful ranking.

The batch receipt distinguishes attempted calls, responses parsed by the client
and batches whose assessments passed validation. A failed response's reported
usage stays in its diagnostic record rather than being silently treated as zero.
These counters do not establish provider billing, and a timed-out request may
still have executed remotely. No automatic retry or output-budget increase was
added. Existing direct API boundaries and the configured endpoint are unchanged.

The ranking module now exceeds the 400-line review signal. Its additions only
carry failures through the existing request/batch boundary; no new service or
persistence responsibility was added. Retain its current structure for this
focused fix rather than combining transport extraction with the live diagnosis.

## 2026-11-16 — Validate reusable workflow permissions on GitHub

The first manually dispatched comparison failed at startup before any job ran:
the generated agentic workflow requested issue/check/PR permissions that the
caller did not permit. Compilation and individual YAML linting did not validate
this cross-workflow permission envelope. Disable auto-injected issue creation,
failure issues, status comments, reactions and auxiliary detection for this
artifact-only workflow. The independent trusted comparison still validates the
agent's JSON before test delivery, and failures remain visible in run status.

Compiler v1.2.2 still reserves `issues: write` on its conclusion job despite
disabled issue output. Grant that scope only on the reusable caller job, alongside
read-only contents/actions, rather than on the whole comparison workflow. The
actual inference job's generated permissions remain read-only. A false-condition
reusable call in Code checks lets GitHub validate this envelope without running
the agent, accessing a real model key, spending credits or emailing anyone.

## 2026-11-16 — Archived candidates and manual Nemotron comparisons

Approved architecture and module contracts are in
`docs/RANKING_EXPERIMENT_PLAN.md`; user instructions are in
`docs/RANKING_EXPERIMENTS.md`. Snapshot capture occurs after successful response
validation but before title/experience filtering, including an empty primary
response followed by fallback. A single snapshot module owns writes. Snapshot
save/upload failures warn without stopping normal delivery. Files contain
allowlisted advert/search fields and run identity, never request URLs/headers,
arbitrary provider metadata, email configuration or credentials. Canonical hashes
detect changed content but do not authenticate the source.

Daily ranking defaults to rules. The direct ranker uses the same Token Factory
Nemotron model as the lab's active local branch. The manual comparison workflow
can read one recorded provider batch or explicitly fetch a new one. It does not
make a second search simply because a semantic ranker selects nothing. The
normal daily fallback behavior is preserved. Both semantic routes receive unseen,
deduplicated records before the rules' title/experience exclusions.

Direct calls are bounded batches, without charged retries or automatic output
repair. Complete IDs, fixed suitability enums, input/prompt hashes and verbatim
quotes are checked before selecting jobs. Those constraints cannot establish
semantic suitability, degree equivalence, work authorization or overall hiring
eligibility. Batch order, not an extra global model pass, breaks within-tier ties.
Descriptions truncated at the configured budget are explicitly identified.

The genuine GitHub Agentic Workflow uses Copilot BYOK with Nebius Chat
Completions, compiler-managed credential isolation, a restricted network, no
Gmail/job-provider credentials and read-only repository permissions. Its local
file output is untrusted. The comparison job starts from a fresh checkout and
revalidates both model outputs. Code checks also compile the Markdown definition
without inference so prompt/frontmatter edits cannot leave stale executable YAML.
Only test-email delivery receives Gmail credentials and the sender; the friend's
address is not supplied. Normal sent/delivery history has no experiment writer.

Independent offline review reproduced two integrity gaps during construction:
a failed direct report could retain unvalidated selections, and test-email could
accept an edited comparison. Failure selections must now be empty, and delivery
requires the original snapshot plus full receipt/assessment/selection validation.
Workflow-level timeout or missing artifact is recorded as failed, not silently
converted to a successful model result. No live compatibility claim follows from
mocked tests or successful compilation; provider/model/tool behavior and actual
sender inbox receipt require an explicitly chosen live run.

## 2026-11-16 — Test on changes and verify before delivery

`code-checks.yml` runs both mocked suites on pushes and pull requests. The push
filter exempts only the two sent-history files. No allowlist of source folders
can accidentally miss a new module, configuration file or dependency declaration.
The existing local coverage check remains independent and is not added to Actions.

The daily workflow uses `jobs_bot.verified_code` before loading application
credentials or searching. GitHub's latest push check for the default branch must
have succeeded, its commit must be an ancestor of checkout HEAD, and every other
tracked file must match that tested commit. History-only commits remain eligible;
new untested code, pending/failed/skipped checks and GitHub lookup failures block
delivery. The workflow token gains Actions read permission, not a new user secret.
Complete checkout history supports comparison. The persist step also skips when
the actual search step never ran, while still persisting accepted failure notices.

This deliberately trades a dependency on GitHub's checks API for preventing
untested delivery. A blocked morning run remains visibly failed; the existing
Cloudflare recovery/watchdog can retry or alert about missing delivery. Branch
protection is unchanged because it could obstruct the bot's own history pushes.
An administrator can still alter workflows; this is an operational guard, not
protection against a malicious repository administrator. It does not verify that
Cloudflare's deployed script matches its tested repository copy.

Offline verification covers successful, missing, pending, failed and skipped
checks, invalid metadata, unrelated commits, changed code and git failures. A
disposable real Git repository confirms that later history changes pass and
later source changes fail. GitHub-hosted execution is only verified after push.

## 2026-11-15 — Local offline coverage before committing

The shared local Git hook adds coverage after secret scanning and complexity
checks for opted-in repositories. `.coverage-check.toml` selects the existing
mocked unit tests; `.coveragerc` measures every `jobs_bot` module and sets the
measured initial statement-and-branch minimum of 89.66%. No application dependency,
GitHub workflow, API request, email or production history changes are required.
The central launcher blocks Python networking and child programs, rejects even
caught attempts, and terminates checks exceeding the configured 30-second limit.

This is protection against accidental external calls, not a sandbox for hostile
native code. Coverage shows execution, not assertion quality, live compatibility,
graduate suitability or email receipt. It does not measure the Cloudflare
JavaScript. The local check measures working-tree files, so partial staging can
differ from what was tested. Keep intended source and test changes together.
Shared setup and policy are in `~/.local/share/code-quality/COVERAGE.md`.

## 2026-11-13 — Email JSearch failures distinctly

The user clarified that a JSearch failure must itself produce an email, rather
than leave recipients waiting or imply a successful zero-results search.
JSearch fetch/configuration/response exceptions are caught only around the
JSearch call. Raw exceptions, response bodies and credential-bearing URLs are
never included in the message. Since 2026-12-23, normal send uses only the sender and a
clear JSearch API failed subject/body. Preview prints without sending; sender-
only test sends only to the sender and leaves normal history unchanged.

The original implementation consumed the day's email allowance after a failure
notice. This was superseded: accepted failure notices leave both delivery dates
and seen-job keys unchanged, and the search raises a safe error so Actions reports
failure. Recovery can therefore try again; technical notices from separate failed
runs can repeat to the owner, but are no longer sent to the candidate. A successful
empty-results bulletin still records the date and ends automatic sending that day.

Offline tests cover failure preview, sender-only and normal notices, accepted
date persistence, unchanged seen history, safe message text, and failed Gmail
submission. No live API or email calls were made; the tests do not establish
inbox receipt or live quota status. No new completion file or Worker update
is needed for this behaviour.

## 2026-11-13 — Automatic backup and informative no-matches email

The user requested Adzuna first, with JSearch backup after an HTTP error, then
clarified that zero unseen matching jobs must also trigger it. The primary's
HTTP 400 smaller-page retry still completes first. Successful empty responses,
all-filtered results and all-seen results each lead to at most one JSearch
batch. A non-empty shortlist does not trigger a top-up. JSearch does not cycle
back to Adzuna. Non-HTTP network errors and malformed data remain failures.

The configured fallback_provider=jsearch enables this; an empty string disables
it. Filtering and email labels use the actual source for that run, preserving
JSearch description evidence and shared duplicate suppression. Logs identify
the source transition with a safe HTTP status or an empty-response/shortlist
reason. No quota diagnosis is inferred merely from an HTTP status.

If JSearch also has no unseen matches, the user explicitly wants a short 'No
matching jobs found today' email. After Gmail accepts it, the normal send date
is recorded and no vacancy keys are added. The existing watchdog treats it as
completed; no extra completion file or Worker change is necessary. If JSearch
fails, the later user-requested failure-notice policy above applies. A failed
Gmail submission leaves the date available for normal recovery.

Healthy Adzuna runs consume no JSearch credits. Each backup can consume the
configured eight-page allowance; previews, test sends and scheduled recovery
can also invoke it. Enable the GitHub Secret before publishing. Offline tests
exercise HTTP errors, empty/filtered/seen primary results, backup failure,
disabled fallback, source-specific filtering and no-matches delivery. No live
search, email or history modification was performed for this change.

## 2026-11-13 — Configurable Adzuna/JSearch provider

The user authorized the build after one live JSearch request returned ten
graduate-oriented results. They chose eight pages against the advertised
200-credit monthly limit and reduced the search radius to 50 km. The query
remains graduate finance jobs in London, UK; country gb, language en and the
past week. Eight pages can return up to 80 jobs and cost up to eight page
credits in one HTTP request. Twenty-three weekday runs can consume 184 credits
before previews, tests and recovery. No actual remaining-balance meter exists.

`[search].provider` selects the primary source. Adzuna remains first choice;
the subsequent automatic-backup decision above supersedes manual-only switching.
JSearch settings live in their own TOML section. Only the selected provider's
credentials are read, plus backup credentials only when it is invoked.
Cloudflare dispatch and normal daily-send safeguards are
unchanged. The JSearch adapter uses a 60-second timeout, refuses redirects and
makes one request without following cursors or retrying. Repeating a multi-page
request can consume another batch of credits; explicit operator or scheduled
recovery is separate. Adzuna's existing 400-to-100 fallback is preserved.

Returned fields are translated, not given a fabricated Adzuna category. JSearch
uses configured finance words in the title or description because valid generic
graduate titles in the cached sample lacked finance wording. Adzuna retains
its category-and-title requirement. Senior exclusions and title ranking remain
shared. Incidental description mentions can admit unsuitable roles; no experience
or eligibility interpretation is implemented. The API's free-form query is not
evidence of an LLM or a strict geographical guarantee. Radius is provider-side;
the bot does not geocode or independently measure it. Home Counties are not
all inside the selected circle, and a Jersey title labelled London still needs
human checking. Hemel Hempstead and surrounding counties are acceptable to the
user; they are not excluded as unsuitable merely for being outside London.

JSearch IDs are prefixed while all old Adzuna keys stay unchanged. One shared
seen.json allows the existing title/employer/location key to suppress roles
across providers. Separate histories would weaken the never-emailed-before
requirement; differing metadata can still evade this suppression. Email source
and subject follow the provider. JSearch salary periods are preserved and no
missing currency is inferred as GBP. Neither history file is reset or migrated.

Offline tests cover one-request bounds, malformed payloads, key destination,
page/radius parameters, normalization, provider choice without Adzuna credentials,
preview preservation and mock-delivery persistence. A cached replay of the ten
live results passes through the new adapter and selection without new requests.
These checks do not prove live eight-page latency, radius accuracy, current
balance, cross-source identity or graduate suitability. Only the earlier
one-page trial was live; no further API request or email was made for this build.
The new GitHub Secret, publication, deliberate activation and a separately
authorized live preview remain operator steps described in docs/JSEARCH.md.

## 2026-11-13 — Same-Worker completion checks and Ntfy-only alerts

The user chose the existing jobs-timer Worker rather than Hetzner or another
Worker, and selected Ntfy without an email fallback. Dashboard settings select
the normal send, recovery and alert times (06:30, 06:45 and 07:00 London time).
The combined cron `0,30,45 5,6,7 * * MON-FRI` covers summer and winter with one
trigger. Of nine daily invocations, only three perform network work. Code now
skips both weekend days; preview/test modes disable recovery and alerts.

The checker reads raw JSON from the configured DELIVERY_HISTORY_PATH in the
configured GitHub branch. Only a valid list of ISO dates can establish confirmed
or missing status. HTTP errors, failed reads and invalid records mean unknown.
At recovery time, only missing status requests another normal workflow. Unknown
status does not authorize a speculative recovery. At alert time, missing and
unknown both attempt Ntfy, with different wording. GitHub failure cannot bypass
that notification step; notification uses its own request and timeout.

The existing retry loop now serves GitHub dispatch, history reads and Ntfy.
It preserves the request bounds, timeouts and redacted errors. GitHub headers
are never forwarded to Ntfy. The private topic comes from a Worker Secret;
NTFY_URL is the existing HTTPS server address. No new Ntfy account token, Resend
integration, database, public HTTP route or delivery-history writer is added.
The public GitHub repository is readable with fine-grained tokens' public-read
access; Contents read permission becomes relevant if the repository is private.

No Adzuna call is needed to check completion. A recovery workflow can search and
send normally, subject to existing concurrency and the daily-send guard. A
successful delivery date establishes recorded Gmail acceptance, not inbox
receipt. A failed history push can cause false unconfirmed alerts or recovery
after submission. Ambiguous POST responses can also duplicate dispatches or
phone notifications. The same Cloudflare deployment/outage can affect both
sending and checking; Ntfy is the sole alert route in this version.

Offline tests cover confirmed/missing/unknown records, malformed data, recovery,
independent notification after GitHub failure, retry exhaustion, summer dates,
weekends, mode skips and safe errors. They establish these programmed decisions,
not live credentials, dashboard configuration, timer reliability, phone delivery
or semantic job suitability. No live service request or notification was made.
The prepared script still needs dashboard deployment and settings from the
updated runbook; old deployed retry-only code does not include this watchdog.

## 2026-11-13 — Retry temporary GitHub dispatch failures

The Cloudflare screenshot shows the cron invocation at 06:30:40 GMT and
`GitHub dispatch failed: HTTP 500`; GitHub had no run that morning. The timer
worked, but the original Worker made only one dispatch attempt. This evidence
does not establish the underlying cause of the server error or Adzuna's quota.

The replacement Worker reads dashboard Text variables
`DISPATCH_RETRY_DELAYS_SECONDS=2,5` and `DISPATCH_TIMEOUT_SECONDS=10`. With these
settings it makes at most three attempts, waits two and five seconds, and gives
each fetch a fresh ten-second timeout. The variables are required and validated;
they must be added before deploying this script. No imports or packages are
needed. Only HTTP 500/502/503/504 and fetch errors are retried. Other statuses
fail immediately, including authentication errors and rate limiting; this
change does not implement Retry-After handling or automatically retry 429s.

Every attempt logs scheduled timestamp, actual timestamp, attempt, mode, status
and accepted/retry/failed state. Retry entries include the next wait. Exceptions,
tokens, headers, response bodies and credentials are never logged. Retries make
GitHub dispatch requests, not direct Adzuna searches. A successful dispatch can
start the ordinary workflow, which still has its existing Adzuna request policy.

A failed or timed-out POST is ambiguous: GitHub might have accepted it before
the response failed. Workflow concurrency and the persisted daily-send check
reduce duplicates but do not prove exactly-once email delivery, particularly
if Gmail accepts before history is saved/pushed. Acknowledgement still does not
prove execution or delivery. No independent watchdog or alert has been added.

Offline Node tests simulate recovery, bounded failure, timeouts, waits and
immediate stopping for authentication errors. They establish retry decisions
and timeout wiring, not live Cloudflare timing, actual network cancellation,
credential validity or inbox delivery. No real API or email call was made.
Local edits/GitHub publication do not deploy the dashboard-managed Worker.
The runbook contains the exact variable, paste, deploy and verification steps.

## 2026-11-10 — Require finance relevance before ranking

The supplied bulletin contained 18 titles with zero configured finance-word
matches, including Entry-Level Executive Search Consultant, baristas and chefs.
The combined keyword search could return incidental description matches, while
the local code only ranked finance evidence and never required it. Junior
wording could therefore promote a zero-finance role. The earlier seniority tests
did not cover this failure, so their passing results did not establish relevance.

The request now includes Adzuna's documented `accounting-finance-jobs` category.
Local selection independently requires that returned category tag and a whole
finance word/phrase in the title before senior exclusions, junior preferences,
deduplication or the shortlist limit. Accounts, payroll, bookkeeping, auditor
and actuarial title terms extend the explicit finance vocabulary. Missing,
malformed or different categories are excluded. A bare Junior Analyst is now
excluded; Junior Finance Analyst remains eligible. Rejection counts are logged.

Tests include all 18 unrelated titles even with synthetic finance categories,
incorrect/missing categories, valid finance roles, request parameters in both
attempts and the command's actual email/history selection. These establish exact
criteria, not semantic truth or graduate eligibility: provider misclassification
and an unrelated role mentioning a finance word can still pass, while valid roles
without those words or in another category can be missed. The accepted trade-off
favours a shorter, explicitly relevant shortlist. The request budget and 400→100
fallback are unchanged. No history records are reset.

With explicit user permission, one live request was made after the offline
checks. A wrapper prevented any second HTTP request during this verification;
the production fallback itself was unchanged. The category-filtered request
specified 400 and returned 50, all tagged accounting-finance-jobs. The local
rules excluded 26 for missing finance-title evidence and 10 for senior titles;
history filtering left 13 unseen selections. No mail was sent or history changed.
Accounts Assistant and Finance Assistant were present, but Financial Controller
and Finance Business Partner also survived. This confirms improved finance
relevance, not graduate suitability; that remaining gap is in DEFERRED_WORK.md.
The user then explicitly requested excluding controller titles. A whole-word
controller exclusion now also rejects Assistant Financial Controller and Credit
Controller, even though some credit-control roles can be junior. Rechecking the
cached selection removes Financial Controller without another API request.

The user's live log for 2026-11-10 shows one request specifying 400 succeeded
with 50 returned jobs. No fallback occurred. This establishes that response's
size and acceptance, not a universal maximum of 50. Earlier success requesting
100 likewise did not establish the number actually returned.

## 2026-11-09 — One combined search with a bounded size fallback

The user clarified that the intended budget was one Adzuna request per search,
not one per role query, then requested 400 results with a fallback to 100.
The four-query loop and pagination setting are removed. `query_terms` supplies
finance alternatives through the documented `what_or` parameter on page 1.
Junior/senior title rules and all delivery/history safeguards still apply.

One request is made normally. A first HTTP 400 causes exactly one smaller-page
retry; the second failure propagates. Other HTTP errors and network failures
are not retried. Equal configured primary/fallback sizes are deduplicated, and
a fallback larger than the primary is rejected. Successful short or empty
responses are used as returned, never expanded through more requests. Logs
show attempt, requested/returned count and HTTP status without URLs, response
bodies or credentials. Existing full-response validation remains in force.

Adzuna's public OpenAPI schema documents `what_or` and a positive page size but
no maximum. No live Adzuna request was authorized for verification. Offline
tests prove one/two request bounds and error behaviour, not support for 400 or
100 results, provider credit accounting or actual vacancy coverage. HTTP 400
means invalid parameters generally, so the single size retry is a heuristic;
an unrelated invalid parameter could also consume the second request. If 100
is rejected too, the workflow reports failure. One broad result pool may miss
roles that separate targeted searches would retrieve.

## 2026-11-09 — Weekday-only normal delivery

The user requested Monday–Friday email without editing Cloudflare. The bot now
checks editable `[email].send_weekdays` (Monday=0, Sunday=6) against the London
date before history, credentials or network access. Cloudflare's existing
Saturday dispatch remains valid but logs `reason=non_send_day` and exits zero.
Normal manual sends follow the same rule; force_send overrides only the daily
limit, not permitted weekdays. Preview and sender-only test remain available.
Offline tests cover both weekend days, a forced weekend send, Friday/Monday
normal sends and weekend testing. The clock check cannot fix missing dispatches.

Adzuna HTTP failures already propagate to the command's redacted exception log
and nonzero exit, making the Actions run fail. Current logs show HTTPError but
do not identify quota exhaustion or log the HTTP response body/URL, which may
contain credentials. No proactive alert email is implemented by the bot.

## 2026-11-04 — Graduate-focused searches and title rules

The user supplied a 20-job email with seven clearly senior titles and requested
ordinary code filters for a recent graduate. The previous finance-keyword count
rewarded broad banking/investment wording without checking seniority. Four more
targeted queries now retain the same one-page/100-results request limits.

Configured senior/recruiter phrases are excluded before ranking and choosing
the shortlist. Punctuation-normalized, whole-token matching catches Sr. and VP
without matching words such as overhead. Junior/graduate/trainee/assistant/entry
level titles sort first; within each group, associate titles sort lower. The
existing finance-word count and recency break ties. Senior exclusion overrides
junior wording, so Assistant Manager never receives the assistant preference.
Generic analysts and ambiguous associates remain eligible, and fewer than 20
results are sent when fewer survive. No salary or description filters are added.

Offline tests cover the supplied seven senior titles, ordering, punctuation,
word boundaries, duplicates and shorter results. These prove configured text
matching, not candidate eligibility. Titles may still conceal required experience,
and relevant jobs can be missed by narrower queries or broad senior exclusions
(for example, a junior role whose title mentions a manager). Summer/placement
programme eligibility remains a manual check. No LLM, Jev, Adzuna call or email
is needed to validate these rules. Existing delivery and vacancy history are
preserved from GitHub's latest daily-run commit before publishing.

## 2026-10-26 — Sender-only test delivery

The user requested testing Cloudflare through GitHub without contacting the
friend. Workflow mode `test` runs `--test-send`, a mutually exclusive alternative
to normal `--send`. It uses only `GMAIL_SENDER` as recipient, never the normal
recipient settings, labels the subject `[TEST]`, and returns before either history
write. It bypasses the daily date guard so today's normal send does not prevent
testing, while still filtering previously emailed vacancies.

The Worker accepts a validated `RUN_MODE` of preview, test or send. Omission
preserves the deployed Worker's original send behaviour. The dashboard-managed
Worker must be updated manually before that variable can change its behaviour.
Offline tests check mode forwarding, rejection of invalid modes, sender-only
message headers and preservation of existing/absent history. No live email or
Cloudflare dispatch was performed; tests do not establish inbox delivery.

## 2026-10-26 — Cloudflare timer and deliberate repeat sends

The user requested a minimal version of the fixed-income project's GitHub
dispatch pattern. The new Worker uses workflow dispatch, targeting only the
existing jobs workflow with mode=send. No database, health probes, proxying,
notification service or automatic retry is needed for this version. Dashboard
variables supply the repository, workflow, branch, timezone and send time; a
Worker Secret supplies the GitHub token. No public HTTP trigger is implemented.

Cloudflare Cron Triggers use UTC, so `30 5,6 * * *` checks both possible UTC
hours. The Worker uses the scheduled timestamp to select 06:30 Europe/London
and exclude Sundays. Only one daily invocation dispatches; the other skips.
The GitHub native schedule is removed to avoid an early or competing email.
Deployment and dashboard configuration remain user-managed; until completed,
there is no automatic timer. GitHub acceptance is not execution or delivery.
Offline Node tests cover both seasons, clock-change weekends and request failure.
No live Cloudflare invocation or GitHub dispatch has been tested by the agent.

The config switch `[email].force_send`, false by default, bypasses the daily
limit only. A warning logs its use; the vacancy filter and history still apply.
The override also affects automated send runs if committed as true, so it must
be reset after deliberate extra-send testing. Offline Python tests exercise this.

## 2026-10-26 — One accepted email per London date

The send command checks `state/delivery.json` before loading credentials or
contacting Adzuna. An already-recorded London date produces a successful skip
with `reason=already_sent`. Preview is unaffected. The first delivery record is
seeded from the confirmed Gmail acceptance in manual run 40286374198 at
2026-10-26 07:32:22 UTC. Existing vacancy keys remain unchanged.

After Gmail accepts an email, the date record is saved using a temporary file
and replacement, then vacancy history is saved. GitHub commits both files even
if a later step fails, unless the run is cancelled. Existing workflow concurrency
serializes manual and scheduled runs; each checks out the current default branch.
The same-date check also covers empty shortlists. Failed Gmail submissions do
not consume the date, allowing retries.

Offline tests prove the date check, skipping before API calls, next-day delivery,
preview behaviour and failure handling. They do not prove inbox receipt or
exactly-once delivery: a crash after Gmail acceptance but before saving the date,
a failed GitHub push, partial recipient acceptance, or independent stale/local
checkouts can still permit another email. Simultaneous local sends are unsupported.
The new record does not fix GitHub's delayed or missing scheduled triggers.

## 2026-10-25 — Earlier scheduled start

The user moved the scheduled start from 06:30 to 02:30 Europe/London after
observing roughly four-to-five-hour delays in the separate fixed-income standby
workflow. Monday-to-Saturday operation is preserved. Europe/London means GMT in
winter and BST in summer; this is not a fixed UTC hour throughout the year.
The buffer is a temporary timing choice, not a delivery guarantee: a punctual
run can send around 02:30 and a sufficiently delayed run can still arrive late.

## 2026-10-24 — Email address privacy

The user initially preferred editable recipient configuration, then requested
removing addresses to reduce exposure to public-repository scraping. Sender and
recipients now come only from runtime settings. In GitHub Actions these settings
are repository Secrets: GMAIL_SENDER, EMAIL_USER and EMAIL_FRIEND. The user chose
Secrets after discussing that ordinary Variables are not automatically masked
in public logs. No fallback to public config or repository Variables is used.

Locally, the approved credential launcher supplies GMAIL_SENDER, email_user and
optional email_friend. GMAIL_SENDER must contain the actual Gmail login, separate
from a recipient alias with a plus tag. Recipient spelling is preserved. The
Gmail app-password label remains an informational comment, not a login setting.

The user authorized history rewriting on 2026-10-24. The 12 existing commits were
rewritten in an isolated repository to replace Gmail/Googlemail addresses with
non-personal placeholders. All historical file contents and commit metadata on
that branch were checked for remaining matches. The current tracked file tree,
including sent-job history, was preserved exactly by the rewrite. A separate
sender-name fix uses uppercase GMAIL_SENDER locally and in GitHub Actions.

Publication uses an update guarded against unexpected remote changes. Other old
clones must not merge their original history back. Old GitHub cached views, forks,
run logs and downloaded copies are outside the verified main-branch cleanup;
secret masking and history rewriting do not undo that past exposure. Repository
visibility is unchanged. GitHub Support may be needed for eligible cached data
removal; no support contact or deletion of run logs is authorized by this change.

## 2026-10-24 — Credential naming and the failed local run

The original application used the initially supplied spellings
`adzuna_APR_key` and `adzuna_app_ID`. The actual local setup supplies
`ADZUNA_API_KEY` and `ADZUNA_APP_ID`. The application failed before making any
Adzuna request, and its deliberately redacted error concealed which stage failed.
Both the application and GitHub workflow now use the actual uppercase names.
Tests exercise the command with synthetic uppercase credentials so the same
mismatch is caught without reading or displaying real credentials.

Adzuna request exceptions can include a URL containing authentication parameters.
The command therefore reports exception types without dumping exception messages
or tracebacks. This protects credentials at the cost of less detailed diagnosis.
Never enable HTTP debugging or log full request URLs to investigate failures.

## 2026-10-24 — Search and relevance

The proof of concept uses explicit title keywords and listing dates. No LLM or
Jev is called: the current ranking rule is a deterministic word match, rather
than a repeated semantic judgment. If candidate-specific suitability assessment
is added, that is a separate design decision requiring labelled examples.

A live search returned an investment-banking recruiter role among finance jobs.
Configurable title exclusions now remove recruiter and recruitment-consultant
titles. These checks prove only that the configured words match. They do not
prove that every retained vacancy is suitable, or that every excluded vacancy
is irrelevant. For example, a software role at a financial employer can still
appear. Recipients review the full advert; candidate-specific screening remains
outside the current scope.

## 2026-10-24 — History and delivery

Only emailed shortlist entries are added to history. Keys use Adzuna IDs and,
when employer/title/location are available, a normalized combination of those
fields. This catches some reposts but can hide distinct vacancies with identical
details. The current user preference is to suppress previously emailed jobs.

History stays local until migrated, then the GitHub workflow commits it to the
default branch. Public repository history is public. No credentials or recipient
addresses belong in the history file. Scheduled runs are serialized within that
workflow; independent local runs are not coordinated with GitHub or each other.

Gmail accepting a message is not proof of inbox delivery. There is no transaction
covering both Gmail and history storage, so failure after acceptance can cause a
repeat on retry. Partial recipient acceptance can do the same. The current
history file write is not crash-safe; interruption while writing can damage the
file, and invalid history causes the next run to fail rather than silently reset.
Do not run simultaneous local send commands. These are accepted proof-of-concept
limitations, not guarantees of exactly-once email delivery.

Automated tests establish preview/send/history behaviour with simulated services.
They cannot establish live Gmail delivery, Adzuna coverage, GitHub write permissions
or a particular recipient's job suitability. Each deployment still needs a live
preview, a deliberate send and confirmation that history persists successfully.

## 2026-11-16: external-model agent execution uses CLI

The optional manual agentic ranker uses Copilot CLI with its model supplied by
`engine.model` from configuration. With gh-aw v1.2.2, putting the dynamic model
expression in `engine.env` caused the generated sandbox command to exclude it.
Keep the provider credentials in the proxy-owned environment, but do not restore
that redundant model environment override. Qwen SDK discovery also failed on
missing supported-endpoint metadata; changing models alone did not repair it.

Live run 43939683674 completed the CLI ranking and independent output validation.
Earlier execution copied JSON booleans into Python source and failed. The task
now explicitly asks for direct JSON, with bounded requests, time and retries.
The successful agent still created a scratch script, so those prompt constraints
are instructions, not enforced capability restrictions. The validator checks IDs,
hashes and quotations, not suitability or compliance with every instruction.
This remains a manual experiment; daily email delivery stays on Jev.

## 2026-11-17: numbered reports and independent permanent archives

Canonical snapshots and model receipts keep their replay formats. A separate
report writer adds run-local fetched numbers and email positions to derived JSON,
saves the body without recipient headers, and records prepared, accepted and
history-saved stages. It cannot prove inbox delivery. Reporting errors never
repeat email; a later Actions step publishes available evidence or an incomplete
run notice. Previously completed runs cannot gain a new job summary retroactively.

The archive runs after delivery in a separate workflow, uses default-branch code
and accepts only approved data filenames from same-repository/default-branch
sources. Downloads have timeouts and bounded transient-error retries. Immutable
per-run files and hashes make repeat copies safe; publication retries preserve
intervening history commits. Failed archiving is a visible separate Action, not
currently a Cloudflare notification. Artifact expiry and queue limits can still
leave gaps, so failed copies need recovery while source artifacts remain available.

The morning code gate permits only recognized evidence paths and ordinary docs
after tested code. Prompts, agent definitions, configuration and executable files
still require passing tests. Filename checks and hashes establish provenance and
unchanged bytes, not absence of sensitive free text or semantic correctness.

## 2026-11-18: readable archive folder times

Folder names use the source run's creation time in configured London time,
with GMT/BST distinguishing winter and summer, rather than the later archive
job's time. The manifest retains the UTC timestamp and GitHub run ID. Replay
finds that ID in manifests instead of assuming it is the directory name.
Existing evidence and old numeric names remain compatible. Same-second runs
get a run-ID suffix instead of sharing a directory or overwriting data.

## 2026-11-26: search failures must not prevent recovery

An accepted failure-notice email previously marked the date delivered, causing
later manual recovery to skip with a green workflow. Failure notices now leave
successful-delivery state unchanged. Explicit send-again mode bypasses only the
date guard, preserving vacancy deduplication. JSearch retries transport/server
failures twice after two-minute waits, not subscription or schema failures.
Offline regression tests verify retry bounds and recovery; they cannot prove
provider availability or billing treatment. A malformed individual vacancy
still rejects the batch with a safe reason code; handling such rows separately
remains a potential follow-up rather than silently discarding jobs.

## 2026-11-26: make Jev context rejections visible

Exa enrichment increased input size, but the original adapter persisted only
HTTP 400 and hid the provider's context code. The adapter now recognizes the
documented `max_tokens_exceeded` code, logs a plain-language explanation and
keeps safe batch sizes in receipts. The existing Actions summary publisher
includes those diagnostics. Other HTTP 400 responses are not labelled as
context errors. Provider bodies are never persisted or echoed. Offline tests
verify code recognition, redaction and run-page publication; they do not prove
that any future batch fits the context window. Ten-vacancy batching reduces
size but is not a token-budget guarantee, so unusually long batches can still
fail visibly.

## 2026-11-26: isolate malformed JSearch vacancies

Run 45776261953 failed with `incomplete_vacancy`: one missing required field
caused the parser to reject the entire search response before Exa or Jev ran.
The response body was not retained, so neither the offending field nor the
number of otherwise valid records can be reconstructed. The parser now logs
the row index, fixed field names and reason, skips that row, and retains other
complete records. Returned/accepted/rejected totals are logged. An entirely
invalid nonempty batch remains a visible failure, while an empty valid jobs
list remains a successful search with no results. Invalid rows do not trigger
paid retries. Offline mixed-response tests protect this boundary. This does
not establish that the earlier 06:30 failure had the same cause.

## 2026-11-26: bounded review of provider-boundary brittleness

An independent read-only review reproduced invalid optional salary currency or
period types crashing the salary screen, and malformed URLs escaping Exa's
fallback before the request. These now become unknown optional metadata or a
skipped enrichment target, respectively. No missing pay or location is inferred.

Jev now halves a batch only for the provider's documented context-limit code.
Every attempt still counts against `ranking.max_calls` and the existing elapsed
limit; individual-vacancy overflow or exhausted budgets remain visible failures.
Unknown model failures do not silently fall back to rules or send partial results.
The workflow timeout is twenty minutes to accommodate configured JSearch waits
and the existing ranking time limit. Offline tests prove recovery and budget
bounds; they do not guarantee remote-service availability or correct suitability.

## 2026-11-30: action weekly-review findings using the owner's preferences

The owner accepts explicit third-party salary estimates when employer-stated
pay is absent, applying the same £50,000 cap. This supersedes the merged weekly
report's recommendation to ignore estimates. Jev's existing salary question
now expresses that preference; Python copies supplied estimated figures and
labels them third_party_estimate in JSON and the email. It does not invent pay.
Employer-stated salary wording takes precedence when both appear.

Actual workplace wording overrides conflicting provider location metadata;
ambiguous conflicts need review. Saved Jersey evidence motivates this change.
The trial candidate profile included the absence of a British passport and
permanent UK work rights; current permission, expiry and sponsorship needs are
unknown. A light check inside existing suitability classification was tested,
then withheld after a potential false negative. Active work-rights handling
remains unchanged pending clarification, as recorded below.

The archive audit found work-rights/sponsorship wording in 20/494 unique fetched
IDs and 5/105 accepted-send shortlist IDs (17–30 November). Counts cover saved
text only and do not establish employer policies for silent adverts. See the
2026-11-30 work-rights report and CSV. Offline tests verify salary extraction,
priority and labels. Revised semantic prompt behaviour has not been live-tested;
no new job-provider, Exa or Jev calls, email or delivery-state changes were made.
Weekly-review source-diff generation is requested on PR #4, not yet deployed.

### Deployment decision after the live comparison

2026-11-30: three live Jev calls on seven saved adverts supported the location
correction and retained the intended estimated-pay exclusion. The combined
work-rights/profile revision dropped a plausible Accounts Payable role and was
not validated. The owner accepted publishing location and salary changes only.
The active candidate profile and work-rights wording remain as before; known
passport/permanent-status facts and further clarification are recorded in
DEFERRED_WORK.md. Trial policies and receipts are evidence, not active settings.

## 2026-11-30: finish the weekly review before deployment

PR #4 uses the owner's personal Copilot token, passed only to the reusable
review workflow. A credential-free verification job checks the proposed patch
and tests before a separate writer opens a pull request. The review never
merges proposals into daily operation. Final review reproduced a header mismatch
that let a patch declare config.toml while targeting a workflow; both actual
file headers now must agree with the declared allowed path. Regression tests
cover mismatches, missing headers and permitted new test files. Strict gh-aw
compilation and real archived-week inventory were checked locally. Missing
Thursday evidence correctly marks the inventory incomplete. Runtime Copilot
authentication, report publication and ntfy delivery require the first deployed
manual run and are not established by these offline checks.

The initial deployed dispatch 46468771272 failed before execution because the
compiled conclusion job requires issues:write, absent from the caller. The
caller now grants that permission to the reusable workflow; the inference job
retains read-only permissions. Code checks now include a skipped weekly-call
permission contract, causing GitHub to validate the nested graph without paid
inference. Compilation alone did not catch this caller/callee mismatch.

The second deployed run authenticated and made model calls, but Python3 and
compound shell commands were denied by overly narrow bash tool declarations.
Repeated attempts consumed its 24-turn limit before producing a review. The
authored tools now explicitly allow python/python3 argument families and the
read-only cat/head/cd command families. The prompt discourages command chains
and retry loops; the same 24-turn and 12-minute ceilings remain. That run also
proved the alert route is unconfigured in GitHub (NTFY_URL/NTFY_TOPIC missing);
Cloudflare secrets are not inherited. This must be supplied by the owner.

Manual run 46470691476 then completed inventory, Copilot review, independent
patch verification (225 tests) and publication, creating PR #5 with a report,
prompt proposal and regression test. The proposal was not merged. Reported
AWF usage was 48.66304 AIC, an estimate rather than the owner's native Copilot
credit counter. Ntfy delivery remains explicitly deferred by the owner.

## 2026-11-30 — Bounded weekly review memory

The weekly review now separates owner-approved lessons and protected real cases
from unapproved prior review excerpts. A deterministic Python builder includes
current policies once and compact latest-week decisions, with explicit omissions.
Already-published same-week reports are included on repeat runs so the reviewer
does not rediscover today's recommendations. Six prior excerpts are the maximum,
not six weeks of full adverts. New settings live in config.weekly-review.toml.

The bundle has a character cap. An indexed reader separately limits unique
adverts and cumulative returned text with locked accounting for parallel calls.
The assembler remains cohesive at roughly 340 lines: validating settings,
selecting saved evidence and rendering its bounded derived bundle. Retrieval and
publication acknowledgement checks are separate modules. Daily fetching, Jev,
email and state writers are unchanged. No new dependencies are required.

Before publication, a separate job verifies exact quotations and explanations
for accepted lessons and each included review against the original bundle and
fingerprint. This establishes source linkage, not comprehension. A reviewer can
still quote correctly and recommend a bad change. Protected examples and owner
review mitigate that risk; no automatic merge is allowed. Reader usage is saved
with the report, but agent tools remain broad enough to read other repository
files, so neither accounting nor the bundle cap proves a global token/cost cap.

Offline readiness: 238/238 Python tests passed, coverage 89.79% against the
unchanged 85% minimum. The actual 23–27 November archive produced 226 indexed
vacancies, eight protected cases, one prior report and an explicitly limited
bundle below 40,000 characters. Missing-source, budget, duplicate, parallel-read,
path and acknowledgement failures are covered. Local source-reader and
acknowledgement wiring were exercised without model/provider calls or email.
Live Copilot execution remains to be verified after publication. Existing
12-minute/24-turn limits and independent patch checks stay in place. Failures
appear in Actions; Ntfy delivery remains unavailable until the owner supplies
and tests its separately deferred repository secrets.

### 2026-11-30 — Live quotation-check correction

Run 46511268302 completed inference but verification rejected an accurate
accepted-lesson quote because Markdown wrapped the sentence across two lines.
The agent returned the same words on one line. The comparison now normalizes
whitespace on both source and quote, preserving words, case and punctuation.
The regression test uses a wrapped source and unwrapped quote; fabricated words
remain rejected. Reusing the saved draft avoids another model call. The review
correctly identified already-resolved recommendations and proposed no code edits.

### 2026-11-30 — Artifact transfer recovery

The quotation fix passed against the saved draft. The first verification retry
then failed before checking it because GitHub's inventory-artifact connection
reset (ECONNRESET). A second failed-jobs-only retry passed verification without
repeating Copilot. Weekly downloads now share a small composite action allowing
one retry after a configured 20-second wait. Final failure still fails the job
and invokes its existing alert. Code checks exercise a real upload/download of
the nonsecret weekly settings file and compare its contents, without inference
or provider calls. This verifies normal transfer wiring, not a guaranteed live
recovery from every GitHub outage. Uploads, inference and PR publication retain
their existing failure handling; no blanket rerun can duplicate model spending
or PR creation.

## 2026-12-05 — Cloudflare weekly-review route

The existing Worker now optionally dispatches WEEKLY_WORKFLOW at WEEKLY_TIME
on Saturdays in its configured timezone. Unlike daily dispatch, it sends no
email-mode input and does not check daily delivery state. Existing retry limits
apply; exhausted weekly dispatch attempts an Ntfy alert and fails visibly.
Offline tests cover GMT/BST, ignored Sundays, request shape and exhausted retry
alerting. No provider, model or notification service was contacted. Live Worker
code/settings deployment and retiring the native GitHub schedule remain pending
owner dashboard setup. The weekly route does not add a completion watchdog.

## 2026-12-05 — Complete weekly digest and unattended report publication

PR #7 had complete archive evidence for all five days, but the 40,000-character
reading cap omitted 109/319 summaries, including all 71 Friday vacancies. The
generic PR body incorrectly described this as missing evidence. The owner
clarified that the intended scale was 40,000 tokens or words. We use a directly
measurable 40,000-word initial-bundle cap. The complete real bundle is 6,396 words
and 52,874 characters, including 319 summaries, policies and historical context.
All saved descriptions total 1,790,712 characters; they are not bulk-included.
Targeted full-advert retrieval retains its separate limits. Actual model token
counts and semantic comprehension are not proved by these word/character counts.

The builder now fails with required size if a complete digest cannot fit, instead
of favouring earlier weekdays. Manifest/report fields distinguish missing or
invalid archives from older-context reading limits. Report-only results commit
only the dated Markdown/context files to main, rebasing over newer daily history.
A nonempty validated patch still uses a separate PR and is never auto-merged.
Unchanged report publication is a successful no-op. Report context JSON joins
Markdown in Code checks' path exclusions, preventing unnecessary report-only
checks; code and prompt changes still trigger them. This avoids needing another
credential just to save unattended reports. Branch protection or a conflicting
push can still block publication and must remain a visible failure/alert.

Offline validation exercised the actual publisher shell with fake Git/GitHub
commands: report-only targets main and never calls PR creation; material changes
target a proposal branch and create a PR. No model/provider call, real push or
email occurred in those tests. Regression tests cover oversize failure and the
distinction between archive completeness and shortened historical reading. The
real archive replay includes every weekday and all 319 summaries. The already
created PR #7 remains an older limited review; it was not rerun or merged.

## 2026-12-07 — Dispatch rejected by a locally changed API version

Cloudflare logs show the correct weekday cron fired at 06:30, but GitHub returned
HTTP 400. Local uncommitted Worker edits had changed X-GitHub-Api-Version from
2026-03-10 to 2028-03-10. A public unauthenticated repository GET reproduced 400
for 2028 and 200 for 2026; /zen accepts both and is not a useful version test.
The local header is restored and the request-shape test now checks the pinned
version. Another local retry-delay validation edit is preserved unchanged.
Owner subsequently confirmed correcting the deployed header to the 2026 version.
No workflow dispatch was performed by the agent; live recovery still needs verification. Recovery/history
reads use the same header, so the bad version can affect those requests too.
The supported header was already correct in committed main: this is not a new
GitHub cron defect. The copied deployment and next run need verification.

## 2026-12-07 — Delivery reporting, receipt recovery and role exclusions

The owner approved prominent intentional-skip reporting, the weekly report-data
code-gate correction, history persistence recovery and exclusion of recruitment/
primarily-sales roles. Explicit skip reports now precede guard returns and produce
Actions notices; intentional skips do not require nonexistent advert artifacts.
The code gate permits narrowly named weekly context JSON and boundedly waits for
pending checks, but never authorizes failed/untested code. Immediate GitHub-job
Ntfy failure alerts complement the existing Cloudflare watchdog.

A dedicated delivery_history module owns local accepted-state writes, receipt
recovery and bounded state-only Git publication. It remains cohesive at around
400 lines: all operations establish or preserve the same delivery decision; it
contains no search, ranking, rendering or SMTP implementation. The command
coordinator stays responsible for ordering and delegates persistence. This is an
architectural review of the size signal, not a reason to split it mechanically.

The before/after-SMTP receipt distinguishes unknown submission, accepted bulletin
and accepted provider-failure notice. Acceptance is recorded independently before
state publication. Recovery uses trusted same-day Actions evidence and fails
closed on uncertainty unless the owner explicitly overrides it. State publication
retries/rebases data-only changes; application-code changes abort instead of
bypassing verification. A complete mocked flow restores lost remote state from an
accepted receipt and proves the next send guard prevents another SMTP call. This
cannot eliminate a crash between Gmail acceptance and durable receipt upload or
guarantee inbox delivery. Those gaps are explicit in docs/DELIVERY_RELIABILITY.md.

The new shared occupation gate runs before every ranker, including active Jev.
It excludes exact recruitment/executive-search titles without banning investment
research, portfolio selection, sales ledger work or finance jobs advertised by
agencies. Jev's active policy rejects predominantly sales/cold-calling duties.
No paid Jev evaluation has been run; static policy tests do not prove semantic
judgment accuracy. Accepted owner lessons were updated for weekly review memory.

Validation uses offline mocks and saved inputs only. SMTP authentication rejection
has a safe, prominent message; neither Google responses nor passwords are logged.
The agent has not tested live credentials, sent a notification/email, called a paid
provider/model, changed repository protections or redeployed Cloudflare. Publishing
and GitHub CI will be checked separately; first live receipt recovery remains to
be observed. The independent “Worker never ran” alarm is still deferred.

Independent review additionally caught preview/test missing-receipt ambiguity and
same-run retry ID reuse. Preview/test runs now leave explicit normal-non-submission
evidence. Missing receipts can be cleared only when GitHub shows the search step
never executed. Same-run daily retries block with fresh-dispatch instructions;
this avoids rereading no receipt under a reused ID or artifact-name collisions.
The final offline suite passed 268/268 tests before publication, including
saved-acceptance recovery, uncertain SMTP, auth rejection, gate waits, role
boundaries and skipped-attempt evidence. Coverage remains above its unchanged
85% threshold. First live receipt transfer/recovery and notification delivery
are still unverified; GitHub's normal CI is checked after the push.

## 2026-12-12 — Targeted weekly advert checks (approved design and plan)

The daily Exa request will become a shared `fetch_contents` function in
`jobs_bot/exa_contents.py`; daily enrichment keeps its existing behaviour.
One new `jobs_bot/weekly_advert_fetch.py` command will resolve a saved C/P
reference through the existing archive reader, ask Exa for that saved URL, and
save the question, date, text and outcome. It permits at most 20 attempted pages,
including failed calls, and never retries automatically. A locked journal charges
each attempt before requesting it. Individual and total text limits bound output.

The weekly source workflow will receive EXA_API_KEY through the existing repository
Secret scoped only to an `investigate-advert` MCP script tool. General agent
network permissions stay unchanged. The tool uses trusted code/settings/evidence
copied before inference to a runner directory outside the editable checkout.
Only its bounded journal and returned text leave that directory; its only API
destination is Exa. The journal is evidence/accounting, not a repository change. Its generated lock
file will be regenerated with the pinned compiler, not edited by hand. Retrieved
text will travel with the draft artifact and into the existing dated context JSON.
Current pages are supplementary evidence, not proof of their wording on email day.
Missing pages must identify the question left unanswered, not imply no requirements.

The inventory will distinguish a valid daily bulletin from an ambiguous additional
empty legacy attempt. Integrity failures and missing original bulletins remain
visible. Reports must explain actual omissions and terms such as unassessed.

Plan: (1) shared Exa request and mocked tests; (2) indexed weekly retrieval,
locked accounting, persistence and failure tests; (3) inventory regressions;
(4) workflow/prompt/publication wiring; (5) offline coverage and strict compilation.
No new dependencies, paid test calls, emails, daily-policy changes or archive
rewrites are part of this work. Estimated maintained diff: 260–370 lines; reuse
reduces duplicated networking. Production totals will be reported after checks.

The Exa credential and budget journal stay outside the agent sandbox. The tool
receives only an indexed reference and question; it does not accept arbitrary URLs
or commands. The compiler approved the newly referenced EXA_API_KEY after this
review; no new external actions or redirect destinations were introduced. Source
code and evidence copies are made before agent edits. This narrows credential
access but does not prove the agent interprets the returned text correctly.
Tests prove accounting, format and integration contracts, not whether Copilot's
interpretation is right or an advert is complete.

Verification on 2026-12-12: 282/282 offline tests passed; combined statement/branch
coverage was 89.79%, above the unchanged 85% minimum. Both agent workflow sources
compiled with strict pinned v1.2.2. The exact trusted-copy setup and Copilot tool
wrapper were exercised with the actual 340-case weekly index and a fake Exa
response. All five saved bulletins passed inventory checks; the legacy empty extra
remains explained separately. A focused review caught failure-time journal loss;
the draft artifact now uploads even after agent failure, with a wiring regression
test. Existing historical reports and archives are unchanged. No Exa/JSearch/Jev,
Copilot inference, email or notification was called during this verification.
First live tool execution remains to be observed on GitHub; compilation and mocked
execution do not establish remote service availability or review quality.

## 2026-12-12 — Record why vacancies never reached Jev

The weekly review could not explain 94 unassessed vacancies because each
removal was only logged to expiring Actions output. The code that removes a
vacancy now records it: `screen_jobs` (title word, salary cap) and
`prepare_candidates` (already emailed, repeated in the same run, malformed).
`_select` attaches the list to the ranking receipt, `record_run` copies it into
`report.json` with fetched numbers, and the weekly digest shows the reason.
Records are written by the deciding code, not reconstructed later, so they
describe the real decision. Runs before this change say "reason not recorded";
a new run's unassessed vacancy with no record says "unexplained", keeping any
remaining gap visible. Selection itself is unchanged.

## 2026-12-12 — Two-tier weekly review: light verdict for all, 50 read in full

Copilot previously read about 4 full adverts and summary lines for the rest,
which could not support a conclusion about the whole week. Reading all 340
full descriptions (about 1.4 million characters) would not fit one agent run,
and a second model was rejected as extra complexity. Identical listings with
the same daily decision now share one verdict (340 vacancies became 243 in
the 7–11 December archive). Every group gets a light verdict from a summary
line that adds employer, location, Jev's margin and short extracts around
requirement words; extracts prefer the provider's text because 5 of 340 Exa
pages put site search filters ("Experience Level (years)") next to keywords.
`weekly_sample.choose_deep` picks 50 for full reading: title-rule removals,
missing Exa text, salary close calls, 10 random controls seeded by the review
Monday, then Jev's smallest suitability margins. Choosing by uncertainty alone
would never surface Jev's confident mistakes, hence the controls; ten clean
controls still leave a wide error bound (rule of three: about 30%).
`weekly_context_check.check_verdicts` rejects malformed verdicts but lets a
partial review publish with its missing references listed. A complete count
proves each listing received a judgement, not that each judgement is right.
`weekly_context.py` is now 434 lines; selection lives in `weekly_sample.py` so
the pack builder stays one responsibility (assembling the reading pack).

## 2026-12-12 — Weekly review ran out of turns (run 48962555149)

The first two-tier run stopped at its own `max-turns: 24` setting after 4.3
minutes: "Maximum LLM invocations exceeded (24 / 24)". About 8 turns went on
orientation, 5 on reading deep adverts, 4 on re-reading oversized output and 6
on investigating one advert's historical settings through refused Git commands.
No verdicts or report were written. Time was not the constraint; turns were.
Fixes: `max-turns: 60`; `weekly_context_read --deep` writes all deep adverts
and each run's title exclusions and salary cap to `deep_adverts.md` in one
call; the prompt orders light verdicts first and saves as it goes. The deep
tier for 7–11 December needs about 303,000 characters, so the reading limit
rose from 250,000 to 320,000. "unsupported protocol version" log errors also
appear in successful runs and are not a cause.

## 2026-12-12 — Verbosity review outcomes

- Daily settings: the 29-line inline script in `daily-jobs.yml` became
  `workflow_inputs daily-settings`. It reads only the sections the daily run
  needs, so experiment or agent settings cannot block the email. Before the
  switch, both versions wrote identical outputs from the real `config.toml`.
- Deep sample: unassessed listings without Exa text now fill spare
  "incomplete evidence" places (Jev-assessed ones still come first).
- Copilot's patch limits now exclude every `weekly_*` module and test. The
  old list missed `weekly_sample.py` and `weekly_report.py`, so a proposal
  could have changed how its own sample and report header are produced.
- Copilot instructions were rewritten once (331 to 275 lines) without dropping
  a requirement; the "Context coverage" section is replaced by Python's header.
- Shared configuration checks were measured and rejected: 34 of 185 checks are
  simple one-value rules (about 18%); a shared table would save roughly 15–20
  lines net. The rest validate data shapes or multi-value rules.
- Successful weekly reviews now send an Ntfy message with the report link (or
  the pull-request list when a change is proposed). A failed send only warns.
