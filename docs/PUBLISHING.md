# First commit and publication

This ZIP is a source tree, not an already created GitHub repository. No remote or credentials are included. First run the tests and review every file; keep the repo private until the hardware and publication gates pass. A source-only experimental publication, if separately approved, must explicitly disclose the failed boot and pending hardware checks.

```bash
git init -b main
git config --local user.name 'YOUR PUBLIC NAME'
git config --local user.email 'YOUR GITHUB NOREPLY EMAIL'
git add README.md CHANGELOG.md LICENSE zerbai.py tests docs .github .gitignore
git diff --cached --check
git diff --cached --stat
git diff --cached
git commit -m "feat: add guarded Ubuntu brcmfmac DMA backport tooling"
```

Use your actual GitHub-provided no-reply address from Settings → Emails. Review staging for personal information; never use `git add -f` on outputs or raw logs. Create an empty repository called `zerbai-bcm4350-linux` on GitHub (no generated README), then replace YOUR-ACCOUNT below:

```bash
git remote add origin https://github.com/YOUR-ACCOUNT/zerbai-bcm4350-linux.git
git push -u origin main
```

Suggested repository description: `Guarded Ubuntu brcmfmac RX DMA backport tooling for the 2017 Intel MacBook Pro.`

Suggested topics: `linux`, `ubuntu`, `macbook`, `broadcom`, `brcmfmac`, `iommu`, `kernel-module`, `backport`.

After real hardware validation, update `docs/VALIDATION.md` and the README honestly, commit the results separately, then consider a `v0.1.0` tag. Do not mark the project hardware-tested based on unit tests alone. If publishing a release, include source only; don't attach kernel binaries, Ubuntu source packages or firmware. Credit the original upstream authors and report. No claim to be the original kernel patch author or to have submitted an upstream commit.

Optional: after successful hardware validation, report the additional BCM4350 result in the existing Linux-wireless thread (linked in README) with sanitized evidence, exact versions and whether IOMMU remained translated. No message has been sent.

## Public export preflight

Review the exact candidate commit and all reachable outgoing refs, author metadata, license and upstream references. Perform an approved offline secret scan with redacted output (for example Gitleaks) and manual review. Check MFA, recovery, collaborators, integrations, Actions logs and artifacts; retain an independently restorable private backup. A clean scan is not proof of absence. Prefer a separate clean source-only public repository from the approved snapshot rather than exposing private history. Do not include internal standards, private audit reports, ZIPs, build outputs or raw logs. Public release and any change of visibility require explicit owner approval. Hardware test and rollback remain open.
