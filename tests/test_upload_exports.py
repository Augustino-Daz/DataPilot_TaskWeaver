import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import pandas as pd
from openpyxl import Workbook
from PIL import Image
from engine import load_data,run_analysis,read_result_table,sheet_names
from bridge import prepare_project
from session_state import clear_history,clear_results,reset_source,sync_results
from gemini_api import friendly_error

def workbook_bytes():
    book=Workbook();cover=book.active;cover.title='Bìa'
    cover.append(['BÁO CÁO KINH DOANH'])
    sheet=book.create_sheet('Doanh số')
    sheet.append(['BÁO CÁO THÁNG'])
    sheet.append(['Ngày bán','Sản phẩm','Doanh thu','Ghi chú'])
    sheet.append([pd.Timestamp('2026-01-01').to_pydatetime(),'A',100,'Có dấu, có dấu phẩy'])
    sheet.append([pd.Timestamp('2026-01-20').to_pydatetime(),'B',70,'Có; dấu chấm phẩy'])
    sheet.append([pd.Timestamp('2026-02-02').to_pydatetime(),'A',40,'Dòng cuối'])
    stream=io.BytesIO();book.save(stream);return stream.getvalue()

class UploadExportTests(unittest.TestCase):
    def setUp(self):
        self.df=load_data(workbook_bytes(),'sales.xlsx','Doanh số',1)
        self.spec={'operation':'aggregate','value':'Doanh thu','group':'Ngày bán',
                   'aggregation':'sum','period':'month','chart':'line'}

    def test_multiple_sheets_and_header_row(self):
        self.assertEqual(sheet_names(workbook_bytes(),'sales.xlsx'),['Bìa','Doanh số'])
        self.assertEqual(self.df.shape,(3,4))
        self.assertEqual(self.df['Doanh thu'].tolist(),[100,70,40])
        self.assertEqual(self.df['Ghi chú'].iloc[-1],'Dòng cuối')

    def test_header_only_rejected(self):
        with self.assertRaisesRegex(ValueError,'tiêu đề'):
            load_data(b'a;b;c\n','empty.csv')

    def test_csv_separator_override_and_quotes(self):
        raw='Tên;Giá trị;Ghi chú\nA;12;"có, phẩy; và chấm phẩy"\nB;8;cuối\n'.encode('utf-8-sig')
        df=load_data(raw,'own.csv',separator=';')
        self.assertEqual(df.shape,(2,3))
        self.assertEqual(df['Giá trị'].sum(),20)
        self.assertEqual(df['Ghi chú'].iloc[0],'có, phẩy; và chấm phẩy')

    def test_snapshot_preserves_excel_values_and_dates(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=prepare_project(tmp,self.df,'test',filename='sales.xlsx')
            restored=pd.read_json(Path(tmp)/'uploaded.json',orient='table')
            pd.testing.assert_frame_equal(restored,self.df)
            import yaml
            cfg=yaml.safe_load((p/'plugins/analyze_uploaded_data.yaml').read_text(encoding='utf-8'))
            self.assertEqual(cfg['configurations']['source_name'],'sales.xlsx')

    def test_monthly_xlsx_csv_and_nonempty_png(self):
        with tempfile.TemporaryDirectory() as tmp:
            result,folder=run_analysis(self.df,self.spec,tmp,'sales.xlsx','Vẽ biểu đồ doanh thu theo tháng')
            self.assertEqual((result['rows'],result['columns']),(2,2))
            self.assertTrue(result['chart_created'])
            excel,info=read_result_table(folder)
            csv=pd.read_csv(folder/'result.csv',sep=';',encoding='utf-8-sig')
            self.assertEqual(excel.iloc[:,-1].tolist(),[170,40])
            pd.testing.assert_frame_equal(excel,csv)
            self.assertEqual((folder/'result.csv').read_bytes()[:3],b'\xef\xbb\xbf')
            with Image.open(folder/'chart.png') as img:
                self.assertGreater(img.width,500)
                self.assertGreater(len(img.convert('RGB').getcolors(img.width*img.height)),10)

    def test_rows_export_keeps_all_columns_and_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            result,folder=run_analysis(self.df,{'operation':'rows'},tmp)
            excel,_=read_result_table(folder)
            self.assertEqual(excel.shape,(3,4))
            self.assertEqual(excel['Ghi chú'].iloc[-1],'Dòng cuối')
            self.assertFalse(result['chart_created'])

    def test_comma_csv_supported(self):
        with tempfile.TemporaryDirectory() as tmp:
            result,folder=run_analysis(self.df,self.spec,tmp,csv_separator=',')
            csv=pd.read_csv(folder/'result.csv')
            self.assertEqual(csv.iloc[:,-1].tolist(),[170,40])
            self.assertEqual(result['csv_separator'],',')

    def test_chart_request_not_silently_replaced_with_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(ValueError,'yêu cầu biểu đồ'):
                run_analysis(self.df,{'operation':'profile'},tmp,question='Vẽ biểu đồ doanh thu')
            self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_empty_export_is_rejected_without_partial_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch('engine.analyze',return_value=(pd.DataFrame(columns=['a','b']),'empty',[],None)):
                with self.assertRaisesRegex(ValueError,'trống'):
                    run_analysis(self.df,{},tmp)
            self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_export_validation_failure_cleans_partial_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch('engine.csv_bytes',return_value=b'a;b\n'):
                with self.assertRaisesRegex(ValueError,'không khớp'):
                    run_analysis(self.df,self.spec,tmp)
            self.assertEqual(list(Path(tmp).iterdir()),[])

    def test_clear_history_does_not_delete_results(self):
        state={'messages':[{'role':'user','content':'old'}],'last_error':'error','results':['result-folder']}
        clear_history(state)
        self.assertEqual(state['messages'],[])
        self.assertEqual(state['last_error'],'')
        self.assertEqual(state['results'],['result-folder'])

    def test_changing_sheet_clears_old_context_and_outputs(self):
        with tempfile.TemporaryDirectory() as tmp:
            state={'workspace':tmp,'data_id':'old','messages':['old'],'results':['old']}
            (Path(tmp)/'last_round.json').write_text('{}')
            reset_source(state,'new-sheet')
            self.assertEqual(state['results'],[])
            self.assertEqual(state['messages'],[])
            self.assertFalse((Path(tmp)/'last_round.json').exists())

    def test_503_message_exact_for_sdk_and_wrapped_errors(self):
        exc=RuntimeError('overloaded');exc.status_code=503
        self.assertEqual(friendly_error(exc),'Error 503: Gemini không phản hồi.')
        self.assertEqual(friendly_error(RuntimeError('OpenAI API returned Error code: 503 - overloaded')),
                         'Error 503: Gemini không phản hồi.')

    def test_sync_results_recovers_disk_runs_and_preserves_question(self):
        import time
        with tempfile.TemporaryDirectory() as tmp:
            work=Path(tmp)
            r1,f1=run_analysis(self.df,{'operation':'profile'},work/'agent_runs/run1/results','sales.xlsx','Câu hỏi 1')
            time.sleep(0.02)
            r2,f2=run_analysis(self.df,self.spec,work/'agent_runs/run2/results','sales.xlsx','Câu hỏi 2')
            self.assertEqual(r1['question'],'Câu hỏi 1')
            self.assertIn('created_at',r2)
            state={'results':[str(f1)]}
            synced=sync_results(state,work)
            self.assertEqual(synced,[str(f1),str(f2)])
            clear_results(state,work)
            self.assertEqual(state['results'],[])
            self.assertEqual(sync_results(state,work),[])

if __name__=='__main__': unittest.main()
