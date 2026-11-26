"""Optional genuine TaskWeaver initialization and direct plugin check; no LLM/kernel."""
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import pandas as pd
import yaml
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sys.path.insert(0,os.getenv('TASKWEAVER_ROOT') or str(ROOT/'_vendor/TaskWeaver'))

def main():
    from taskweaver.app.app import TaskWeaverApp
    from bridge import prepare_project
    from gemini_api import install_taskweaver_transport
    from engine import read_result_table
    with tempfile.TemporaryDirectory() as tmp:
        df=pd.DataFrame({'Ngày bán':pd.to_datetime(['2026-01-01','2026-01-20','2026-02-02']),
                         'Sản phẩm':['A','B','A'],'Doanh thu':[100,70,40]})
        project=prepare_project(tmp,df,'Tính tổng Doanh thu theo tháng và vẽ biểu đồ đường',filename='own.xlsx')
        install_taskweaver_transport()
        app=TaskWeaverApp(app_dir=str(project),config={'llm.api_key':'TEST_NO_NETWORK'})
        try:
            assert app.get_session().session_id
        finally: app.stop()
        schema=yaml.safe_load((project/'plugins/analyze_uploaded_data.yaml').read_text(encoding='utf-8'))
        spec=importlib.util.spec_from_file_location('checked_plugin',project/'plugins/analyze_uploaded_data.py')
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        plugin=module.AnalyzeUploadedData('analyze_uploaded_data',None,schema['configurations'])
        result=json.loads(plugin(json.dumps({'operation':'aggregate','value':'Doanh thu','group':'Ngày bán',
                                            'aggregation':'sum','period':'month','chart':'line'})))
        folder=Path(tmp)/'results'/result['run_id']
        table,_=read_result_table(folder)
        assert table.iloc[:,-1].tolist()==[170,40]
        assert (folder/'chart.png').exists()
        checked={'framework_initialization':'passed','session_initialization':'passed','real_plugin_direct_call':'passed',
                 'exported_rows':result['rows'],'exported_columns':result['columns'],'csv_xlsx_png':'passed',
                 'live_Gemini':'not run; no API key supplied','CES_kernel':'not included in this direct-call test',
                 'scope':'Temporary synthetic workbook data only; no app default dataset'}
        evidence=ROOT/'evidence';evidence.mkdir(exist_ok=True)
        (evidence/'framework_direct_check.json').write_text(json.dumps(checked,ensure_ascii=False,indent=2),encoding='utf-8')
        print(json.dumps(checked,ensure_ascii=False,indent=2))

if __name__=='__main__': main()
