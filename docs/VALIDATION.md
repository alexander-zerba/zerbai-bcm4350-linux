# Validation record

Status as of 2026-12-09: **experimental; hardware repair unverified**.

| Test | Result |
| --- | --- |
| Baseline kernel 7.0.0-30, WLAN associated and IP reachable | Observed on development machine |
| Target 7.0.0-48, DMAR read faults from WLAN PCI device | Observed |
| Matching Ubuntu source inspected, RX `DMA_FROM_DEVICE` | Observed |
| Tool unit tests / Python syntax | See QA.md |
| Actual module build / ABI checks | v0.1.0: passed (GCC 15.2, matching vermagic) |
| Install and target boot | v0.1.0: module installed and target booted; Wi-Fi initialization failed |
| Loaded patched srcversion | v0.1.0: matched `7C9D022DBD773E5143A8FFC` |
| Translated DMA domain / no device faults | DMA-FQ observed; absence of DMAR faults is inconclusive because initialization failed |
| Wi-Fi association and interface-bound ping | v0.1.0: failed (no interface); USB tethering ping is not WLAN evidence |
| SSH and Tailscale after boot | v0.1.0: both active, reachability over WLAN untested |
| Three cold boots, sustained traffic, suspend/resume if used | Pending |
| Rollback and reinstall | Pending |

## Failed first boot / v0.1.1 retest

The observed sequence was `brcmf_fwvid_request_module: mod=wcc: failed 256`, `brcmf_fwvid_attach failed`, `Dongle setup failed`, and a workqueue warning during cleanup. No PCI driver was bound. The original signed WCC module was installed on the root filesystem but not loaded. This occurred before switch-root. A missing WCC module in the initramfs is a strong hypothesis, not confirmed by the journal alone. The new hook explicitly includes WCC without altering the DMA patch or stock vendor binaries. Run `sudo python3 zerbai.py diagnose` before rollback to compare both initramfs images. If WCC was already included, investigate module loading errors/CRC mismatch and early userspace rather than claiming the cause is established. The new verification rejects a missing PCI binding, failed vendor request, missing WLAN interface and kernel warning flag. Hardware retest, rollback and publication gates remain open.

## Hardware procedure

1. Record baseline on fallback: `uname -r`, `nmcli device status`, `systemctl is-active ssh tailscaled`. Confirm local access and preserve fallback. Build with the matching package; record manifest hashes and compiler version locally.
2. Install only after a successful build. Confirm `modinfo -k 7.0.0-48-generic -n brcmfmac` points to `updates/zerbai-bcm4350`. Do not change GRUB yet.
3. Select target manually at GRUB from local console. Run `sudo python3 zerbai.py verify`. Check that networking works with other network paths disconnected; the tool binds ping to WLAN. Confirm DNS and normal application access. A firewall may block ping; investigate rather than forcing a PASS.
4. Check `systemctl is-active ssh tailscaled` and test a connection from another device. Perform three cold boots and sustained upload/download over WLAN, check the device-specific kernel journal after each, optionally test suspend/resume. Do not publish raw output without redaction.
5. Boot fallback, run rollback, check target's stock module path and initramfs. The unpatched target is known to be suspect; testing it again is optional and must be local. Reinstall and retest if appropriate. Only after passing tests consider changing default boot entry. Keep fallback available and continue receiving kernel updates.

## Manual recovery if interrupted

Prefer the reviewed `rollback` command. The manual commands below are an escalation for a trusted local administrator, not an unattended script. Verify the hook is removed if present and owned by this project before continuing; stop on any unexpected file or symlink.

Boot the known-working fallback through GRUB. Confirm `uname -r` is NOT `7.0.0-48-generic`. Inspect `/lib/modules/7.0.0-48-generic/updates/zerbai-bcm4350/` and its manifest. If the directory contains only this project's files and you have verified they are safe to remove, run:

```bash
# Only after checking ownership, content and paths as described above.
# If the project hook exists, compare it with HOOK_TEXT and remove only an exact match.
# sudo rm /etc/initramfs-tools/hooks/zerbai-bcm4350
sudo rm -f /lib/modules/7.0.0-48-generic/updates/zerbai-bcm4350/brcmfmac.ko \
           /lib/modules/7.0.0-48-generic/updates/zerbai-bcm4350/manifest.json
sudo rmdir /lib/modules/7.0.0-48-generic/updates/zerbai-bcm4350
sudo depmod -a 7.0.0-48-generic
sudo update-initramfs -u -k 7.0.0-48-generic
modinfo -k 7.0.0-48-generic -n brcmfmac
```

If any command fails, stop and investigate. Do not delete the whole `updates` directory or your stock kernel. The last command should select the packaged driver under `kernel/drivers/...`. Never boot a target with a failed initramfs update. If needed, reinstall the matching distribution kernel modules and rebuild the target initramfs from the working fallback; inspect APT's proposed changes first.
