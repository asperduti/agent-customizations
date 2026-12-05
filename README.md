# Agent Customizations

Version-controlled collection of reusable AI agent **skills**, **workflows**, and **configuration templates**.

## Repository Structure

```text
agent-customizations/
├── skills/                         # Self-contained agent skills (SKILL.md + scripts/references)
│   └── technical-seo-audit/
│       ├── SKILL.md                # Audit workflow, rules, optional AdSense checks, output formats
│       └── scripts/
│           └── seo_audit.py        # Zero-dependency HTTP/HTML/redirect/schema/header audit script
├── mcp/                            # Reusable MCP configuration templates (planned)
└── agents/                         # Reusable AGENTS.md project templates (planned)
```

* **`skills/`** — Portable, self-contained skills (`SKILL.md` plus optional `scripts/`, `references/`, and `assets/`).
* **`mcp/`** — Lightweight MCP configuration templates. Full custom MCP servers with independent dependencies and release cycles should live in their own repositories.
* **`agents/`** — Shared `AGENTS.md` templates for project-specific conventions.

## Available Skills

### `technical-seo-audit`
Runs a strict, evidence-only technical and on-page SEO audit (or before/after re-audit validation) against any live domain using direct HTTP/HTML inspection, DNS/TLS checks, redirect and loop tracing, security/caching header analysis, structured data validation, and Google Lighthouse (Mobile & Desktop).

* **Optional AdSense Readiness Checks:** Prompts whether to include AdSense readiness checks (`/ads.txt`, policy/trust pages, content depth) when not already specified.
* **Re-Audit Validation Mode:** Compares `Last-Modified` timestamps and metrics against prior runs, highlights regressions first, and lists remaining actions.

## Syncing Skills from GitHub

Whenever a skill is edited on GitHub, open any chat and say:

> *"Fetch `technical-seo-audit` from `asperduti/agent-customizations` and update my saved skill."*

The agent can pull the latest version via `gh` and run `update_skill` in one step.

### Adding a New Skill
1. Add a directory under `skills/<skill-name>/` with a `SKILL.md` (including YAML frontmatter `name` and `description`) and any bundled `scripts/`, `references/`, or `assets/`.
2. Commit and push to GitHub.
3. In any chat, say:
   > *"Fetch `<skill-name>` from `asperduti/agent-customizations` and save it as a skill."*

### Using a Saved Skill
Once saved, invoke it naturally in any chat without manual loading:
* *"Run a technical SEO audit on `https://example.com`"*
* *"Re-audit `https://example.com` and validate my fixes."*

## Security

Do not commit API keys, OAuth tokens, `.env` files, or private client data to this repository.
