import json
import sys
import traceback
from pathlib import Path
from gemini_api import install_taskweaver_transport,friendly_error,redact

def main():
    payload=json.load(sys.stdin); project=Path(payload["project"]); key=payload["api_key"]; app=None
    try:
        install_taskweaver_transport()
        from taskweaver.app.app import TaskWeaverApp
        from taskweaver.module.event_emitter import SessionEventHandler, RoundEventType
        errors=[]
        class Errors(SessionEventHandler):
            def handle(self,event):
                if event.t == RoundEventType.round_error: errors.append(event.msg)
        app=TaskWeaverApp(app_dir=str(project),config={"llm.api_key":key})
        result=app.get_session().send_message(payload['message'],event_handler=Errors()).to_dict()
        if errors: result['error']='\n'.join(errors)
        (project/"worker_result.json").write_text(redact(json.dumps(result,ensure_ascii=False,indent=2),key),encoding="utf-8")
    except Exception as exc:
        (project/"worker_error.json").write_text(json.dumps({"message":friendly_error(exc)},ensure_ascii=False),encoding="utf-8")
        print(redact(traceback.format_exc(),key),file=sys.stderr)
        return 1
    finally:
        if app is not None:
            try: app.stop()
            except Exception: print("Không đóng được một tiến trình kernel.",file=sys.stderr)
        for path in project.rglob("*"):
            if path.is_file() and path.suffix in (".json",".jsonl",".txt",".log",".yaml",".yml"):
                try:
                    text=path.read_text(encoding="utf-8")
                    if key in text: path.write_text(redact(text,key),encoding="utf-8")
                except (OSError,UnicodeError): pass
    return 0
if __name__=="__main__": sys.exit(main())
