# ZerbAI · BCM4350 Linux

**A conservative Ubuntu Wi-Fi backport for Intel MacBooks.**

`0.1.2-alpha · experimental source · hardware validation pending`

A small, auditable tool for investigating the `brcmfmac` RX DMA regression on a 2017 MacBook Pro. It applies an existing upstream correction to the matching Ubuntu source, builds only the driver module, and installs it separately from the distribution module. It does not disable VT-d, change GRUB, reload live networking, or automatically patch future kernels.

> **Experimental:** v0.1.0-alpha compiled and loaded on the target, but Wi-Fi initialization failed at the WCC vendor request during early boot. v0.1.1-alpha adds an ABI-scoped initramfs hook; its hardware retest is pending. v0.1.2-alpha adds release hygiene and atomic hook creation without changing the RX DMA patch. Do not treat this repository as a validated fix or a security update. Prefer an official corrected Ubuntu kernel when available.

## Evidence and scope

| Item | Observed on the development machine |
| --- | --- |
| Model | MacBookPro14,1 (2017) |
| PCI / subsystem | `14e4:43a3` / `106b:0170` |
| Distribution | Ubuntu, Resolute package repositories |
| Known working kernel | `7.0.0-30-generic` |
| Failing target | `7.0.0-48-generic` (`7.0.0-48.48`) |
| Symptom | Wi-Fi fails; Intel DMAR read faults, reason `0x06` |
| Source inspection | RX pool uses `DMA_FROM_DEVICE`; TX uses `DMA_TO_DEVICE` |
| Patched hardware test | v0.1.0: failed at WCC initialization; v0.1.1 retest pending |

Only this hardware/ABI combination is accepted by build/install. Other Broadcom chips may exhibit a related problem; they are not supported or tested here. The kernel versions are package ABIs, not upstream release numbers.

## Upstream attribution

