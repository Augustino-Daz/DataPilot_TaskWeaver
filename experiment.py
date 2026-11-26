"""Run a real TaskWeaver experiment on a user-supplied file; no bundled dataset."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import tempfile
from dotenv import load_dotenv
from engine import load_data
from bridge import ask_taskweaver
from gemini_api import DEFAULT_MODEL,check_gemini

def main():
    root=Path(__file__).resolve().parent
    load_dotenv(root/'.env')
    parser=argparse.ArgumentParser()
    parser.add_argument('--file',required=True,help='Path to your CSV or XLSX')
    parser.add_argument('--sheet',help='Excel sheet name; omit to read the first sheet')
    parser.add_argument('--header',type=int,default=1,help='1-based header row')
    parser.add_argument('--separator',default='auto',choices=['auto',',',';','\t','|'])
    parser.add_argument('--model',default=os.getenv('GEMINI_MODEL',DEFAULT_MODEL))
    parser.add_argument('--question',required=True)
    args=parser.parse_args()
    work=root/'runs'/datetime.now().strftime('%Y%m%d_%H%M%S_%f')
    work.mkdir(parents=True,exist_ok=True)
    result={'status':'failed','scope':'Real TaskWeaver + Gemini; user-supplied file','model':args.model}
    try:
        path=Path(args.file)
        df=load_data(path.read_bytes(),path.name,0 if args.sheet is None else args.sheet,
                     args.header-1,args.separator)
        reply,trace=ask_taskweaver(args.question,df,work,model=args.model,
                                  filename=path.name,api_key=os.getenv('GEMINI_API_KEY',''))
        result.update(status='finished',reply=reply,result_folders=trace['result_folders'],
                      experiment=trace['experiment'])
    except Exception as exc: result['error']=str(exc)
    (work/'experiment_summary.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps(result,ensure_ascii=False,indent=2))
    print('Kết quả lưu tại:',work)
    return 0 if result['status']=='finished' else 1

if __name__=='__main__': raise SystemExit(main())
