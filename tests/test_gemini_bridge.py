import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
import pandas as pd
from bridge import prepare_project,ask_taskweaver
from gemini_api import GEMINI_BASE,compatible_arguments,require_key,clean_model,friendly_error,redact,CompatibleCompletions

class GeminiBridgeTests(unittest.TestCase):
    def test_planner_json_kept_and_unsupported_knobs_removed(self):
        original={"seed":12,"stop":["<EOS>"],"top_p":0,"frequency_penalty":0,
                  "presence_penalty":0,"model":"gemini-test","stream":True,
                  "messages":[],"response_format":{"type":"json_object"}}
        result=compatible_arguments(original)
        self.assertEqual(result["response_format"],{"type":"json_object"})
        self.assertTrue(result["stream"])
        for name in ("seed","stop","top_p","frequency_penalty","presence_penalty"):
            self.assertNotIn(name,result)
        self.assertIn("seed",original)
    def test_tools_preserved_without_json_response_format(self):
        tools=[{"type":"function","function":{"name":"analyze_uploaded_data"}}]
        result=compatible_arguments({"tools":tools,"tool_choice":"auto","stream":False,
                                     "response_format":{"type":"json_object"}})
        self.assertEqual(result["tools"],tools)
        self.assertEqual(result["tool_choice"],"auto")
        self.assertNotIn("response_format",result)
    def test_adapter_forwards_to_sdk(self):
        from unittest.mock import Mock
        sdk=Mock();sdk.create.return_value="actual-sdk-response"
        self.assertEqual(CompatibleCompletions(sdk).create(model="x",seed=2),"actual-sdk-response")
        sdk.create.assert_called_once_with(model="x")
    def test_key_missing_does_not_start_process(self):
        with patch.dict(os.environ,{"GEMINI_API_KEY":""}),patch("bridge.subprocess.run") as run:
            with self.assertRaises(ValueError):ask_taskweaver("x",pd.DataFrame({"a":[1]}),".")
            run.assert_not_called()
    def test_selected_sheet_project_has_no_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            project=prepare_project(tmp,pd.DataFrame({"value":[3,9]}),"sum")
            cfg=json.loads((project/"taskweaver_config.json").read_text())
            self.assertEqual(cfg["llm.api_base"],GEMINI_BASE)
            self.assertEqual(cfg["llm.api_key"],"INJECTED_AT_RUNTIME")
            self.assertEqual(pd.read_json(Path(tmp)/"uploaded.json",orient="table").value.tolist(),[3,9])
    def test_failed_worker_redacts_key_and_records_failed_attempt(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"TASKWEAVER_ROOT":tmp}):
            def fail(*a,**kw):
                payload=json.loads(kw["input"]); project=Path(payload["project"])
                (project/"worker_error.json").write_text('{"message":"failed"}')
                return SimpleNamespace(returncode=1,stdout="secret-xyz",stderr="error")
            with patch("bridge.subprocess.run",side_effect=fail):
                with self.assertRaises(RuntimeError):
                    ask_taskweaver("sum",pd.DataFrame({"a":[1]}),tmp,api_key="secret-xyz")
            self.assertFalse((Path(tmp)/"last_round.json").exists())
            record=json.loads((Path(tmp)/"experiments.jsonl").read_text())
            self.assertEqual(record["status"],"failed")
            self.assertNotIn("secret-xyz",next(Path(tmp).glob("agent_runs/*/project/worker.log")).read_text())
    def test_finished_round_preserves_separate_trace(self):
        with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,{"TASKWEAVER_ROOT":tmp}):
            def finish(*a,**kw):
                project=Path(json.loads(kw["input"])["project"])
                (project/"worker_result.json").write_text(json.dumps({"state":"finished","post_list":[
                    {"send_from":"Planner","send_to":"User","message":"Đã xong"}]}))
                return SimpleNamespace(returncode=0,stdout="",stderr="")
            with patch("bridge.subprocess.run",side_effect=finish):
                for _ in range(2):
                    reply,_=ask_taskweaver("sum",pd.DataFrame({"a":[1]}),tmp,api_key="test")
                    self.assertEqual(reply,"Đã xong")
            self.assertEqual(len(list(Path(tmp).glob("agent_runs/*/project/worker_result.json"))),2)

    def test_clean_model_and_400_details(self):
        self.assertEqual(clean_model("  gemini-2.5-flash  "),"gemini-2.5-flash")
        with self.assertRaises(ValueError): clean_model("gemini-3.5  -flash")
        err_key=RuntimeError("Error code: 400 - API key not valid. Please pass a valid API key.")
        self.assertIn("API key",friendly_error(err_key))
        err_other=RuntimeError("Error code: 400 - Invalid JSON payload received.")
        self.assertIn("Invalid JSON payload",friendly_error(err_other))

if __name__=="__main__":unittest.main()
