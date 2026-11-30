# Archived vacancy work-rights audit

Updated: 2026-11-30T16:24:08+00:00

Across archived runs dated 17–30 November 2026, **20 of 494 unique vacancy IDs (4.0%)** explicitly discuss applicant work rights, visas, work permits or immigration sponsorship. Of these, **15 (3.0% of all IDs)** state an eligibility requirement or sponsorship restriction, **4** explicitly offer sponsorship, and **1** both offers conditional Jersey sponsorship and explains fallback work-rights requirements.

Among **105 unique IDs in accepted-send shortlists**, **5 (4.8%)** discuss these matters: **4 (3.8%)** state requirements or restrictions and **1** is the conditional Jersey case. These are evidence of recorded accepted send outcomes, not independent confirmation of inbox receipt.

The five accepted-send titles are Private Bank and Wealth Management Graduate Programme 2027 Jersey; Graduate Business Administrator; Future Finance Graduate Programme; Investment Internship; and Accounts Payable Administrator. Their exact IDs, archive dates and quotations are in the CSV.

## Method and coverage

Read all job-candidates JSON snapshots, job-run-report/candidates.json and job-run-report/shortlist.json: **37 files**. Combine original_description, description and vacancy across every archived version, then deduplicate by str(id). No records lacked IDs. Count as emailed only shortlist membership where report.json records mode send (or a send variant) and state accepted_history_saved or accepted. Actual successful modes were send: 9 accepted_history_saved reports and 2 accepted reports. Failed and no_new_report runs contribute fetched records but no emailed records.

Dates with vacancy records: 2026-11-17, 2026-11-18, 2026-11-19, 2026-11-20, 2026-11-23, 2026-11-24, 2026-11-25, 2026-11-26, 2026-11-27, 2026-11-30. There are 14 archived run directories, of which 13 contain a run report; the 17 November directory has snapshots but no run report. These records describe the available archive, not all historical vacancies.

A broad case-insensitive search covered right-to-work wording, eligibility and permission to work, visa, sponsorship, work permit, permanent residence, citizenship, passports, settled status and work authorisation. Every candidate snippet was manually checked: **27 matching IDs**, **20 included**, **7 excluded**. CSV rows retain both included and excluded matches, reasons and source-file references. No paid model, Jev, network or API calls were made. No application source or filtering was changed.

## Exclusions and interpretation

Exclude financial sponsors, citizen journalists, professional-exam/accreditation sponsorship and regulatory permissions. Two scraped vacancy records include sponsorship text only in recommendations for other jobs; exclude both rather than attributing another advert's policy to the vacancy.

Exact ID is the counting unit. Identical titles with different provider IDs remain separate, so these figures can exceed the number of distinct real-world vacancies. Combining versions detects any recorded explicit statement; it does not establish the most current employer policy. Missing wording does not imply sponsorship is available, and truncated or scraped descriptions can omit requirements. The search is a reproducible screening aid with manual interpretation, not proof that every possible paraphrase was captured.

Work-rights information therefore occurs in a small but material share of the archived accepted-send shortlist. A simple yes/no exclusion would conflate restrictions with offered sponsorship and conditional rules. Whether any particular advert is suitable depends on the applicant's actual status, which this audit does not infer.

Evidence: [2026-11-30_work_rights_audit.csv](2026-11-30_work_rights_audit.csv).
