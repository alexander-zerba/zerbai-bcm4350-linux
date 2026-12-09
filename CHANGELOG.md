# Changelog

## v0.1.2-alpha (2026-12-09)

- Clarify experimental status and fix the manual recovery instructions.
- Create the initramfs hook atomically without overwriting existing files; add regression tests.
- Disable checkout credential persistence in CI; add repository hygiene and security reporting guidance.
- No change to the upstream RX DMA correction; hardware and rollback validation remain pending.

## v0.1.1-alpha (2026-12-09)

- Explicitly include the packaged WCC vendor module and patched main module in the target initramfs; reject missing/duplicate entries.
- Preserve the original WCC binary; leave other kernels and GRUB unchanged.
- Add read-only initramfs diagnosis and clear verification failures for unbound hardware, missing network interface, failed vendor requests and warning taint.
- Rollback recognizes the original alpha manifest and removes the new hook only if it matches the project content.
- Record the unsuccessful first hardware boot. The DMA backport remains experimental.

## v0.1.0-alpha

- Initial hardware/source detection, guarded upstream RX DMA backport, build, install and rollback.
