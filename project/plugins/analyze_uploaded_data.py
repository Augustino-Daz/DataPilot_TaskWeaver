import json
import sys
from pathlib import Path
from taskweaver.plugin import Plugin, register_plugin

@register_plugin
class AnalyzeUploadedData(Plugin):
    def __call__(self, spec_json: str):
        root = self.config["python_root"]
        if root not in sys.path:
            sys.path.insert(0, root)
        import pandas as pd
        from engine import validate_frame, run_analysis
        source = Path(self.config["input_file"])
        spec = json.loads(spec_json)
        df = validate_frame(pd.read_json(source,orient='table'))
        result, folder = run_analysis(df, spec, self.config['output_dir'],
            self.config.get('source_name','uploaded.xlsx'),self.config['question'],
            csv_separator=self.config.get('csv_separator',';'))
        return json.dumps(result, ensure_ascii=False)
