#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Conservative, explicit backport tooling for one Ubuntu kernel ABI."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

KERNEL = '7.0.0-48-generic'
FALLBACK = '7.0.0-30-generic'
VERSION = '7.0.0-48.48'
PACKAGE = 'linux-source-7.0.0'
COMMIT = '7ed5dce55fa8393972b1bf2bf5af1c818c5e7dc2'
DEVICES = {('MacBookPro14,1', '0x14e4', '0x43a3', '0x106b', '0x0170')}
ROOT = Path('/lib/modules') / KERNEL
DEST = ROOT / 'updates/zerbai-bcm4350/brcmfmac.ko'
DRIVER = 'drivers/net/wireless/broadcom/brcm80211'
HOOK = Path('/etc/initramfs-tools/hooks/zerbai-bcm4350')
HOOK_TEXT = '''#!/bin/sh
set -e
case "${1:-}" in
    prereqs) exit 0 ;;
esac
[ "${version:-}" = "7.0.0-48-generic" ] || exit 0
. /usr/share/initramfs-tools/hook-functions
manual_add_modules brcmfmac
manual_add_modules brcmfmac_wcc
'''
VENDOR = 'brcmfmac_wcc'
RX = re.compile(rb'(\bmsgbuf->rx_pktids\s*=\s*brcmf_msgbuf_init_pktids\s*\(\s*NR_RX_PKTIDS\s*,\s*)(DMA_[A-Z_]+)(\s*\)\s*;)')
TX = re.compile(rb'\bmsgbuf->tx_pktids\s*=\s*brcmf_msgbuf_init_pktids\s*\(\s*NR_TX_PKTIDS\s*,\s*DMA_TO_DEVICE\s*\)\s*;')


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(*args, capture=True, **kwargs):
    return subprocess.run([str(x) for x in args], check=True, text=True,
                          stdout=subprocess.PIPE if capture else None,
                          **kwargs).stdout


def read(path):
    return Path(path).read_text().strip()


def sha(path):
    with Path(path).open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def hardware(sysroot=Path('/sys')):
    model = read(sysroot / 'class/dmi/id/product_name')
    matches = []
    for dev in sorted((sysroot / 'bus/pci/devices').iterdir()):
        try:
            vals = tuple(read(dev / n) for n in ('vendor', 'device', 'subsystem_vendor', 'subsystem_device'))
        except OSError:
            continue
        if (model, *vals) in DEVICES:
            matches.append(dev)
    return model, matches


def target():
    model, devices = hardware()
    require(len(devices) == 1, f'Unsupported/ambiguous hardware: {model}; matches={len(devices)}')
    require('ID=ubuntu' in Path('/etc/os-release').read_text().splitlines(), 'Ubuntu required')
    require(os.uname().machine == 'x86_64', 'x86_64 required')
    require((Path('/boot') / f'vmlinuz-{KERNEL}').is_file(), 'Target kernel not installed')
    return devices[0]


def check_fallback():
    require(os.uname().release == FALLBACK, 'Boot the known-good fallback kernel 7.0.0-30-generic before changing target modules')
    require((Path('/boot') / f'vmlinuz-{os.uname().release}').is_file(), 'Running fallback image missing')
    require((Path('/boot') / f'initrd.img-{os.uname().release}').is_file(), 'Running fallback initramfs missing')


def check_patch(data):
    matches = list(RX.finditer(data))
    require(len(matches) == 1 and len(TX.findall(data)) == 1, 'Unknown source layout: refusing to patch')
    old = matches[0].group(2)
    if old == b'DMA_BIDIRECTIONAL':
        return 'already-fixed', data
    require(old == b'DMA_FROM_DEVICE', 'Unknown RX DMA direction')
    start, end = matches[0].span(2)
    return 'affected', data[:start] + b'DMA_BIDIRECTIONAL' + data[end:]


def detect():
    dev = target()
    print(f'Model: MacBookPro14,1 / BCM4350 / PCI {dev.name}')
    print(f'Running: {os.uname().release}; supported target: {KERNEL}')
    print(f'Current target module: {module_info("-k", KERNEL, "-n", "brcmfmac")}')
    print('Hardware and target match; source inspection is still required.')
    print('IOMMU group:', (dev / 'iommu_group').resolve().name if (dev / 'iommu_group').exists() else 'missing')


def module_info(*args):
    return run('modinfo', *args).strip()


def stock_module():
    base = ROOT / 'kernel' / DRIVER / 'brcmfmac'
    candidates = [p for p in base.glob('brcmfmac.ko*') if p.name in ('brcmfmac.ko', 'brcmfmac.ko.zst', 'brcmfmac.ko.xz', 'brcmfmac.ko.gz')]
    require(len(candidates) == 1, 'Cannot uniquely identify packaged stock module')
    return candidates[0]