- **Jason Perlow**, author of upstream correction [`7ed5dce55fa8393972b1bf2bf5af1c818c5e7dc2`](https://git.ti.com/cgit/ti-linux-kernel/ti-linux-kernel/commit/drivers/net?id=7ed5dce55fa8393972b1bf2bf5af1c818c5e7dc2), with sign-off by Aditya Garg, acknowledgement by Arend van Spriel and maintainer sign-off by Johannes Berg. Authored October 21, committed October 22, 2026.
- Regression-inducing change: [`f0ba5fd51ff23077ce66cb9be79d41a4b7c19c5e`](https://kernel.googlesource.com/pub/scm/linux/kernel/git/wireless/wireless-next/+/f0ba5fd51ff23077ce66cb9be79d41a4b7c19c5e).
- **Mayo Röttger**, [Linux-wireless regression report, December 7, 2026](https://lore-kernel.gnuweeb.org/linux-wireless/bc905c5f-b7e3-470a-b89d-e983619acd1c@gmx.de/), documenting a similar failure with a BCM43602 on MacBookPro11,4 and the same Ubuntu target ABI. This is a separate report, not proof of our hardware result.
- Related [Debian bug #1153595](https://bugs.debian.org/cgi-bin/bugreport.cgi?bug=1153595) concerns BCM4364.

This project is independent, not affiliated with Apple, Broadcom, Canonical or the kernel maintainers. It claims no authorship of the upstream correction. Its contribution is local detection, packaging, diagnostics and (once completed) device-specific validation.

The correction restores bidirectional DMA for the RX packet-ID pool only; the TX pool remains unchanged. It does not change global IOMMU policy. See [design and limitations](docs/DESIGN.md).

## Quick start (local console only)

Before doing anything, confirm you can boot the known-working fallback and have a working local display/keyboard or other console. Do not test over a Wi-Fi-only SSH connection. Save important files. Keep the existing GRUB default on the fallback. No automatic reboot is performed.

```bash
sudo apt update
sudo apt install build-essential libelf-dev libssl-dev bc bison flex dwarves zstd iw kmod initramfs-tools python3 linux-headers-7.0.0-48-generic
python3 zerbai.py detect
python3 -m unittest discover -s tests -v
```

Review the code before running anything as root. The build downloads the exact matching Ubuntu source package using APT (or takes a predownloaded `.deb`), verifies its SHA-256 against local APT metadata, checks the RX/TX source pattern, and exits without building if the correction is already present.

```bash
# As your normal user. No kernel changes.
python3 zerbai.py build
# Alternatively, reuse the original Ubuntu source package:
# python3 zerbai.py build --deb /path/to/linux-source-7.0.0_7.0.0-48.48_all.deb
```

If the build succeeds, inspect `build-output/manifest.json`. If the build stops or complains about missing internal headers, BTF, ABI or source layout, **stop**; do not force compilation, ignore modpost errors or copy an old `.ko` into the new kernel. An external Kbuild compilation succeeded on the development machine; runtime compatibility remains unverified. The output directory must not already exist. Build outputs are local and must not be published.

```bash
# ONLY after reviewing a successful local build:
sudo python3 zerbai.py install
```

This installs an unsigned, ABI-specific override in `/lib/modules/7.0.0-48-generic/updates/zerbai-bcm4350/`, runs `depmod`, installs a target-only initramfs hook to include the patched main module and packaged WCC vendor module, updates only the target initramfs, and checks that both modules are present without duplicates. It does not overwrite the packaged driver. The script attempts cleanup if installation fails. If cleanup itself fails, do not boot the target until you have repaired its initramfs. An unsigned module may not load on systems enforcing signatures/lockdown; do not disable Secure Boot to use it.

**Test boot:** reboot from the local console and manually select the target in GRUB's Advanced options (on EFI systems Esc may reveal GRUB). Keep the fallback as default. The known-good boot entry is not changed by this tool. See [test plan](docs/VALIDATION.md).

```bash
uname -r
sudo python3 zerbai.py verify
systemctl is-active ssh tailscaled
```

Verification checks the loaded source version, selected module, translated IOMMU group, device-specific journal faults, Wi-Fi association and an interface-bound ping. A failed ping or a missing sysfs field is not necessarily a driver failure; the check fails conservatively. It does not prove complete security or long-term stability.

## Upgrade from v0.1.0-alpha

Boot the known-good fallback locally first. Run `python3 zerbai.py diagnose` to record the existing initramfs module listing (use `sudo` if permissions require it). Run `sudo python3 zerbai.py rollback` from the new version to remove the old override. The new version accepts the old manifest. Reuse your own locally built v0.1.0 artifact with `sudo python3 zerbai.py install --out /path/to/old/build-output` or build again. The RX DMA patch has not changed since v0.1.0; only integration, verification and release hygiene have changed. If any check fails, stop and retain the fallback.

The suspected missing early-boot dependency is not confirmed until the old image is inspected. A similar failure for a different Broadcom vendor module is documented in [Ubuntu bug #2169127](https://bugs.launchpad.net/bugs/2169127). The Linux driver dynamically requests its vendor module; it is not necessarily captured by ordinary static dependency resolution.

## Rollback

Boot the known-good fallback locally first, then:

```bash
sudo python3 zerbai.py rollback
```

The tool removes only its own verified override and matching hook (if present), rebuilds module metadata and the target initramfs, and checks that the packaged driver is selected. If a rollback is interrupted or fails, follow the manual recovery instructions in [VALIDATION.md](docs/VALIDATION.md). Never delete your working fallback.

## Updating

Keep normal Ubuntu security updates enabled. The override is tied to one ABI and does not migrate to new kernels. Once an official corrected kernel is installed, test the distribution driver and stop using this backport. The explicit ABI allowlist is intentional. There is no DKMS hook and no automatic GRUB modification. Rebuilding an override after a package change requires a new review.

## Development

See [dependency and license inventory](docs/DEPENDENCIES.md).

```bash
python3 -m unittest discover -s tests -v
python3 -m py_compile zerbai.py
```

The tests are synthetic and do not compile or load a real kernel module. See `docs/VALIDATION.md` for release gates and `docs/PUBLISHING.md` for first-commit instructions. Contributions and reports should exclude SSIDs, MAC addresses, hostnames, machine identifiers, IP addresses and raw journals.

## Security and disclosure

See [SECURITY.md](SECURITY.md). Do not publish private diagnostics. This is not a validated repair or an official security update.

## License

New project tooling: GPL-2.0-only. Linux source is obtained locally from Ubuntu, not bundled. The upstream driver's own license and notices remain intact (the upstream `msgbuf.c` is ISC-licensed). See [LICENSE](LICENSE). No firmware, module binary, personal log or private repository is distributed here.
