"""Run wrapper assertions with real local processes, outside the coverage gate.

GitHub Code checks runs this explicitly. Locally:
python3 -m unittest discover -s tests -p operational_integration.py
All child commands are synthetic; no credentials, APIs or email are used.
"""

import test_operational_logs as cases


class OperationalIntegrationTests(cases.OperationalTests):
    """Reuse the exact assertions against real process and logger boundaries."""

    use_fake_process = False
