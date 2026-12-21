# Dependency maintenance

The bot and its Python tests use Python's standard library only. Python 3.12 is
used in GitHub Actions. There are no third-party Python packages to install or
track in a requirements file. A `pyproject.toml` can be added when packaging or
third-party dependencies are needed; it is not too late to introduce one.

The workflows do depend on GitHub Actions such as `actions/checkout` and
`actions/setup-python`. `.github/dependabot.yml` checks these monthly. Minor and
patch updates are grouped; major upgrades remain separate, with at most three
open version-update pull requests. GitHub may perform the first scan immediately
after configuration. Dependabot uses no LLM tokens and is independent of Copilot's
weekly vacancy review. Existing Code checks run on its pull requests; passing
tests does not prove upstream changes are harmless. Review before merging.

The two generated `*.lock.yml` agent workflows are excluded from Dependabot
updates. They must be updated through their source and the reviewed `gh-aw`
compiler, followed by recompilation and existing synchronization checks.
Dependabot also does not update the compiler installed by a shell command, Python
or Node versions in workflow inputs, API endpoints, or model names in config.
These remain manual maintenance responsibilities. It is not an exhaustive audit
of everything executed by the application.

Find proposals under **Pull requests**. Check vulnerability alerts under
**Security → Dependabot alerts**. Under **Settings → Advanced Security**, verify
that Dependabot alerts and security updates are enabled. Security updates respond
to known vulnerabilities separately from the monthly routine schedule. Dependabot
does not merge its own updates, and this configuration adds no automatic merging.

See [GitHub's configuration reference](https://docs.github.com/en/code-security/reference/supply-chain-security/dependabot-options-reference).
