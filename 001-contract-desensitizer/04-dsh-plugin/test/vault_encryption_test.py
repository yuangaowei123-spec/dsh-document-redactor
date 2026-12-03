# -*- coding: utf-8 -*-
"""保险库加密（v1.7.0 候选）：落盘密文、下载解密、历史可读、可还原。

密钥位置由 DOCUMENT_REDACTOR_DATA_ROOT 注入；缺失时回退平台目录，
但测试里必须显式设置，避免写进真实用户目录。
"""
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'core/scripts'))

DATA_ROOT = tempfile.mkdtemp(prefix='vault-data-')
os.environ['DOCUMENT_REDACTOR_DATA_ROOT'] = DATA_ROOT

import _vault as VAULT  # noqa: E402
import contract_redactor as R  # noqa: E402
import contract_sensitive_detector as D  # noqa: E402


class VaultEncryption(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.mkdtemp(prefix='vault-case-')
        self.source = os.path.join(self.temp, 'a.txt')
        Path(self.source).write_text('1. 孙浩然  手机 13800138000\n', encoding='utf-8')
        self.out = os.path.join(self.temp, 'a.out.txt')
        self.result = R.redact_file(
            source=self.source, selection={'enabled_types': sorted(D.TYPE_META)},
            out_path=self.out, restore_mode=True, write_log=True,
            allow_no_replacements=True)

    def test_mapping_and_log_are_ciphertext_on_disk(self):
        for suffix in ('.mapping.json', '.redaction.log'):
            raw = Path(self.out + suffix).read_bytes()
            self.assertTrue(raw.startswith(b'DSV1\x00'), f'{suffix} 未加密')
            self.assertNotIn('孙浩然'.encode(), raw, f'{suffix} 里仍有明文')

    def test_key_lives_in_data_root_and_is_private(self):
        key = Path(DATA_ROOT) / 'vault.key'
        self.assertTrue(key.is_file())
        mode = key.stat().st_mode & 0o777
        self.assertEqual(mode, 0o600, oct(mode))

    def test_download_decrypts_for_the_user(self):
        import contract_app_server as app
        target = self.out + '.mapping.json'
        data = Path(target).read_bytes()
        plain = app._download_payload(target, data)
        payload = json.loads(plain.decode('utf-8'))
        self.assertTrue(payload['schema'].startswith('contract-mapping/'))
        text = app._download_payload(self.out + '.redaction.log',
                                     Path(self.out + '.redaction.log').read_bytes())
        self.assertIn('孙浩然', text.decode('utf-8'))

    def test_history_meta_reads_encrypted_mapping(self):
        import contract_app_server as app
        sid = 'a' * 12
        out_dir = Path(DATA_ROOT) / sid / 'out'
        out_dir.mkdir(parents=True)
        (out_dir / 'x.mapping.json').write_bytes(Path(self.out + '.mapping.json').read_bytes())
        meta = app.AppHandler._hist_meta(str(Path(DATA_ROOT) / sid))
        self.assertGreaterEqual(meta['count'] or 0, 2)

    def test_restore_still_works(self):
        restored = os.path.join(self.temp, 'back.txt')
        R.restore_file(source=self.out, out_path=restored,
                       mapping_path=self.out + '.mapping.json')
        # 引擎在末尾换行上历来有差异（还原不多不少地保留正文），只比内容
        self.assertEqual(Path(restored).read_text(encoding='utf-8').rstrip('\n'),
                         Path(self.source).read_text(encoding='utf-8').rstrip('\n'))

    def test_legacy_plaintext_mapping_still_loads(self):
        legacy = os.path.join(self.temp, 'legacy.mapping.json')
        Path(legacy).write_text('{"schema": "contract-mapping/v1", "items": []}', encoding='utf-8')
        self.assertFalse(VAULT.is_encrypted(legacy))
        self.assertEqual(VAULT.load(legacy)['schema'], 'contract-mapping/v1')


if __name__ == '__main__':
    unittest.main()
