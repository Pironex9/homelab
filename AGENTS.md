# Homelab working guide

Codex and Claude may work in the same checkout. Start with
`git status --short --branch` and inspect existing changes in the files you
plan to edit. Re-read shared files before patching. Preserve other edits,
including staged changes. When committing, include only your own changes.
For a handoff, name the files changed, checks run and any pending deployment.

- Never push unless the user explicitly asks. A push to `main` publishes the
  Documentation Site and can affect live workloads through GitOps.
- Match the user's language in conversation. Write repository text, comments
  and commit messages in English. Use plain hyphens. Follow `CONTEXT.md` for
  domain terms and `brand/BRAND.md` for shared visual assets.
- Keep secrets, `.env` and `private/` out of Git. Update `.env.example` with
  placeholders when variables change. Preserve LAN addresses in host docs.
- Check the relevant README and any local `compose/CLAUDE.md` or
  `docs/CLAUDE.md` before editing those directories. Git ignores these local
  instructions, so a fresh worktree may lack them.

## Checks by area

- **Compose** - Work in `compose/<host>/<stack>/`. Validate from the stack
  directory with `docker compose config --quiet` using safe test values.
  Komodo services with `build:` need `pull_policy: build`. Adding or removing
  a stack requires a Landing Page rebuild to refresh the published count.
  For topology changes follow the full checklist in
  `compose/vps/landing/README.md`, including the generated HTML and images.
- **Documentation** - Keep `mkdocs.yml` navigation and `docs/README.md` in
  sync. Use `exclude_docs` for internal pages because unlisted pages still
  publish. Run `mkdocs build --strict` from the repository root.
- **K3s** - `ansible/README.md` covers node configuration and `k8s/README.md`
  covers Argo CD workloads. Check the impact on live Longhorn volumes before
  changing storage or cluster configuration.
- **Backups** - Read `scripts/README.md` before running restore procedures.
  For Bash edits, check syntax with `bash -n` on each changed script.
