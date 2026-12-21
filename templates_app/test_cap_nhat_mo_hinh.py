"""Test gói cập nhật LAN kèm mô hình AI chính tả (scripts/release/build_update.py + apply_update.py)."""
import hashlib
import importlib.util
import io
import json
import shutil
import sqlite3
import tempfile
import zipfile
from pathlib import Path
from unittest import mock

from django.conf import settings
from django.test import SimpleTestCase

RELEASE = settings.BASE_DIR / 'scripts' / 'release'


def _nap(ten):
    spec = importlib.util.spec_from_file_location(ten, RELEASE / f'{ten}.py')
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _h(b):
    return hashlib.sha256(b).hexdigest()


class DongGoiMoHinhTests(SimpleTestCase):
    def setUp(self):
        self.build = _nap('build_update')
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.mh = self.tmp / 'models' / 'vn_spell'
        self.mh.mkdir(parents=True)
        for i, f in enumerate(self.build.MO_HINH_FILES):
            (self.mh / f).write_bytes(f'mo hinh {i}'.encode())
        out = self.tmp / 'ban_cap_nhat'
        for k, v in {'ROOT': self.tmp, 'LOCAL_OUT': out, 'MO_HINH_DA_GOI': out / '.mo_hinh_da_dong_goi.json'}.items():
            p = mock.patch.object(self.build, k, v)
            p.start()
            self.addCleanup(p.stop)

    def test_lan_dau_hoi_va_kem(self):
        with mock.patch.object(self.build, 'ask', return_value=True) as ask:
            files = self.build.chon_mo_hinh(False)
        ask.assert_called_once()
        self.assertEqual(files['spiece.model'], _h(b'mo hinh 3'))

    def test_da_goi_roi_thi_khong_hoi(self):
        self.build.ghi_nho_mo_hinh(self.build.mo_hinh_hien_tai())
        with mock.patch.object(self.build, 'ask') as ask:
            self.assertIsNone(self.build.chon_mo_hinh(False))
        ask.assert_not_called()

    def test_mo_hinh_doi_thi_hoi_lai(self):
        self.build.ghi_nho_mo_hinh(self.build.mo_hinh_hien_tai())
        (self.mh / 'spiece.model').write_bytes(b'ban moi')
        with mock.patch.object(self.build, 'ask', return_value=False) as ask:
            self.assertIsNone(self.build.chon_mo_hinh(False))
        ask.assert_called_once()

    def test_bat_buoc_kem_khong_hoi(self):
        self.build.ghi_nho_mo_hinh(self.build.mo_hinh_hien_tai())
        with mock.patch.object(self.build, 'ask') as ask:
            self.assertIsNotNone(self.build.chon_mo_hinh(True))
        ask.assert_not_called()

    def test_khong_co_mo_hinh(self):
        (self.mh / 'spiece.model').unlink()
        self.assertIsNone(self.build.chon_mo_hinh(True))

    def test_ghi_goi_chep_mo_hinh(self):
        manifest = {'version': 'x', 'mo_hinh': {'thu_muc': self.build.MO_HINH_REL,
                                                 'files': self.build.mo_hinh_hien_tai()}}
        target = self.build.ghi_goi(self.tmp, 'x', manifest, b'zip')
        self.assertEqual((target / 'mo_hinh' / 'spiece.model').read_bytes(), b'mo hinh 3')
        self.assertEqual(self.build.dung_luong_mo_hinh(manifest), sum(len(f'mo hinh {i}') for i in range(4)))


