# Local preflight · 2026-12-09 · v0.1.2-alpha

- Original 20/20 unit tests and actual target module build passed on the development machine.
- First target boot: patched module loaded; WCC request failed before switch-root; WLAN absent. No successful repair claimed.
- v0.1.1 synthetic suite: 29/29 previously passed; private repository CI reported success.
- v0.1.2 synthetic suite: 32/32 passed locally on Linux (Python syntax check also passed), including atomic hook creation, existing-file refusal and failed-link cleanup.
- No v0.1.1/v0.1.2 actual root install, target boot, hardware validation or complete rollback has been confirmed. Atomic hook creation does not make the entire installation crash-transactional.
- See VALIDATION.md for open gates.
