# Agent Customizations

Version-controlled source of truth for reusable AI agent **skills**, **workflows**, and future **MCP configurations / agent templates**.

---

## Repository Structure

```text
agent-customizations/
├── skills/                         # Self-contained reusable skills (SKILL.md + scripts/references)
│   └── technical-seo-audit/
│       ├── SKILL.md                # Audit rules, checklists, optional AdSense prompt, output formats
│       └── scripts/
│           └── seo_audit.py        # Zero-dependency live HTTP/HTML/redirect/schema/header auditor
├── mcp/                            # (Future) Sanitized MCP server configs & templates (no secrets!)
└── agents/                         # (Future) Reusable AGENTS.md templates for projects
```

> **Note on MCP servers:** Lightweight MCP configuration templates and notes fit cleanly inside `mcp/` in this repository. If you later build a full custom MCP server with its own dependencies, tests, and release cycle, give that server its own dedicated repository and link/configure it from here.

---

## Available Skills

### `technical-seo-audit`
Conducts a strict, evidence-only live technical & on-page SEO audit (or before/after re-audit validation) on any domain using direct HTTP/HTML scraping, DNS/TLS inspection, redirect & loop tracing, security/caching header checks, structured data validation, and Google Lighthouse (Mobile & Desktop).

* **Optional AdSense Readiness Checks:** If AdSense isn't already stated as a goal, the skill prompts *"Do you want to include AdSense Readiness checks?"* before probing `/ads.txt`, legal/trust pages, and content depth.
* **Re-Audit Validation Mode:** Compares `Last-Modified` and metrics before vs. after, flags newly introduced regressions first (e.g., redirect loops or CDN `522`/`526` errors), and outputs prioritized next actions.

---

## Syncing Skills with Your Agent

This repository is the **source of truth**. Your agent runs skills from your account's saved Skills library (`save_skill` / `update_skill`).

> **Whenever you edit a skill on GitHub, open any chat and say:**
>
> *"Fetch `technical-seo-audit` from `asperduti/agent-customizations` and update my saved skill."*
>
> The agent can pull it via `gh` and run `update_skill` in one step.

### Adding a New Skill
1. Create a folder under `skills/<skill-name>/` containing a `SKILL.md` (with YAML frontmatter `name` and `description`) and optional `scripts/`, `references/`, or `assets/` subdirectories.
2. Push your changes to GitHub.
3. In any chat, say:
   > *"Fetch `<skill-name>` from `asperduti/agent-customizations` and save it as a skill."*

### Using a Skill in Any Chat
Once saved in your account's Skills library, no manual loading is needed—just ask naturally, e.g.:
* *"Run a technical SEO audit on `https://example.com`"*
* *"Re-audit `https://example.com` and validate my fixes."*

---

## Security Notice

This repository is **public** so any future conversation or project can fetch skills via `gh` without attaching the repository first. **Never commit API keys, OAuth tokens, `.env` files, or private client data here.**
