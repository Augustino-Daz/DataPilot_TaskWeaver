import importlib.util
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from engine import load_data,analyze,profile,run_analysis,csv_bytes,report_html
from bridge import prepare_project,user_message

class AnalyticsTests(unittest.TestCase):
    def setUp(self):
        self.df=pd.DataFrame({"ngay":["2026-01-01","2026-01-02","2026-02-01"],"nhom":["A","B","A"],"gia_tri":[10.,20.,30.]})
    def spec(self,**kwargs):
        return dict(operation="aggregate",value="gia_tri",group="nhom",aggregation="sum",chart="none",**kwargs)
    def test_csv_roundtrip(self):
        df=load_data(self.df.to_csv(index=False).encode(),"x.csv"); self.assertEqual(df.shape,(3,3))
    def test_excel_sheet(self):
        b=io.BytesIO()
        with pd.ExcelWriter(b,engine="openpyxl") as w:
            self.df.to_excel(w,sheet_name="Data",index=False)
        self.assertEqual(load_data(b.getvalue(),"x.xlsx","Data").shape,(3,3))
    def test_semicolon_csv(self):
        self.assertEqual(load_data(b"a;b\n1;2\n","x.csv").shape,(1,2))
    def test_empty_rejected(self):
        with self.assertRaises(ValueError): load_data(b"","x.csv")
    def test_unsupported_file(self):
        with self.assertRaises(ValueError): load_data(b"x","x.pdf")
    def test_file_limit(self):
        with self.assertRaises(ValueError): load_data(b" "*(10*1024*1024+1),"x.csv")
    def test_duplicate_headers_after_strip(self):
        with self.assertRaises(ValueError): load_data(b"a, a\n1,2","x.csv")
    def test_sum_independent_expected(self):
        result,_,_,_=analyze(self.df,self.spec())
        self.assertEqual(result["sum_gia_tri"].tolist(),[40.,20.])
    def test_mean(self):
        s=self.spec(); s["aggregation"]="mean"
        self.assertEqual(analyze(self.df,s)[0]["mean_gia_tri"].tolist(),[20.,20.])
    def test_month_aggregation(self):
        s=self.spec(); s.update(group="ngay",period="month")
        self.assertEqual(analyze(self.df,s)[0]["sum_gia_tri"].tolist(),[30.,30.])
    def test_missing_not_zero_filled(self):
        df=self.df.copy(); df.loc[1,"gia_tri"]=np.nan
        table,_,notes,_=analyze(df,self.spec())
        self.assertEqual(table.iloc[0,-1],40); self.assertTrue(any("1 dòng thiếu" in n for n in notes))
    def test_nonnumeric_rejected(self):
        df=self.df.astype({"gia_tri":"object"}); df.loc[0,"gia_tri"]="oops"
        with self.assertRaises(ValueError): analyze(df,self.spec())
    def test_invalid_column(self):
        s=self.spec(); s["value"]="unknown"
        with self.assertRaises(ValueError): analyze(self.df,s)
    def test_no_silent_duplicate_removal(self):
        df=pd.concat([self.df,self.df.iloc[:1]],ignore_index=True)
        s=self.spec(); first=analyze(df,s)[0].iloc[0,-1]; s["drop_duplicates"]=True
        second=analyze(df,s)[0].iloc[0,-1]
        self.assertEqual((first,second),(50.,40.))
    def test_filter(self):
        s=self.spec(filters=[{"column":"gia_tri","operator":"gt","value":15}])
        self.assertEqual(analyze(self.df,s)[0]["sum_gia_tri"].tolist(),[30.,20.])
    def test_filter_empty(self):
        with self.assertRaises(ValueError): analyze(self.df,self.spec(filters=[{"column":"nhom","operator":"eq","value":"C"}]))
    def test_png(self):
        s=self.spec(); s["chart"]="bar"
        self.assertTrue(analyze(self.df,s)[3].startswith(b"\x89PNG"))
    def test_negative_pie_rejected(self):
        df=self.df.copy(); df.loc[0,"gia_tri"]=-100
        s=self.spec(); s["chart"]="pie"
        with self.assertRaises(ValueError): analyze(df,s)
    def test_ambiguous_date_rejected(self):
        df=self.df.copy(); df["ngay"]=["01/02/2026"]*3
        s=self.spec(); s.update(group="ngay",period="month")
        with self.assertRaises(ValueError): analyze(df,s)
    def test_explicit_date_format(self):
        df=self.df.copy(); df["ngay"]=["01/02/2026"]*3
        s=self.spec(); s.update(group="ngay",period="month",date_format="%d/%m/%Y")
        self.assertEqual(analyze(df,s)[0].iloc[0,0],"2026-02")
    def test_infinity_rejected(self):
        df=self.df.copy(); df.loc[0,"gia_tri"]=float("inf")
        with self.assertRaises(ValueError): analyze(df,self.spec())
    def test_profile(self):
        self.assertEqual(profile(self.df)["rows"],3)
        self.assertIn("3 dòng",analyze(self.df,{"operation":"profile"})[1])
    def test_report_html_escape(self):
        b=report_html("<x>","<script>",self.df,"<b>",["<i>"],None,{})
        self.assertNotIn(b"<script>",b); self.assertIn(b"&lt;script&gt;",b)
    def test_csv_formula_protected(self):
        b=csv_bytes(pd.DataFrame({"name":["=SUM(1)","+x","safe"]}))
        self.assertIn("'=SUM(1)",b.decode("utf-8-sig"))
    def test_artifacts_consistent(self):
        with tempfile.TemporaryDirectory() as d:
            spec=self.spec(); spec["chart"]="bar"
            result,folder=run_analysis(self.df,spec,d,question="test")
            self.assertEqual(len(result["artifacts"]),4)
            self.assertEqual(pd.read_csv(folder/"result.csv",sep=";").iloc[0,-1],40)
            self.assertIn("40.00",(folder/"report.html").read_text())
    def test_bridge_config_selected_sheet(self):
        with tempfile.TemporaryDirectory() as d:
            p=prepare_project(d,self.df,"Q","https://generativelanguage.googleapis.com/v1beta/openai/","model")
            cfg=json.loads((p/"taskweaver_config.json").read_text())
            self.assertEqual(cfg["session.roles"],["planner","code_interpreter_plugin_only"])
            self.assertEqual(pd.read_json(Path(d)/"uploaded.json",orient="table").shape,self.df.shape)
    def test_framework_user_reply_key(self):
        self.assertIn("Table schema",user_message("Q",self.df,[]))
    def test_unrecognized_spec_rejected(self):
        with self.assertRaises(ValueError): analyze(self.df,self.spec(code="os.remove"))
    def test_top_n_sort_desc_and_barh_with_many_groups(self):
        big=pd.DataFrame({"quoc_gia":[f"C{i}" for i in range(120)],"doanh_thu":[float(i*10) for i in range(120)]})
        res,text,notes,png=analyze(big,{"operation":"aggregate","value":"doanh_thu","group":"quoc_gia",
                                        "aggregation":"sum","chart":"barh","sort_desc":True,"top_n":10})
        self.assertEqual(len(res),10)
        self.assertEqual(res.iloc[0,0],"C119")
        self.assertEqual(res.iloc[0,1],1190.0)
        self.assertTrue(png.startswith(b"\x89PNG"))
        self.assertTrue(any("top 10" in n for n in notes))

if __name__=="__main__": unittest.main(verbosity=2)
