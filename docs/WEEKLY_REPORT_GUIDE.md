### How to read this report

- **What this review does.** Copilot checks last week's daily emails for decisions the bot may have got wrong. It cannot change the bot. A proposed fix arrives as a pull request for your approval.
- **Light verdict.** Copilot judged the job from a one-line summary and short quotes around words such as "experience", "degree" and "salary".
- **Deep verdict.** Copilot read the full saved advert. Python chooses about 50 jobs: the bot's closest calls, jobs with missing advert text, title-rule removals, salary close calls and 10 random checks.
- **Verdict labels.** `supported`: the daily decision looks right. `possible_mistake`: the evidence suggests the bot got it wrong. `insufficient_evidence`: the saved text cannot settle the question.
- **Unassessed.** The job was never sent to Jev for a suitability decision. The reason shows where it was recorded. Runs before 12 December 2026 did not record reasons.
- **Protected example.** A real past job whose correct treatment you approved. A proposed change must not reverse it. **Watch example.** A real past job with an open question. Copilot monitors it but does not treat it as settled.
- **Recommendations.** Each item is one of: a decision for you, a watch example to add, a check for next week, or a code or policy change.
- **Material findings: yes** means that a code or policy change is proposed as a pull request.
