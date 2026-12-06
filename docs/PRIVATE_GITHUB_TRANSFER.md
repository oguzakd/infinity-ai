# Private GitHub transfer preparation

Phase 06B did not create a public repository, configure a Git remote, commit the working tree, or push any content. The current local repository has no commits and its project files are untracked, so there is no prior Git history to audit. Keep the first transfer private and reviewable.

Before the operator creates a private remote:

1. Confirm `git status --short --branch` and `git remote -v`; this checkout should remain without a remote until the private destination is authorized.
2. Run `git check-ignore` against `backend/.env`, database/WAL files, `.private_reports/`, `reports/`, `backups/`, logs, venvs, generated artifacts, and release directories. Only placeholder `.env.example` files should be eligible.
3. Run a secret scanner against the proposed Git index and inspect staged names and diff. Do not stage `.env`, databases, reports, backup archives, logs, credentials, or Windows host configuration.
4. Create the GitHub repository with private visibility through the operator's account, review branch protection and access, then set its remote only after approval.
5. Stage intended source/docs/tests, inspect `git diff --cached --stat` and `git diff --cached`, commit locally, then push only after explicit authorization.

The `.gitignore` excludes local env/config, database/WAL, reports/backups, logs, venvs, release/build outputs, generated WAVs, private key files and egg-info. Both `deployment/windows/backend.env.example` and `deployment/linux/backend.env.example` are placeholders; the actual env files are excluded. Ignore rules reduce accidental inclusion but do not replace staged-diff inspection or secret scanning. A dedicated secret-scanner and GitHub connection were not used in this local phase.

## Read-only SSH Deploy Key for Ubuntu

GitHub deploy keys are limited to one repository and read-only by default; leave **Allow write access** unchecked. GitHub notes that deploy keys do not expire and are often unencrypted, so store the private key with root-only permissions, rotate/revoke it when no longer needed, and never put it in the repository or a release. See [GitHub's deploy-key guide](https://docs.github.com/en/authentication/connecting-to-github-with-ssh/managing-deploy-keys).

On the VPS, generate one dedicated key outside the checkout and display only the public half for repository settings:

```bash
sudo install -d -o root -g root -m 0700 /etc/infinity-ai/git
sudo ssh-keygen -t ed25519 -N '' -C 'srv2245596-infinity-ai-readonly' \
  -f /etc/infinity-ai/git/github_readonly
sudo chmod 0600 /etc/infinity-ai/git/github_readonly
sudo chmod 0644 /etc/infinity-ai/git/github_readonly.pub
sudo cat /etc/infinity-ai/git/github_readonly.pub
```

Add that public key under the private repository's **Settings → Deploy keys**, leave write access off, and verify GitHub's SSH host key against GitHub's published fingerprints before adding it to system known hosts. Restrict the deploy private key to root and keep it out of `/etc/infinity-ai/backend.env` (it is Git transport access, not an app credential).

After the repo content has been reviewed and pushed by the authorized operator, clone it with strict host-key checking. Replace `<owner>` and `<repo>` locally; those values were not provided in this phase:

```bash
sudo install -d -o root -g infinity-ai -m 0750 /srv/infinity-ai-source
sudo env GIT_SSH_COMMAND='ssh -i /etc/infinity-ai/git/github_readonly -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes' \
  git clone --branch <approved-branch> git@github.com:<owner>/<repo>.git /srv/infinity-ai-source
cd /srv/infinity-ai-source
git status --short --branch
sudo ./deployment/linux/install-backend.sh <release-id>
```

The key can fetch/clone only; it must not be used for `git push`. No owner, repository, remote, access key, commit, or push was configured by this phase. The commands are templates; use the repository's actual branch and your SSH host-key policy.

## Repeatable pre-push audit

Before creating a commit, verify sensitive paths are ignored and absent from the index. `git check-ignore -v` prints only matching filenames and ignore rules; do not `cat` env files or print tokens into logs:

```bash
git status --short --branch
git check-ignore -v backend/.env backend/*.db backend/.private_reports docs/*.zip infinity_app/build
git ls-files --stage
git diff --cached --stat
git diff --cached --name-only
```

Scan the full working tree and every reachable/unreachable Git blob with an approved secret scanner. Review filenames and findings without copying any credential value into chat or logs. After staging, repeat the scan against the index and staged diff. Review the sensitive-file list (env files, SQLite/WAL, PDF/XLSX/private reports, archives, keys, logs and build outputs). For Git history, inspect every ref, `git fsck --full --no-reflogs --unreachable`, and the blobs reachable from those objects; `git log --all` alone omits nonstandard refs and dangling objects. A clean `.gitignore` does not remove data already committed.

## Audit performed in Phase 06C

The checkout has no commits, no conventional branch history, no configured remote, and no staged/tracked project files. It does contain two Codex snapshot refs and unreachable Git tree/blob objects; those objects were scanned too. No provider token pattern or private-key block was found in Git blobs. Credential-assignment matches were confined to templates/test fixtures; no non-placeholder credential value was identified in those Git objects.

The working tree contains a local ignored `backend/.env` with a credential-like value, SQLite files, private PDF/XLSX reports, and a diagnostics ZIP. They are ignored by the current rules and excluded from the Linux release copy. They remain on disk and must stay unstaged. A placeholder `.env.example` is allowed. Before push, rerun the full scanner after staging; do not rely solely on the findings above.
