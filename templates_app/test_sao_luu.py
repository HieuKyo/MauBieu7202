"""Test tự sao lưu database hằng ngày (sao_luu.py)."""
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import date
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.test import SimpleTestCase, override_settings

from . import sao_luu


class SaoLuuHangNgayTests(SimpleTestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.thu_muc = self.tmp / 'sao_luu'
        self.db = self.tmp / 'db.sqlite3'
        self.c = sqlite3.connect(self.db)
        self.addCleanup(self.c.close)
        self.c.executescript('PRAGMA journal_mode=WAL; PRAGMA wal_autocheckpoint=0; CREATE TABLE t(x); INSERT INTO t VALUES (1);')
        p = mock.patch.object(sao_luu, 'THU_MUC', self.thu_muc)
        p.start()
        self.addCleanup(p.stop)
        cau_hinh = override_settings(DATABASES={**settings.DATABASES, 'default': {'NAME': self.db}}, SAO_LUU_THU_MUC_2='')
        cau_hinh.enable()
        self.addCleanup(cau_hinh.disable)
        self.hom_nay = self.thu_muc / f'db_{date.today():%Y-%m-%d}.zip'

    def _doc(self, zip_path):
        with zipfile.ZipFile(zip_path) as z:
            self.assertEqual(z.namelist(), ['db.sqlite3'])
            z.extractall(self.tmp / 'giai_nen')
        c = sqlite3.connect(self.tmp / 'giai_nen' / 'db.sqlite3')
        try:
            return [r[0] for r in c.execute('SELECT x FROM t ORDER BY x')]
        finally:
            c.close()

    def test_ban_sao_co_ca_du_lieu_trong_wal_va_moi_ngay_mot_ban(self):
        self.c.execute('INSERT INTO t VALUES (2)')
        self.c.commit()  # còn nằm ở -wal
        sao_luu.sao_luu_hom_nay()
        self.assertEqual(self._doc(self.hom_nay), [1, 2])
        self.assertEqual([f.name for f in self.thu_muc.iterdir()], [self.hom_nay.name])  # không sót file tạm

        self.c.execute('INSERT INTO t VALUES (3)')
        self.c.commit()
        sao_luu.sao_luu_hom_nay()
        self.assertEqual(self._doc(self.hom_nay), [1, 2])

    def test_giu_14_ban_moi_nhat_va_khong_dung_file_khac(self):
        self.thu_muc.mkdir()
        for i in range(1, 21):
            (self.thu_muc / f'db_2020-01-{i:02d}.zip').write_bytes(b'')
        (self.thu_muc / 'ban_giu_rieng.zip').write_bytes(b'')
        sao_luu.sao_luu_hom_nay()
        con = sorted(f.name for f in self.thu_muc.glob('db_*.zip'))
        self.assertEqual(con, [f'db_2020-01-{i:02d}.zip' for i in range(8, 21)] + [self.hom_nay.name])
        self.assertTrue((self.thu_muc / 'ban_giu_rieng.zip').exists())

    def test_chep_sang_o_thu_hai_ke_ca_khi_lan_dau_chua_cam_o(self):
        sao_luu.sao_luu_hom_nay()
        with override_settings(SAO_LUU_THU_MUC_2=str(self.tmp / 'o_khac' / 'mb')):
            sao_luu.sao_luu_hom_nay()
        self.assertEqual(self._doc(self.tmp / 'o_khac' / 'mb' / self.hom_nay.name), [1])

    def test_loi_giua_chung_khong_de_lai_ban_hong_va_khong_xoa_ban_cu(self):
        self.thu_muc.mkdir()
        for i in range(1, 21):
            (self.thu_muc / f'db_2020-01-{i:02d}.zip').write_bytes(b'')
        with mock.patch.object(sao_luu.zipfile, 'ZipFile', side_effect=OSError('hết chỗ')):
            with self.assertRaises(OSError):
                sao_luu.sao_luu_hom_nay()
        self.assertEqual(len(list(self.thu_muc.iterdir())), 20)