class ApDungMoHinhTests(SimpleTestCase):
    """Chạy do_update trên một thư mục cài đặt giả; pip/migrate/collectstatic được giả lập."""

    def setUp(self):
        self.apply = _nap('apply_update')
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.target = self.tmp / 'MauBieu'
        (self.target / 'wordgen').mkdir(parents=True)
        (self.target / 'manage.py').write_text('')
        (self.target / 'wordgen' / 'settings.py').write_text('')
        (self.target / 'VERSION').write_text('1')
        self.pkg = self.tmp / 'goi'
        (self.pkg / 'mo_hinh').mkdir(parents=True)
        self.files = {'a.onnx': b'AAA', 'spiece.model': b'SSS'}
        for f, b in self.files.items():
            (self.pkg / 'mo_hinh' / f).write_bytes(b)
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, 'w') as zf:
            zf.writestr('templates_app/moi.py', 'x = 1')
        (self.pkg / 'files.zip').write_bytes(buf.getvalue())
        self.manifest = {'version': '2', 'base': '1', 'full': False, 'changed': ['templates_app/moi.py'],
                         'deleted': [], 'pip_install': False,
                         'mo_hinh': {'thu_muc': 'models/vn_spell', 'files': {f: _h(b) for f, b in self.files.items()}}}
        for k, v in {'PKG_DIR': self.pkg, 'wait_server_stopped': lambda: None,
                     'ask': lambda *a, **k: True}.items():
            p = mock.patch.object(self.apply, k, v)
            p.start()
            self.addCleanup(p.stop)

    def _chay(self, run=lambda *a: None):
        (self.pkg / 'manifest.json').write_text(json.dumps(self.manifest), encoding='utf-8')
        with mock.patch.object(self.apply, 'run', run):
            code = self.apply.do_update(self.target)
        if self.apply.log_file:
            self.apply.log_file.close()
            self.apply.log_file = None
        return code

    def test_chep_mo_hinh_moi(self):
        self.assertEqual(self._chay(), 0)
        d = self.target / 'models' / 'vn_spell'
        self.assertEqual((d / 'a.onnx').read_bytes(), b'AAA')
        self.assertEqual((d / 'spiece.model').read_bytes(), b'SSS')
        self.assertEqual((self.target / 'VERSION').read_text(), '2')

    def test_da_co_thi_bo_qua(self):
        d = self.target / 'models' / 'vn_spell'
        d.mkdir(parents=True)
        for f, b in self.files.items():
            (d / f).write_bytes(b)
        self.assertEqual(self.apply.mo_hinh_can_chep(self.target, self.manifest['mo_hinh']), [])
        (d / 'a.onnx').write_bytes(b'cu')
        self.assertEqual([f for f, _ in self.apply.mo_hinh_can_chep(self.target, self.manifest['mo_hinh'])], ['a.onnx'])
        self.assertEqual(self._chay(), 0)
        self.assertEqual((d / 'a.onnx').read_bytes(), b'AAA')

    def test_loi_thi_xoa_mo_hinh_vua_them(self):
        def run(target, *args):
            if 'migrate' in args:
                raise RuntimeError('migrate lỗi')
        self.assertEqual(self._chay(run), 1)
        self.assertFalse((self.target / 'models' / 'vn_spell' / 'a.onnx').exists())
        self.assertFalse((self.target / 'templates_app' / 'moi.py').exists())
        self.assertEqual((self.target / 'VERSION').read_text(), '1')

    def test_file_trong_goi_hong(self):
        (self.pkg / 'mo_hinh' / 'a.onnx').write_bytes(b'HONG')
        self.assertEqual(self._chay(), 1)
        d = self.target / 'models' / 'vn_spell'
        self.assertFalse((d / 'a.onnx').exists())
        self.assertEqual(list(d.glob('*.dang_chep')), [])

    def test_goi_khong_kem_mo_hinh(self):
        del self.manifest['mo_hinh']
        self.assertEqual(self._chay(), 0)
        self.assertFalse((self.target / 'models').exists())


class SaoLuuWalTests(SimpleTestCase):
    """Server bị tắt ngang: dữ liệu mới còn ở db.sqlite3-wal, sao lưu và khôi phục không được mất hay lẫn."""

    def test_sao_luu_va_khoi_phuc(self):
        ap = _nap('apply_update')
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        mo, may, bk = tmp / 'mo.sqlite3', tmp / 'may', tmp / 'bk'
        may.mkdir()
        (bk / 'files').mkdir(parents=True)

        def doc(f):
            c = sqlite3.connect(f)
            try:
                return [r[0] for r in c.execute('SELECT x FROM t ORDER BY x')], c.execute('PRAGMA integrity_check').fetchone()[0]
            finally:
                c.close()

        def tat_ngang():
            """Chép cả db và -wal lúc còn đang mở, giống trạng thái sau khi mất điện."""
            for duoi in ('', '-wal'):
                shutil.copy2(f'{mo}{duoi}', may / f'db.sqlite3{duoi}')

        c = sqlite3.connect(mo)
        self.addCleanup(c.close)
        c.executescript('PRAGMA journal_mode=WAL; PRAGMA wal_autocheckpoint=0; CREATE TABLE t(x); INSERT INTO t VALUES (1);')
        c.execute('PRAGMA wal_checkpoint(TRUNCATE)')
        c.execute('INSERT INTO t VALUES (2)')
        c.commit()
        tat_ngang()
        ap.chep_db(may / 'db.sqlite3', bk / 'db.sqlite3')
        self.assertEqual(doc(bk / 'db.sqlite3'), ([1, 2], 'ok'))

        c.executemany('INSERT INTO t VALUES (?)', [(i,) for i in range(3, 3000)])
        c.commit()
        tat_ngang()
        (bk / 'restore.json').write_text(json.dumps({'added': [], 'existed': [], 'db': True, 'old_version': ''}), encoding='utf-8')
        with mock.patch.object(ap, 'run'), mock.patch.object(ap, 'log'):
            ap.restore(may, bk)
        self.assertEqual(doc(may / 'db.sqlite3'), ([1, 2], 'ok'))
