# Security policy

This experimental tool modifies an Ubuntu kernel module and its initramfs. No version is currently hardware-validated as a complete repair. Prefer official distribution updates. Only the exact documented hardware and kernel ABI are in scope.

Report suspected vulnerabilities privately through GitHub private vulnerability reporting if enabled; otherwise contact the repository owner privately through a mutually agreed channel. Do not post credentials, raw journals, machine identifiers, IP addresses, wireless network names, or exploit details in public issues. Share only the minimum sanitized evidence. There is no guaranteed response time or maintenance commitment.

Run builds without root, review the exact source before privileged installation, retain a bootable fallback and use a local console. Never install a module supplied by an unknown third party or disable IOMMU/signature enforcement to make this tool work. If installation or recovery fails, do not boot the target until the initramfs is repaired. See [validation and recovery](docs/VALIDATION.md).
