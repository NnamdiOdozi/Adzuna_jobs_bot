# Add the Saturday weekly review to the existing Cloudflare Worker

The Worker will trigger two different GitHub workflows: the existing weekday
email and the weekly Copilot review. The new weekly settings do not replace the
daily ones. This guide uses the dashboard because that is how this Worker is
currently deployed. Pushing this repository does not deploy the live Worker.

## 1. Deploy the updated script

1. Open your Cloudflare dashboard and choose the account containing the Worker.
2. In the left menu choose **Compute → Workers & Pages** (some dashboards show
   **Workers & Pages** directly).
3. Click **adzuna-jobs-timer** and make sure you are viewing **Production**.
4. Click **Edit code**, usually in the upper-right corner.
5. Open the main Worker JavaScript file in the editor. Replace its contents with
   the complete contents of [worker.mjs](worker.mjs) from this repository.
   Its dashboard filename can remain `worker.js`; the filename need not match.
6. Click **Deploy**. Return to the Worker's **Settings** tab.

## 2. Specify which workflow gets triggered

Under **Settings → Variables and Secrets**, click **Add** (or **Add variable**).
Choose **Text**, not Secret, and add each of these:

| Variable name | Value |
|---|---|
| `WEEKLY_WORKFLOW` | `weekly-review.yml` |
| `WEEKLY_TIME` | `02:00` |

Save each variable. If Cloudflare offers **Deploy** or **Save and deploy**, use
it to activate the changes. These must be runtime variables, not build settings.

**This is where you name the GitHub workflow.** `weekly-review.yml` is the filename
under `.github/workflows/` in GitHub. It is not the workflow's display name,
"Weekly job quality review".

Keep the existing `GITHUB_WORKFLOW` value **`daily-jobs.yml`**. That still controls
the weekday emails. Keep `GITHUB_REPO=NnamdiOdozi/Adzuna_jobs_bot`,
`GITHUB_REF=main` and `TIMEZONE=Europe/London` as they are. The weekly route uses
those same repository, branch and timezone settings.

No new token is needed if the existing dispatch token has permission to run
Actions in this repository. The existing Ntfy settings handle a weekly dispatch
failure after retries. Never paste a token or private Ntfy topic into the code.

## 3. Add the weekly clock trigger

1. On the same Worker's **Settings** page find **Triggers → Cron Triggers**.
   Some dashboard versions label this section **Trigger Events**.
2. Click **Add**, then **Cron Trigger** if prompted for a trigger type.
3. Choose **Custom** and enter:

   ```text
   0 1,2 * * SAT
   ```

4. Click **Add** or **Save** to create it. Deploy if prompted.
5. Keep all existing weekday cron triggers. Do not replace them.

This expression invokes the Worker on Saturdays at 01:00 and 02:00 UTC. The code
checks London time and triggers the review only at 02:00 London time. The other
invocation logs `dispatch_skipped` and makes no GitHub request. This maintains
02:00 through GMT and British Summer Time. Allow up to 15 minutes for cron
changes to propagate.

## 4. Verify and finish the handover

After the Saturday invocation, open **adzuna-jobs-timer → Observability**. Select
a time range covering it and expand the event. `weekly_workflow_dispatch` should
show `state: accepted`, normally HTTP 204. That proves GitHub accepted the
request, not that Copilot completed the review.

In GitHub open **Adzuna_jobs_bot → Actions → Weekly job quality review**. A new
manually-triggered run is expected: Cloudflare uses GitHub's manual-dispatch API.
Open it to check review, verification and publication. The result should be a
review pull request, not an email. Copilot usage applies.

Once the Cloudflare code, both variables and cron are deployed, disable the
native GitHub Saturday schedule to avoid two independent weekly triggers. Ask
the coding agent to remove only `on.schedule` from
`.github/workflows/weekly-review.yml`, preserving `workflow_dispatch`. Until that
handover is completed, both schedulers remain enabled. Do not leave both enabled
for the next Saturday. Cloudflare does not disable GitHub's schedule itself.

For this missed week, run it manually today: **GitHub → Actions → Weekly job
quality review → Run workflow → Branch: main → Run workflow**. That avoids a
special Sunday exception. The weekly route deliberately ignores Sundays.

## Failures and checks

The weekly route reuses `DISPATCH_RETRY_DELAYS_SECONDS` and
`DISPATCH_TIMEOUT_SECONDS`. With `2,5` and `10`, a retryable error allows three
attempts with waits of two and five seconds. Exhaustion attempts an Ntfy alert
and leaves a visible Worker error. A successful dispatch uses the weekly
workflow's existing downstream failure handling. There is no new completion
watchdog for weekly reviews. If Cloudflare never executes at all, this route
cannot send an alert. An ambiguous failed request can have reached GitHub, so
check Actions before manually retrying.

Offline tests mock GitHub and Ntfy. They check winter/summer timing, Sunday
skipping, dispatch inputs, retries and an alert after exhaustion; they spend no
API credits and send no email or notification. Live dashboard configuration
and next scheduled execution still need verification.

Official references:
[Variables](https://developers.cloudflare.com/workers/configuration/environment-variables/),
[Cron Triggers](https://developers.cloudflare.com/workers/configuration/cron-triggers/).
