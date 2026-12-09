# Local preflight · 2026-12-09 · v0.1.1-alpha

- Original 20/20 unit tests and actual target module build passed on the development machine.
- First target boot: patched module loaded; WCC request failed before switch-root; WLAN absent. No successful repair claimed.
- Updated synthetic suite: 29/29 PASS in the artifact creation environment, including initramfs pair, missing/duplicate modules, hook scope and ownership checks.
- No actual v0.1.1 root install, initramfs regeneration, boot, hardware validation, rollback or GitHub CI run performed in the artifact creation environment.
- See VALIDATION.md for open gates.
