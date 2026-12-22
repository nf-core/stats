![GitHub Stats Pipeline](https://img.shields.io/endpoint?url=https%3A%2F%2Fhealthchecks.io%2Fb%2F3%2F3d46a581-d043-4ba7-b026-1ba0344fd90d.shields)
![Slack Stats Pipeline](https://img.shields.io/endpoint?url=https%3A%2F%2Fhealthchecks.io%2Fb%2F3%2F6e2e8ee4-ae42-482d-a1cf-85c923dabb8b.shields)

# nf-core stats

[stats.nf-co.re](https://stats.nf-co.re) is an Evidence dashboard embedded in the nf-core website.
The [dlt pipelines](pipeline/README.md) collect GitHub, Slack, citation and newsletter statistics
in MotherDuck. Twitter data is historical. Cloudflare serves the static dashboard.

## Local development

From this checkout, with [mise](https://mise.jdx.dev/) installed:

```bash
mise install
mise run setup
mise run verify
mise run dev
```

Verification runs lint, offline tests and a dashboard build. Without a MotherDuck token
the build can pass with empty charts. To check SQL against live data, copy
`.env.example` to `.env` and run `mise run verify:op` with 1Password access to nf-core.
That reads MotherDuck through the read-only item `MotherDuck stats read-only token` (Dev vault);
only the pipelines that load data use a write-capable token.
Never commit the resolved credentials.

- [Setup, data access and local DuckDB](AGENTS.md)
- [Pipeline commands](pipeline/README.md) and [table schemas](docs/database-schemas.md)
- [Architecture](docs/architecture.md)
- [Evidence documentation](https://docs.evidence.dev/)
