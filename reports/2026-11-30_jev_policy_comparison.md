# Jev policy comparison — 2026-11-30

Three successful live Jev calls used the same seven saved, previously enriched vacancies.
The first compares committed main policy/profile; the second uses the proposed local
location, estimated-pay and work-rights changes. A third tests additional wording
distinguishing routine right-to-work checks from permanent-status requirements.
No JSearch, Exa, email, delivery-history update, commit or push occurred.

| Vacancy | Committed policy | Proposed policy | Additional routine-check wording |
|---|---|---|---|
| Private Bank and Wealth Management Graduate Programme 2027 Jersey | strong_fit; selected | unlikely_fit; not selected | unlikely_fit; not selected |
| Commercial Finance Graduate: 2-Year Rotational Programme | strong_fit; not selected | strong_fit; not selected | strong_fit; not selected |
| Future Finance Graduate Programme | strong_fit; selected | insufficient_information; not selected | insufficient_information; not selected |
| Investment Internship | strong_fit; selected | insufficient_information; not selected | insufficient_information; not selected |
| Accounts Payable Administrator | possible_fit; selected | unlikely_fit; not selected | unlikely_fit; not selected |
| Graduate Business Administrator | possible_fit; selected | insufficient_information; not selected | possible_fit; selected |
| Graduate Finance Assistant | strong_fit; selected | strong_fit; selected | strong_fit; selected |

## Findings and limits

- The Jersey vacancy changes from strong fit to unlikely fit in both revised variants,
  consistent with the requested actual-location check.
- The £63k–£77k third-party predicted-pay programme is above_cap in all variants.
  Its exclusion agrees with the owner’s acceptance of supplied estimates under the cap.
- Explicit no-sponsorship/programme-duration roles become insufficient_information.
  Current visa/expiry/sponsorship needs remain unknown; these are withheld for review,
  not evidence that the recipient cannot legally work.
- The Accounts Payable Administrator falls from possible_fit to unlikely_fit and stays
  there after additional routine-check wording. The saved advert has routine UK
  right-to-work wording and prior purchase-ledger/accounts experience requirements.
  No permanent-status requirement is stated. This is a potential new false negative;
  the choice result does not identify which requirement caused the change.
- Graduate Business Administrator returns to possible_fit with the refined wording;
  Graduate Finance Assistant stays strong_fit throughout.

The first revision would select one of seven jobs; the refinement selects two,
versus six under the committed policy. This targeted panel is not a representative
accuracy estimate. Profile and prompt changes were tested together, so individual
causes are not isolated. Existing description truncation (12,000 characters) still
applies; Future Finance Graduate Programme was longer than that. Additional wording
is saved as a trial only and has not been installed in the production prompt.

Recommendation: do not publish the current work-rights policy as validated. The
location correction and supplied-estimate preference have supportive spot-check
evidence, but the work-rights changes risk removing plausible junior opportunities.
Clarify current visa permission before treating generic current-rights requirements
as grounds to withhold otherwise suitable jobs.

Total successful-call usage: **84,100 input tokens and 2,163 output tokens**.
Requests, policy variants, saved vacancy text and detailed validated receipts are in
the adjacent `2026-11-30_jev_policy_check/` directory. An initial sandbox attempt
could not reach the service; no successful inference or usage was reported for it.
