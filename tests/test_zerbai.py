# SPDX-License-Identifier: GPL-2.0-only
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import zerbai as z

TX = b'msgbuf->tx_pktids = brcmf_msgbuf_init_pktids(NR_TX_PKTIDS, DMA_TO_DEVICE);\n'
RX = b'msgbuf->rx_pktids = brcmf_msgbuf_init_pktids(NR_RX_PKTIDS,\n\t DMA_FROM_DEVICE);\n'
FIX = RX.replace(b'DMA_FROM_DEVICE', b'DMA_BIDIRECTIONAL')

class PatchTests(unittest.TestCase):
    def test_exact_rx_only(self):
        data = TX + RX + b'other = DMA_FROM_DEVICE;\n'
        self.assertEqual(z.check_patch(data), ('affected', TX + FIX + b'other = DMA_FROM_DEVICE;\n'))
    def test_already_fixed(self):
        self.assertEqual(z.check_patch(TX + FIX), ('already-fixed', TX + FIX))
    def test_no_rx(self):
        with self.assertRaises(RuntimeError): z.check_patch(TX)
    def test_duplicate_rx(self):
        with self.assertRaises(RuntimeError): z.check_patch(TX + RX + RX)
    def test_duplicate_tx(self):
        with self.assertRaises(RuntimeError): z.check_patch(TX + TX + RX)
    def test_wrong_tx(self):
        with self.assertRaises(RuntimeError): z.check_patch(TX.replace(b'DMA_TO_DEVICE', b'DMA_BIDIRECTIONAL') + RX)
    def test_unknown_rx(self):
        with self.assertRaises(RuntimeError): z.check_patch(TX + RX.replace(b'DMA_FROM_DEVICE', b'DMA_NONE'))
    def test_spacing(self):
        self.assertEqual(z.check_patch(TX + RX.replace(b' = ', b'\t=\n'))[0], 'affected')

class HardwareTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        dmi = self.root / 'class/dmi/id'
        dmi.mkdir(parents=True)
        (dmi / 'product_name').write_text('MacBookPro14,1\n')
        self.dev = self.root / 'bus/pci/devices/0000:02:00.0'
        self.dev.mkdir(parents=True)
        for k, v in zip(('vendor','device','subsystem_vendor','subsystem_device'), ('0x14e4','0x43a3','0x106b','0x0170')):
            (self.dev / k).write_text(v+'\n')
    def test_exact_match(self):
        self.assertEqual(z.hardware(self.root), ('MacBookPro14,1', [self.dev]))
    def test_other_model(self):
        (self.root / 'class/dmi/id/product_name').write_text('MacBookPro11,4')
        self.assertEqual(z.hardware(self.root)[1], [])
    def test_other_device(self):
        (self.dev / 'device').write_text('0x43ba')
        self.assertEqual(z.hardware(self.root)[1], [])
    def test_other_subsystem(self):
        (self.dev / 'subsystem_device').write_text('0x0000')
        self.assertEqual(z.hardware(self.root)[1], [])
    def test_missing_pci_attr(self):
        (self.dev / 'vendor').unlink()
        self.assertEqual(z.hardware(self.root)[1], [])

class GuardTests(unittest.TestCase):
    def test_refuse_running_target(self):
        with patch.object(z.os, 'uname') as u:
            u.return_value.release = z.KERNEL
            with self.assertRaisesRegex(RuntimeError, 'fallback'): z.check_fallback()
    def test_source_hash_missing(self):
        with patch.object(z, 'run', return_value='Package: linux-source-7.0.0\n'):
            with self.assertRaises(RuntimeError): z.source_hashes()
    def test_source_hash_found(self):
        with patch.object(z, 'run', return_value='SHA256: ' + 'a'*64 + '\n'):
            self.assertEqual(z.source_hashes(), {'a'*64})
    def test_build_refuses_root(self):
        with patch.object(z.os, 'geteuid', return_value=0):
            with self.assertRaisesRegex(RuntimeError, 'ordinary user'): z.build(Path('fake'), None)
    def test_install_refuses_nonroot(self):
        with patch.object(z.os, 'geteuid', return_value=1000):
            with self.assertRaisesRegex(RuntimeError, 'sudo'): z.install(Path('fake'))
    def test_rollback_refuses_nonroot(self):
        with patch.object(z.os, 'geteuid', return_value=1000):
            with self.assertRaisesRegex(RuntimeError, 'sudo'): z.rollback()
    def test_install_refuses_existing_override(self):
        with tempfile.TemporaryDirectory() as t, patch.object(z.os, 'geteuid', return_value=0), patch.object(z, 'target'), patch.object(z, 'check_fallback'), patch.object(z, 'DEST', Path(t)/'brcmfmac.ko'):
            with self.assertRaisesRegex(RuntimeError, 'already exists'): z.install(Path('fake'))


