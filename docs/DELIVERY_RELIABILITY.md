# Delivery controls and recovery

Cloudflare starts the daily Actions workflow. GitHub checks tested-code evidence,
restores any accepted delivery receipt from earlier that day, then runs the bot.
The bot either records an intentional skip or searches, ranks and submits through
Gmail. Acceptance evidence is uploaded separately from the subsequent Git history
push. The Cloudflare script is unchanged by this update; no dashboard redeploy is
needed for these Python/workflow changes.

## A skipped send is a successful guard, not a truncated search

If today's delivery is already recorded, the bot writes
`state: skipped_already_sent` in the run report and displays **Email already sent
today — no new email** in the summary and an Actions notice. No provider or model
is called. Expected empty candidate/assessment artifacts are not uploaded, avoiding
misleading missing-file warnings. A non-send weekday has its own explicit reason.
Weekly inventory does not demand advert snapshots or an email body for a skipped
attempt, but a day containing only skipped attempts is not proof that its original
bulletin evidence was archived.

## Code checks still protect delivery

The gate now recognises only dated `reports/weekly/YYYY-MM-DD.context.json` files
as report data, matching Code checks' exclusions. Arbitrary JSON, source code,
configuration and prompts remain protected. It waits up to the configured 120
seconds for pending/missing checks, polling every ten seconds. An in-flight API
request can add its own timeout to that bound. Failed checks remain blocked and
produce a prominent explanation and failure notification.

A failing code push can therefore still stop delivery. This is intentional: we do
not silently run untested or older code with different policies. Prefer code PRs
whose checks pass before merging. Branch protection has not been changed because
blanket write restrictions can also block automated history/report commits.

## An accepted email whose history push fails

`delivery-receipt/receipt.json` is a small independent Actions artifact, without
recipients, credentials or the email body. It records the run, commit, London date
and submission state:

| State | Meaning for recovery |
|---|---|
| `not_submitted` | No normal bulletin was submitted (includes preview/test); a normal attempt may proceed |
| `submission_unknown` | Submission may have happened; normal automatic resend is blocked |
| `accepted` | A normal bulletin was accepted; restore its date and vacancy keys |
| `failure_notice_accepted` | A provider-failure notice was accepted; a later bulletin is still allowed |

The workflow uploads this receipt even when the search/send step fails. Before a
new normal send, recovery checks bounded same-day runs from this repository's
main branch. It validates run/commit/date, artifact provenance, redirect hosts and
ZIP size. Accepted evidence restores history before the bot's daily guard runs.
Missing or unreadable evidence is not treated as proof that no email was sent.

History publication retries twice after the initial attempt, waiting two and five
seconds. It rebases only known data/documentation changes. It never force-pushes
or pulls untested application changes into an already-verified job. Conflicts or
exhaustion fail visibly, leaving the separate receipt available for recovery.

This is not an exactly-once delivery guarantee. Gmail can accept a message just
before the runner terminates or loses its receipt upload. Recipient refusal can
also leave partial/unknown delivery. Normal recovery blocks uncertainty; inspect
the original run and inbox before choosing **send-again-today**, which explicitly
overrides that uncertainty and the daily send guard. It still filters saved jobs.
Use **Run workflow** to start a fresh recovery/send attempt. For daily sends,
**Re-run failed jobs / Re-run all jobs** is deliberately blocked: it reuses a run
ID and may collide with the earlier receipt artifact. A fresh dispatch can safely
inspect the earlier run. Preview/test attempts leave explicit non-delivery
receipts; a failed code gate with a demonstrably skipped search is also recognised
as non-submission. Missing evidence after an executed search remains unknown.
Recovery currently examines same-day evidence within configured run/size limits,
not an unlimited historical inbox reconciliation.

## Failure notifications

A failed daily job now attempts an immediate Ntfy notification using repository
Actions secrets `NTFY_URL` and `NTFY_TOPIC`. Missing settings or a failed alert are
visible job errors. These are separate from Cloudflare's secrets. No secret values
were inspected or notification sent during development. The existing 07:00
Cloudflare watchdog remains a second check, not proof of inbox delivery. If the
Worker never executes, it cannot raise its own alarm; independent monitoring
remains deferred. GitHub/Ntfy outages can still prevent the immediate alert.

## Gmail app-password maintenance

The app name is a label, not an extra authentication factor or a restriction to
one executable. The actual login uses the sender's Google account and app
password. Google revokes app passwords when the Google Account password changes.
Keep two-step verification enabled and do not revoke this app password unless
you are replacing it.

After a Google password change or app-password revocation:

1. In the sender's Google account, find **App passwords** under its security and
   two-step verification settings. Create a replacement for this bot privately.
2. On GitHub open **Adzuna_jobs_bot → Settings → Secrets and variables → Actions**.
3. Edit repository secret **GMAIL_APP_PASSWORD** and save the replacement.
   Confirm **GMAIL_SENDER** is that same account. Do not put the password in code.
4. Use the existing sender-only **test** mode if you want an end-to-end mail test.
   It sends only to the sender and leaves normal history unchanged, but it does
   make live provider/model requests. No such test was run in this work.

Authentication rejection now explicitly says Gmail rejected login and that no
email was submitted. Retrying the same rejected password is not recovery. The
workflow cannot prevent Google account restrictions or guarantee inbox placement.

Official help: [Google app passwords](https://support.google.com/accounts/answer/185833).

## GitHub dispatch-token maintenance

Check its configured expiration yourself at **GitHub profile → Settings →
Developer settings → Personal access tokens → Fine-grained tokens**. Set a reminder
before expiry. Fine-grained tokens can have an expiry or no expiry, subject to
organisation policy; “they always expire” is inaccurate. The agent did not inspect
the token or change its permissions. On replacement, update the Cloudflare
`GITHUB_DISPATCH_TOKEN` Secret and deploy; GitHub Actions' built-in token is a
separate credential. See [GitHub credential types](https://docs.github.com/en/organizations/managing-programmatic-access-to-your-organization/github-credential-types).

The automated commands are `python -m jobs_bot.delivery_history --recover` before
sending and `python -m jobs_bot.delivery_history --persist` afterwards. The Actions
wrapper supplies DEFAULT_BRANCH and GitHub's built-in repository/run identifiers
and token. They require no new installed packages. Normal local `python -m
jobs_bot` does not query Actions receipts; it uses local history as before.

JSearch now permits five retries after the initial request (six attempts maximum),
with two-minute waits. Only transient failures retry; authentication/other permanent
errors still fail immediately. The workflow limit is 35 minutes to accommodate
up to 16 minutes of JSearch timeouts/waits, then ranking and recovery overhead.
Cloudflare dispatch and Git-history publication have separate retry settings.
Recruiting work is excluded; internal HR/finance work is not a blanket exclusion.
