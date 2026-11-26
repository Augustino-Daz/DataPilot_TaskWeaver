
import json
import os
from types import SimpleNamespace
GEMINI_BASE="https://generativelanguage.googleapis.com/v1beta/openai/"
DEFAULT_MODEL=os.getenv("GEMINI_MODEL","gemini-2.5-flash").strip()

def require_key(key=""):
    key=(key or os.getenv("GEMINI_API_KEY","")).strip()
    if not key: raise ValueError("Nhập Gemini API key ở thanh bên hoặc đặt GEMINI_API_KEY trong .env.")
    return key

def clean_model(model=""):
    name=(model or DEFAULT_MODEL).strip()
    if not name or any(ch.isspace() for ch in name):
        raise ValueError(f"Tên mô hình Gemini không hợp lệ: {name!r}. Hãy bỏ khoảng trắng hoặc chọn từ danh sách mô hình.")
    return name

def redact(text,key=""):
    return str(text).replace(key,"[REDACTED]") if key else str(text)

def friendly_error(exc):
    import re
    raw=str(exc).strip()
    status=getattr(exc,"status_code",None)
    if status is None:
        match=re.search(r'(?:Error code:|status code[=:]?)\s*(400|401|403|404|429|500|502|503|504)',raw,re.I)
        if match: status=int(match.group(1))
    if status==503: return 'Error 503: Gemini không phản hồi.'
    if status in (401,403): return "Gemini từ chối khóa hoặc quyền truy cập. Kiểm tra API key và dự án."
    if status==429: return "Gemini hết quota hoặc giới hạn tốc độ (429). Kiểm tra hạn mức rồi thử lại."
    if status==404: return "Không tìm thấy mô hình. Tải danh sách mô hình rồi chọn tên được cấp cho khóa của bạn."
    if status==400:
        low=raw.lower()
        if "api key not valid" in low or "api_key_invalid" in low:
            return "API key Gemini không hợp lệ (400). Kiểm tra lại khóa API và bỏ khoảng trắng thừa."
        detail=raw.splitlines()[0][:400] if raw else ""
        base="Gemini từ chối cấu trúc yêu cầu (400). Kiểm tra tên mô hình, hỗ trợ JSON và function calling."
        return f"{base} Chi tiết: {detail}" if detail else base
    detail=raw.splitlines()[0] if raw else type(exc).__name__
    return 'Yêu cầu chưa hoàn tất: '+detail[:600]

def client_for(key):
    from openai import OpenAI
    return OpenAI(api_key=require_key(key),base_url=GEMINI_BASE,timeout=240,max_retries=3)

NON_CHAT_TOKENS=("embedding","tts","image","imagen","veo","audio","robotics","computer-use","aqa","bisection","live")

def list_models(key=""):
    key=require_key(key)
    try:
        with client_for(key) as client:
            return sorted(x.id.removeprefix("models/") for x in client.models.list()
                          if "gemini" in x.id.lower() and not any(tok in x.id.lower() for tok in NON_CHAT_TOKENS))
    except Exception as exc: raise RuntimeError(redact(friendly_error(exc),key)) from None

def compatible_arguments(kwargs):
    args=dict(kwargs)
    if isinstance(args.get("model"),str): args["model"]=args["model"].strip()
    for name in ("seed","frequency_penalty","presence_penalty","stop"): args.pop(name,None)
    if args.get("top_p")==0: args.pop("top_p")
    if args.get("tools"): args.pop("response_format",None)
    for name in ("extra_body","response_format"):
        if not args.get(name): args.pop(name,None)
    return args

class CompatibleCompletions:
    def __init__(self,completions): self.completions=completions
    def create(self,**kwargs): return self.completions.create(**compatible_arguments(kwargs))

def patch_plugin_only_attachment():
    """Upstream TaskWeaver (commit d44ddef) gọi AttachmentType.python nhưng enum không có thành viên này.
    Ánh xạ nó sang reply_content (nơi bộ sinh code thường lưu mã). Chỉ là nhật ký, không đổi logic."""
    from taskweaver.memory.attachment import AttachmentType
    if hasattr(AttachmentType,"python"): return
    import taskweaver.code_interpreter.code_interpreter_plugin_only.code_interpreter_plugin_only as module
    class CompatAttachmentType:
        def __getattr__(self,name):
            return AttachmentType.reply_content if name=="python" else getattr(AttachmentType,name)
        def __call__(self,*a,**k): return AttachmentType(*a,**k)
    module.AttachmentType=CompatAttachmentType()

def install_taskweaver_transport():
    """Only replace transport knobs. Planner, tool parsing and kernel remain TaskWeaver."""
    patch_plugin_only_attachment()
    from taskweaver.llm.openai import OpenAIService
    def get_client(service):
        if service._client is None:
            raw=client_for(service.config.api_key)
            service._client=SimpleNamespace(
                chat=SimpleNamespace(completions=CompatibleCompletions(raw.chat.completions)),
                embeddings=raw.embeddings,close=raw.close)
        return service._client
    OpenAIService.client=property(get_client)

def check_gemini(key="",model=DEFAULT_MODEL):
    key=require_key(key)
    model=clean_model(model)
    try:
        with client_for(key) as client:
            completion=client.chat.completions
            r=completion.create(model=model,messages=[{"role":"user","content":"Return a JSON object with ok set to true."}],
                                response_format={"type":"json_object"},max_tokens=8192)
            if json.loads(r.choices[0].message.content or "{}").get("ok") is not True:
                raise ValueError("JSON check failed")
            r=completion.create(model=model,messages=[{"role":"user","content":"Call connection_check with value ok."}],
                tools=[{"type":"function","function":{"name":"connection_check","description":"Connection test",
                       "parameters":{"type":"object","properties":{"value":{"type":"string"}},"required":["value"]}}}],
                tool_choice="auto",max_tokens=8192)
            if not any(c.function.name=="connection_check" for c in (r.choices[0].message.tool_calls or [])):
                raise ValueError("Function calling check failed")
        return {"model":model,"json_output":True,"function_calling":True,
                "scope":"Gemini API only; not a TaskWeaver end-to-end test"}
    except Exception as exc: raise RuntimeError(redact(friendly_error(exc),key)) from None