class InitramfsTests(unittest.TestCase):
    main = 'usr/lib/modules/7.0.0-48-generic/updates/zerbai-bcm4350/brcmfmac.ko'
    stock = 'usr/lib/modules/7.0.0-48-generic/kernel/drivers/net/brcmfmac.ko.zst'
    wcc = 'usr/lib/modules/7.0.0-48-generic/kernel/drivers/net/wcc/brcmfmac-wcc.ko.zst'
    def test_correct_pair(self):
        z.check_initramfs(self.main + '\n' + self.wcc)
    def test_missing_vendor(self):
        with self.assertRaisesRegex(RuntimeError, 'WCC'): z.check_initramfs(self.main)
    def test_missing_main(self):
        with self.assertRaisesRegex(RuntimeError, 'patched'): z.check_initramfs(self.wcc)
    def test_stock_main(self):
        with self.assertRaisesRegex(RuntimeError, 'patched'): z.check_initramfs(self.stock + '\n' + self.wcc)
    def test_duplicate_main(self):
        with self.assertRaisesRegex(RuntimeError, 'patched'): z.check_initramfs('\n'.join([self.stock, self.main, self.wcc]))
    def test_duplicate_vendor(self):
        with self.assertRaisesRegex(RuntimeError, 'WCC'): z.check_initramfs('\n'.join([self.main, self.wcc, self.wcc]))
    def test_hook_scope(self):
        import subprocess
        result = subprocess.run(['sh', '-c', z.HOOK_TEXT, 'hook'], env={'version': z.FALLBACK}, capture_output=True)
        self.assertEqual(result.returncode, 0)
    def test_hook_cleanup_only_owned(self):
        with tempfile.TemporaryDirectory() as d, patch.object(z, 'HOOK', Path(d)/'hook'):
            z.HOOK.write_text('unrelated')
            with self.assertRaises(RuntimeError): z.remove_owned_hook()
            self.assertTrue(z.HOOK.exists())
            z.HOOK.write_text(z.HOOK_TEXT)
            z.remove_owned_hook()
            self.assertFalse(z.HOOK.exists())
    def test_atomic_hook_creation(self):
        with tempfile.TemporaryDirectory() as d, patch.object(z, "HOOK", Path(d)/"hook"):
            z.create_hook()
            self.assertEqual(z.HOOK.read_text(), z.HOOK_TEXT)
            self.assertEqual(z.HOOK.stat().st_mode & 0o777, 0o755)
            self.assertEqual(list(Path(d).iterdir()), [z.HOOK])
    def test_atomic_hook_refuses_existing(self):
        with tempfile.TemporaryDirectory() as d, patch.object(z, "HOOK", Path(d)/"hook"):
            z.HOOK.write_text("unrelated")
            with self.assertRaises(FileExistsError): z.create_hook()
            self.assertEqual(z.HOOK.read_text(), "unrelated")
    def test_atomic_hook_failed_link_leaves_no_partial_file(self):
        with tempfile.TemporaryDirectory() as d, patch.object(z, "HOOK", Path(d)/"hook"), patch.object(z.os, "link", side_effect=OSError("synthetic failure")):
            with self.assertRaises(OSError): z.create_hook()
            self.assertEqual(list(Path(d).iterdir()), [])
    def test_legacy_hook_absent(self):
        with tempfile.TemporaryDirectory() as d, patch.object(z, 'HOOK', Path(d)/'hook'):
            z.remove_owned_hook()

if __name__ == '__main__':
    unittest.main()
