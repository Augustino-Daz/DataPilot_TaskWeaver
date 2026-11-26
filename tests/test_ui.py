import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from streamlit.testing.v1 import AppTest
from engine import run_analysis
from test_upload_exports import workbook_bytes
ROOT=Path(__file__).resolve().parents[1]
WORKBOOK=workbook_bytes()

class Uploaded:
    name='own.xlsx'
    def getvalue(self): return WORKBOOK

class InterfaceTests(unittest.TestCase):
    def run_app(self,app=None,uploaded=None):
        app=app or AppTest.from_file(str(ROOT/'app.py'),default_timeout=30)
        with patch('streamlit.file_uploader',return_value=uploaded):
            return app.run()

    def data_app(self):
        at=self.run_app(uploaded=Uploaded())
        next(x for x in at.selectbox if x.label=='Sheet dữ liệu').select('Doanh số')
        at=self.run_app(at,Uploaded())
        next(x for x in at.number_input if x.label=='Dòng chứa tên cột').set_value(2)
        return self.run_app(at,Uploaded())

    def test_no_upload_no_sample_no_builder(self):
        at=self.run_app()
        self.assertEqual(len(at.exception),0)
        self.assertEqual(len(at.metric),0)
        self.assertTrue(any('Tải file' in x.value for x in at.info))
        self.assertFalse(any('UCI' in x.label for x in at.checkbox))

    def test_sheet_and_header_import_every_column(self):
        at=self.data_app()
        self.assertEqual(len(at.exception),0)
        self.assertEqual([m.value for m in at.metric],['3','4','0','0'])
        self.assertEqual([t.label for t in at.tabs],['Dữ liệu','Hội thoại','Kết quả và báo cáo'])
        self.assertTrue(any(getattr(x,'value',None).shape==(3,4) for x in at.dataframe))

    def test_gemini_missing_key_is_readable_error(self):
        at=self.data_app()
        next(x for x in at.text_input if x.label=='Gemini API key').set_value('')
        at.chat_input[0].set_value('Tổng doanh thu')
        at=self.run_app(at,Uploaded())
        self.assertEqual(len(at.exception),0)
        self.assertTrue(any('API key' in x.value for x in at.error))

    def test_chat_exports_real_table_and_clear_resets_context(self):
        at=self.data_app()
        def fake_agent(question,df,workspace,*args,**kwargs):
            _,folder=run_analysis(df,{'operation':'aggregate','value':'Doanh thu','group':'Ngày bán',
                                    'aggregation':'sum','period':'month','chart':'line'},
                                 Path(workspace)/'results','own.xlsx',question)
            return 'Đã phân tích dữ liệu.',{'result_folders':[str(folder)]}
        at.chat_input[0].set_value('Vẽ biểu đồ doanh thu theo tháng')
        with patch('bridge.ask_taskweaver',side_effect=fake_agent):
            at=self.run_app(at,Uploaded())
        self.assertEqual(len(at.exception),0)
        self.assertEqual(len(at.session_state.results),1)
        self.assertEqual(at.session_state.messages[-1]['role'],'assistant')
        labels=[x.label for x in at.get('download_button')]
        self.assertIn('Tải result.xlsx',labels)
        self.assertIn('Tải result.csv',labels)
        self.assertIn('Tải chart.png',labels)
        next(x for x in at.button if x.label=='Xóa lịch sử hội thoại').click()
        at=self.run_app(at,Uploaded())
        self.assertEqual(at.session_state.messages,[])
        self.assertEqual(len(at.session_state.results),1)

    def test_503_is_friendly_in_check(self):
        at=self.run_app()
        next(x for x in at.button if x.label=='Kiểm tra Gemini').click()
        with patch('gemini_api.check_gemini',side_effect=RuntimeError('Error 503: Gemini không phản hồi.')):
            at=self.run_app(at)
        self.assertEqual(len(at.exception),0)
        self.assertTrue(any(x.value=='Error 503: Gemini không phản hồi.' for x in at.error))

if __name__=='__main__': unittest.main()
