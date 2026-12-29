"""Đọc Excel bằng python-calamine phải cho dữ liệu giống hệt cách đọc cũ (openpyxl)."""
import io
import os
import tempfile
from datetime import datetime
from unittest import mock

import pandas as pd
from django.test import SimpleTestCase
from pandas.testing import assert_frame_equal

from .report_views import _read_excel_nhanh


class DocExcelNhanhTests(SimpleTestCase):
    def setUp(self):
        buf = io.BytesIO()
        pd.DataFrame({
            'so_tk': ['0012345678901', None, '7202205160708'],
            'so_nguyen': [7202205160708, None, 5],
            'so_tien': [1500000, -0.25, 1e12],
            'ngay': [datetime(2026, 3, 4), None, datetime(2026, 12, 31, 8, 30)],
            'ten': ['Nguyễn Văn A', ' có cách ', 'NA'],
        }).to_excel(buf, index=False)
        self.data = buf.getvalue()

    def test_giong_het_cach_doc_cu(self):
        for kw in ({}, {'dtype': str}, {'dtype': {'so_tk': str}}, {'header': None}):
            with self.subTest(kw=kw):
                cu = pd.read_excel(io.BytesIO(self.data), engine='openpyxl', **kw)
                moi = pd.read_excel(io.BytesIO(self.data), engine='calamine', **kw)
                assert_frame_equal(cu, moi)
                assert_frame_equal(cu, _read_excel_nhanh(io.BytesIO(self.data), **kw))

    def test_nhan_duong_dan(self):
        fd, path = tempfile.mkstemp(suffix='.xlsx')
        try:
            with os.fdopen(fd, 'wb') as f:
                f.write(self.data)
            self.assertEqual(len(_read_excel_nhanh(path)), 3)
        finally:
            os.remove(path)

    def test_calamine_loi_thi_doc_cach_cu(self):
        goc = pd.read_excel

        def hong(*args, **kwargs):
            if kwargs.get('engine') == 'calamine':
                raise ImportError('chưa cài')
            return goc(*args, **kwargs)

        with mock.patch('templates_app.report_views.pd.read_excel', side_effect=hong):
            self.assertEqual(len(_read_excel_nhanh(io.BytesIO(self.data), dtype=str)), 3)