def source_hashes():
    metadata = run('apt-cache', 'show', f'{PACKAGE}={VERSION}')
    hashes = set(re.findall(r'^SHA256: ([0-9a-f]{64})$', metadata, re.M))
    require(hashes, 'Exact source version/hash absent from APT metadata; do not use unverified source')
    return hashes


def build(out, deb):
    require(os.geteuid() != 0, 'Build as an ordinary user, not root')
    target()
    check_fallback()
    builddir = ROOT / 'build'
    require((builddir / 'Module.symvers').is_file(), 'Matching Module.symvers missing')
    require(run('dpkg-query', '-W', '-f=${Version}', f'linux-headers-{KERNEL}').strip() == VERSION,
            'Header package version mismatch')
    config = Path(f'/boot/config-{KERNEL}').read_text().splitlines()
    require('CONFIG_BRCMFMAC=m' in config and 'CONFIG_BRCMFMAC_PROTO_MSGBUF=y' in config,
            'Unsupported kernel configuration')
    require('CONFIG_MODULE_SIG_FORCE=y' not in config, 'Kernel requires signed modules')
    out = out.resolve()
    require(not out.exists(), f'Output exists: {out}; choose a fresh directory')
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='zerbai-build-') as tmp:
        work = Path(tmp)
        if deb is None:
            run('apt-get', 'download', f'{PACKAGE}={VERSION}', cwd=work, capture=False)
            files = list(work.glob('*.deb'))
            require(len(files) == 1, 'Expected exactly one source package')
            deb = files[0]
        else:
            deb = deb.resolve()
        require(sha(deb) in source_hashes(), 'Source package SHA256 does not match local APT metadata')
        require(run('dpkg-deb', '-f', deb, 'Package').strip() == PACKAGE, 'Wrong package')
        require(run('dpkg-deb', '-f', deb, 'Version').strip() == VERSION, 'Wrong package version')
        source_digest = sha(deb)
        run('dpkg-deb', '-x', deb, work / 'source')
        archive = work / 'source/usr/src/linux-source-7.0.0/linux-source-7.0.0.tar.bz2'
        require(archive.is_file(), 'Expected source archive missing')
        prefix = f'linux-source-7.0.0/{DRIVER}/'
        with tarfile.open(archive, 'r:bz2') as tf:
            members = [m for m in tf if m.name.startswith(prefix)]
            require(members, 'Driver subtree not found')
            tf.extractall(work / 'tree', members=members, filter='data')
        driver = work / 'tree' / prefix / 'brcmfmac'
        src = driver / 'msgbuf.c'
        before = src.read_bytes()
        state, after = check_patch(before)
        if state == 'already-fixed':
            print('Source already contains the fix; no module built or installed.')
            return
        src.write_bytes(after)
        print('Applying upstream RX-only correction:', COMMIT, flush=True)
        run('make', '-C', builddir, f'M={driver}', '-j2', 'modules', capture=False)
        ko = driver / 'brcmfmac.ko'
        require(ko.is_file(), 'Expected kernel module not built')
        require(module_info('-F', 'name', ko) == 'brcmfmac', 'Wrong module name')
        stock = stock_module()
        vermagic = module_info('-F', 'vermagic', ko)
        require(vermagic == module_info('-F', 'vermagic', stock), 'Module vermagic differs from packaged module')
        srcversion = module_info('-F', 'srcversion', ko)
        require(srcversion and srcversion != module_info('-F', 'srcversion', stock), 'Cannot distinguish patched module')
        manifest = dict(kernel=KERNEL, package_version=VERSION, upstream=COMMIT,
                        source_deb_sha256=source_digest, stock_sha256=sha(stock),
                        module_sha256=sha(ko), srcversion=srcversion, vermagic=vermagic,
                        before_sha256=hashlib.sha256(before).hexdigest(), after_sha256=hashlib.sha256(after).hexdigest())
        out.mkdir()
        shutil.copyfile(ko, out / 'brcmfmac.ko')
        (out / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
        print('Built only; not installed:', out)


def refresh():
    run('depmod', '-a', KERNEL, capture=False)
    run('update-initramfs', '-u', '-k', KERNEL, capture=False)


def selected():
    return Path(module_info('-k', KERNEL, '-n', 'brcmfmac')).resolve()


def vendor_module():
    path = Path(module_info('-k', KERNEL, '-n', VENDOR)).resolve()
    expected = (ROOT / 'kernel' / DRIVER / 'brcmfmac/wcc').resolve()
    require(path.parent == expected and path.is_file(), 'Packaged WCC vendor module missing or overridden')
    require(module_info('-F', 'vermagic', path) == module_info('-F', 'vermagic', stock_module()),
            'WCC vendor ABI mismatch')
    return path


def check_initramfs(listing):
    paths = [line.strip() for line in listing.splitlines()]
    def matches(name):
        return [p for p in paths if re.search(r'/' + re.escape(name) + r'\.ko(?:\.zst|\.xz|\.gz)?$', p)]
    main = matches('brcmfmac')
    wcc = matches('brcmfmac-wcc') + matches('brcmfmac_wcc')
    require(len(main) == 1 and '/updates/zerbai-bcm4350/' in main[0],
            'Target initramfs must contain exactly the patched main module')
    require(len(wcc) == 1 and '/kernel/' in wcc[0],
            'Target initramfs must contain the packaged WCC vendor module')


def create_hook():
    """Publish a complete hook atomically; never replace an existing path."""
    with tempfile.TemporaryDirectory(prefix=".zerbai-hook-", dir=HOOK.parent) as tmp:
        staged = Path(tmp) / "hook"
        staged.write_text(HOOK_TEXT)
        staged.chmod(0o755)
        os.link(staged, HOOK)


def check_hook():
    require(HOOK.is_file() and not HOOK.is_symlink() and HOOK.read_text() == HOOK_TEXT,
            'Project initramfs hook missing or modified')


def initramfs_check():
    check_hook()
    vendor_module()
    check_initramfs(run('lsinitramfs', f'/boot/initrd.img-{KERNEL}'))


def remove_owned_hook():
    if HOOK.exists() or HOOK.is_symlink():
        check_hook()
        HOOK.unlink()


def diagnose():
    dev = target()
    for kernel in (FALLBACK, KERNEL):
        print(f'--- initramfs {kernel} ---')
        entries = run('lsinitramfs', f'/boot/initrd.img-{kernel}')
        for line in entries.splitlines():
            if re.search(r'/brcmfmac(?:[-_]wcc)?\.ko(?:\.zst|\.xz|\.gz)?$', line):
                print(line)
    print('PCI driver:', (dev / 'driver').resolve().name if (dev / 'driver').exists() else 'unbound')
    print('Network interfaces:', ', '.join(p.name for p in (dev / 'net').iterdir()) if (dev / 'net').is_dir() else 'none')



def install(out):
    require(os.geteuid() == 0, 'Installation requires explicit sudo')
    target()
    check_fallback()
    require(not DEST.parent.exists(), 'Override directory already exists; inspect or roll back first')
    require(not HOOK.exists() and not HOOK.is_symlink(), 'Existing project hook; inspect or roll back first')
    vendor_module()
    stock = stock_module()
    require(selected() == stock.resolve(), 'Another module override is already active for target')
    manifest = json.loads((out / 'manifest.json').read_text())
    require(manifest['kernel'] == KERNEL and manifest['package_version'] == VERSION and manifest['upstream'] == COMMIT,
            'Artifact manifest does not match supported target')
    require(manifest['source_deb_sha256'] in source_hashes(), 'Source hash no longer verifiable against APT metadata')
    require(manifest['stock_sha256'] == sha(stock), 'Packaged target module changed since build')
    # Copy to a private root-owned staging directory before validating/installing bytes.
    with tempfile.TemporaryDirectory(prefix='zerbai-install-') as tmp:
        stage = Path(tmp) / 'brcmfmac.ko'
        shutil.copyfile(out / 'brcmfmac.ko', stage)
        require(sha(stage) == manifest['module_sha256'], 'Artifact hash mismatch')
        require(module_info('-F', 'name', stage) == 'brcmfmac', 'Wrong module name')
        require(module_info('-F', 'vermagic', stage) == manifest['vermagic'] == module_info('-F', 'vermagic', stock), 'ABI mismatch')
        require(module_info('-F', 'srcversion', stage) == manifest['srcversion'] != module_info('-F', 'srcversion', stock), 'Source version mismatch')
        DEST.parent.mkdir(parents=True, mode=0o755)
        try:
            shutil.copyfile(stage, DEST)
            DEST.chmod(0o644)
            (DEST.parent / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n')
            create_hook()
            refresh()
            require(selected() == DEST.resolve(), 'Module resolver did not select override')
            initramfs_check()
        except BaseException:
            print('Installation failed; attempting rollback.', file=sys.stderr)
            remove_owned_hook()
            DEST.unlink(missing_ok=True)
            (DEST.parent / 'manifest.json').unlink(missing_ok=True)
            DEST.parent.rmdir()
            refresh()
            raise
    print('Installed for target only. Running kernel and GRUB unchanged. Test target once locally.')


def rollback():
    require(os.geteuid() == 0, 'Rollback requires explicit sudo')
    check_fallback()
    if not DEST.parent.exists():
        require(not HOOK.exists() and not HOOK.is_symlink(), 'Orphan hook: inspect manually')
        print('No project override directory. Nothing to remove.')
        return
    manifest_path = DEST.parent / 'manifest.json'
    require(manifest_path.is_file() and DEST.is_file(), 'Incomplete override: inspect manually')
    manifest = json.loads(manifest_path.read_text())
    require(manifest.get('upstream') == COMMIT and manifest.get('kernel') == KERNEL and manifest.get('module_sha256') == sha(DEST), 'Unexpected override: refusing deletion')
    require(set(p.name for p in DEST.parent.iterdir()) == {'manifest.json', 'brcmfmac.ko'}, 'Unexpected files in override directory')
    remove_owned_hook()
    DEST.unlink()
    manifest_path.unlink()
    DEST.parent.rmdir()
    refresh()
    require(selected() == stock_module().resolve(), 'Stock module not selected after rollback')
    print('Stock module selected again; GRUB unchanged.')


def verify():
    dev = target()
    require(os.uname().release == KERNEL, 'Not booted into target kernel')
    require(os.geteuid() == 0, 'Use sudo for complete kernel journal access')
    require(selected() == DEST.resolve(), 'Override not selected on disk')
    initramfs_check()
    manifest = json.loads((DEST.parent / 'manifest.json').read_text())
    require(sha(DEST) == manifest['module_sha256'], 'Installed module hash mismatch')
    require(read('/sys/module/brcmfmac/srcversion') == manifest['srcversion'], 'Loaded module differs from built module')
    group = dev / 'iommu_group/type'
    require(group.is_file() and read(group) in ('DMA', 'DMA-FQ'), 'Translated IOMMU domain not demonstrated')
    cmdline = read('/proc/cmdline')
    require(not re.search(r'\b(?:iommu=(?:pt|off|soft)|intel_iommu=off|iommu\.passthrough=1)\b', cmdline), 'IOMMU bypass parameter present')
    logs = run('journalctl', '-k', '-b', '--no-pager')
    short = dev.name.removeprefix('0000:')
    faults = [line for line in logs.splitlines() if 'DMAR:' in line and ('[' + short + ']' in line or '[' + dev.name + ']' in line) and 'fault' in line.lower()]
    require(not faults, f'{len(faults)} device-specific DMAR faults found')
    require(not any('brcmf_fwvid_request_module:' in line and 'failed' in line for line in logs.splitlines()),
            'Vendor module request failed in this boot; run diagnose and inspect kernel journal')
    require((dev / 'driver').exists() and (dev / 'driver').resolve().name == 'brcmfmac',
            'PCI device is not bound to brcmfmac')
    require((dev / 'net').is_dir(), 'No WLAN network directory; driver initialization failed')
    interfaces = list((dev / 'net').iterdir())
    require(interfaces, 'No network interface on target device')
    require(Path('/sys/module/brcmfmac_wcc').is_dir(), 'WCC vendor module not loaded')
    require(not (int(read('/proc/sys/kernel/tainted')) & 512), 'Kernel warning flag W is set; inspect kernel journal')
    require(shutil.which('iw'), 'iw required for association check')
    associated = [p.name for p in interfaces if run('iw', 'dev', p.name, 'link').startswith('Connected to ')]
    require(associated, 'No associated WLAN interface')
    run('ping', '-I', associated[0], '-c', '3', '-W', '3', '1.1.1.1', capture=False)
    print('PASS: loaded patched module, translated DMA domain, no matching journal faults, Wi-Fi association and ICMP reachability.')
    print('Still required: repeat cold boots, sustained traffic, suspend/resume if used, and manual rollback test.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    for name in ('detect', 'rollback', 'verify', 'diagnose'):
        sub.add_parser(name)
    p = sub.add_parser('inspect', help='Read a msgbuf.c file without writing it')
    p.add_argument('source', type=Path)
    p = sub.add_parser('build')
    p.add_argument('--deb', type=Path)
    p.add_argument('--out', type=Path, default=Path('build-output'))
    p = sub.add_parser('install')
    p.add_argument('--out', type=Path, default=Path('build-output'))
    args = parser.parse_args()
    try:
        if args.command == 'inspect':
            print(check_patch(args.source.read_bytes())[0])
        elif args.command == 'build':
            build(args.out, args.deb)
        elif args.command == 'install':
            install(args.out)
        else:
            globals()[args.command]()
    except (RuntimeError, OSError, subprocess.CalledProcessError, ValueError, KeyError) as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
