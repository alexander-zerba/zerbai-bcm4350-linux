# Dependency and license inventory

| Component | Origin / role | Distribution in this repository |
| --- | --- | --- |
| Project Python source and tests | GPL-2.0-only; Python standard library (no PyPI dependencies) | Source only |
| Python | Python 3.12+ recommended; CPython standard library / PSF license | No |
| Ubuntu kernel source and headers | Exact Ubuntu package ABI documented in README; component-specific upstream license notices | Downloaded locally through APT, not bundled |
| Build and OS tools | Ubuntu packages: GCC, make, binutils, kmod, initramfs-tools, dpkg/APT, iw, ping, systemd journal tools; respective package licenses | No |
| Broadcom firmware | Existing Ubuntu firmware, original licensing applies | No |
| GitHub Actions checkout | actions/checkout v4.2.2, pinned commit; MIT | CI reference only |

This is an inventory of direct tool dependencies, not an exhaustive SBOM or a vulnerability audit of the host OS. Ubuntu package versions other than the target source/header ABI are not locked here. No compiled modules or firmware are shipped. Preserve original notices for any future redistribution; review dependencies and advisories at each release.
