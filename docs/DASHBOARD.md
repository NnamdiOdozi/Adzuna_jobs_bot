# Public run-history dashboard

The dashboard turns the existing `archive/` evidence into a browsable website.
Use **Run history** to choose a dated attempt, search its vacancies, see saved
assessments and open its prepared email. Fetched numbers identify search order;
email numbers identify shortlist positions. **Current settings** shows selected
non-secret settings from the build checkout, not historical settings or controls
that change the bot.

The GitHub run and original archive remain the authoritative records. Missing
archive evidence is displayed as missing, not inferred to be a failed search.
Older runs can lack a reason for excluding a vacancy. A selected vacancy is not
proof of eligibility, and Gmail acceptance is not proof of inbox delivery.

## How it stays current

After **Preserve run evidence** finishes, the independent **Publish history
dashboard** workflow checks out the latest default branch, builds the site and
deploys it to GitHub Pages. This also runs when dashboard code or `config.toml`
changes on main. It has a manual **Run workflow** button. Archive commits made
by GitHub's built-in token do not trigger ordinary push workflows, which is why
the completion trigger is used instead.

The daily email does not depend on the dashboard. A failed build or deployment
appears as a failed Actions run; no separate notification channel is added.
The last successful website normally remains available, so check its build time
and latest evidence date. Missing archives or an absent publishing invocation
cannot be diagnosed by this website alone. Rerun the publisher after correcting
the failure; it regenerates the view without changing evidence or sending mail.

## Local use

Python 3.11+ is the only build dependency. From the repository root:

```bash
python -m jobs_bot.dashboard --output /tmp/adzuna-dashboard
python -m http.server 8000 --bind 127.0.0.1 --directory /tmp/adzuna-dashboard
```

Open `http://localhost:8000` in your browser, then press Ctrl+C in the terminal
when finished. A local server is needed because vacancy details load from
separate JSON files. Building uses saved evidence only: no job-provider, Exa or
Jev requests, no email, and no history writes. Output must be outside the source
tree. Rebuilding replaces generated dashboard files, not source evidence.

## GitHub setup and verification

Under **Settings → Pages → Build and deployment → Source**, select
**GitHub Actions**. Under **Actions → Publish history dashboard → Run workflow**,
choose **main**, then **Run workflow**. The successful deployment provides the
website address. Its latest evidence should match the newest archive on main;
open a run and compare its selected count and email with the original files.

Only the generated dashboard directory is uploaded, never the repository tree.
Settings use an explicit list of display fields; credential files are not read.
Adverts and email bodies are displayed as text, so embedded HTML cannot execute.
The site makes no external advert requests and uses no external scripts or fonts.
It is public: publish only evidence already approved for the public archive.

Offline tests check exported fields, joins, missing evidence, invalid JSON and
HTML injection handling. These checks do not prove model decisions are correct
or that GitHub Pages is available. Live publication must be verified separately.

Verified on 2026-12-21: 306/306 Python tests passed, with 89.89% overall
coverage. The five dashboard tests are included in that total. An offline
JavaScript check exercised run selection, vacancy search, shortlist filtering
and failed detail loads against saved evidence. GitHub Code checks and Pages
deployment both succeeded for commit `0f0adbf`. The live page and latest detail
file returned HTTP 200, showing 30 archived attempts and 65 fetched / 8 selected
vacancies for 21 December. Browser appearance has not been visually verified.

On 2026-12-23, two publications built and uploaded the site, but
`deploy-pages@v4` reported zero artifacts while GitHub's REST API listed the
uploaded `github-pages` artifact. A fresh retry reproduced the failure. Updating
`upload-pages-artifact` and `deploy-pages` together to v5 allowed the next
deployment to succeed (run 51340147192). The live site returned HTTP 200 and showed the
three-year experience setting and 23 December evidence. This establishes that
the updated pair published successfully, not the exact underlying GitHub cause.

On 2026-12-24, run 51439917728 showed the failure was not fully resolved.
Its first attempt found no artifact immediately after upload. Rerunning the job
then found two artifacts with the same name. Later REST listings confirmed the
uploads existed, but do not establish why the deployment service missed them.

Each publication now uploads under a name containing its run ID and attempt
number, so reruns cannot select earlier uploads. If publication fails, the
workflow waits 30 seconds and retries the official deployment action once,
without uploading again. Each deployment has a four-minute limit within a
12-minute job limit. The summary names both outcomes and the job fails if
neither succeeds. The second attempt repeats the full deployment action, so
it may repeat deployment creation if the first attempt failed after creation.
The static dashboard can safely be published again; daily delivery is separate.
Verification: commit `f46996e` passed all 332 offline Python tests at 88.98%
coverage, plus four publication-outcome checks. GitHub Code checks passed.
Dashboard run 51543789761 published successfully on both attempt 1 and a deliberate
rerun (attempt 2). The rerun used `github-pages-51543789761-2` and did not encounter
the previous duplicate-name error. The public dashboard returned HTTP 200.
Neither live attempt needed the delayed retry, so that recovery branch has only
been checked offline. These results do not guarantee GitHub service availability.
