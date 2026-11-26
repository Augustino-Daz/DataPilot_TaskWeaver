"""Deterministic analytics shared by the UI, tests and TaskWeaver plugin."""
from __future__ import annotations
import base64
import csv
import html
import io
import json
from pathlib import Path
import time
import unicodedata
import uuid
import zipfile
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
from matplotlib.figure import Figure

MAX_BYTES = 50 * 1024 * 1024
MAX_ROWS = 300_000
MAX_COLUMNS = 200
MAX_UNZIPPED = 500 * 1024 * 1024

def check_upload(content, filename):
    if not content.strip():
        raise ValueError("File trống hoặc không có dữ liệu.")
    if len(content) > MAX_BYTES:
        raise ValueError("File vượt quá giới hạn 10 MB.")
    if Path(filename).suffix.lower() == '.xlsx':
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                if sum(x.file_size for x in archive.infolist()) > MAX_UNZIPPED:
                    raise ValueError('File Excel giải nén vượt giới hạn 100 MB.')
        except zipfile.BadZipFile:
            raise ValueError('File không phải Excel .xlsx hợp lệ.') from None

def sheet_names(content, filename):
    check_upload(content, filename)
    with pd.ExcelFile(io.BytesIO(content), engine='openpyxl') as xl:
        return xl.sheet_names

def load_data(content: bytes, filename: str, sheet: str | int = 0,
              header_row: int = 0, separator: str = 'auto') -> pd.DataFrame:
    check_upload(content, filename)
    if not isinstance(header_row, int) or header_row < 0:
        raise ValueError('Dòng tiêu đề phải từ 1 trở lên.')
    suffix = Path(filename).suffix.lower()
    try:
        if suffix == ".csv":
            frame = None
            for encoding in ("utf-8-sig", "utf-8", "cp1258"):
                try:
                    sample = content.decode(encoding)[:65536]
                    try:
                        detected = csv.Sniffer().sniff(sample, delimiters=",;\t|").delimiter
                    except csv.Error:
                        detected = ","
                    delimiter = detected if separator == 'auto' else separator
                    if delimiter not in (',', ';', '\t', '|'):
                        raise ValueError('Dấu phân cách CSV không hợp lệ.')
                    frame = pd.read_csv(io.BytesIO(content), encoding=encoding, sep=delimiter,
                                        header=header_row, nrows=MAX_ROWS+1)
                    break
                except UnicodeDecodeError:
                    continue
            if frame is None:
                raise ValueError("Không đọc được bảng mã CSV; hãy lưu bằng UTF-8.")
        elif suffix == ".xlsx":
            with zipfile.ZipFile(io.BytesIO(content)) as archive:
                if sum(x.file_size for x in archive.infolist()) > MAX_UNZIPPED:
                    raise ValueError("File Excel giải nén vượt giới hạn 100 MB.")
            frame = pd.read_excel(io.BytesIO(content), sheet_name=sheet, engine="openpyxl",
                                  header=header_row, nrows=MAX_ROWS+1)
        else:
            raise ValueError("Chỉ hỗ trợ file .csv hoặc .xlsx.")
    except (pd.errors.EmptyDataError, pd.errors.ParserError, zipfile.BadZipFile, csv.Error) as exc:
        raise ValueError("File trống hoặc cấu trúc bảng không hợp lệ.") from exc
    return validate_frame(frame)

def validate_frame(frame):
    # Remove fully blank records, without filling missing values or dropping populated columns.
    frame = frame.dropna(how='all').copy()
    if frame.empty or len(frame.columns) == 0:
        raise ValueError('Bảng chỉ có tiêu đề hoặc không có giá trị. Kiểm tra sheet, dòng tiêu đề; '
                         'nếu có công thức, mở và lưu lại bằng Excel để cập nhật giá trị.')
    if len(frame) > MAX_ROWS or len(frame.columns) > MAX_COLUMNS:
        raise ValueError("Giới hạn 100.000 dòng và 100 cột.")
    frame.columns = [str(x).strip() for x in frame.columns]
    if len(set(frame.columns)) != len(frame.columns) or "" in frame.columns:
        raise ValueError("Tên cột sau khi bỏ khoảng trắng bị trùng hoặc rỗng.")
    return frame

def profile(df):
    return {"rows": len(df), "columns": len(df.columns), "missing_cells": int(df.isna().sum().sum()),
            "duplicate_rows": int(df.duplicated().sum()), "schema": {c: str(t) for c,t in df.dtypes.items()}}

def normalized(s):
    return "".join(c for c in unicodedata.normalize("NFD",str(s).lower().replace("đ","d")) if unicodedata.category(c)!="Mn")

def analyze(df, spec):
    if not isinstance(spec,dict): raise ValueError("Kế hoạch phân tích phải là đối tượng JSON.")
    allowed={"operation","value","group","period","aggregation","chart","drop_duplicates","filters","date_format","dayfirst","sort_desc","top_n"}
    if set(spec)-allowed: raise ValueError("Kế hoạch chứa trường không hỗ trợ: "+", ".join(sorted(set(spec)-allowed)))
    work=df.copy(); notes=[]
    drop=spec.get("drop_duplicates",False)
    if not isinstance(drop,bool): raise ValueError("drop_duplicates phải là boolean.")
    if drop:
        n=len(work); work=work.drop_duplicates(); notes.append(f"Đã bỏ {n-len(work)} dòng trùng theo lựa chọn.")
    filters=spec.get("filters",[])
    if not isinstance(filters,list) or len(filters)>5: raise ValueError("Tối đa 5 điều kiện lọc.")
    for f in filters:
        if not isinstance(f,dict) or set(f)!={"column","operator","value"}: raise ValueError("Điều kiện lọc không hợp lệ.")
        c=f["column"]; op=f["operator"]; val=f["value"]
        if c not in work.columns: raise ValueError(f"Không có cột lọc {c}.")
        if op=="eq": mask=work[c].eq(val)
        elif op=="contains": mask=work[c].astype("string").str.contains(str(val),regex=False,na=False)
        elif op in ("gt","lt"):
            nums=pd.to_numeric(work[c],errors="coerce")
            if (work[c].notna() & nums.isna()).any(): raise ValueError(f"Cột lọc {c} có giá trị không phải số.")
            mask=nums.gt(float(val)) if op=="gt" else nums.lt(float(val))
        else: raise ValueError("Phép lọc chỉ hỗ trợ eq, contains, gt, lt.")
        work=work.loc[mask.fillna(False)]
        notes.append(f"Lọc {c} {op} {val}: còn {len(work)} dòng.")
    if work.empty: raise ValueError("Không còn dữ liệu sau khi lọc.")
    if spec.get('operation') == 'rows':
        if len(work) > 1000:
            raise ValueError('Xuất dữ liệu gốc trong hội thoại tối đa 1.000 dòng; hãy thêm điều kiện lọc.')
        return work.reset_index(drop=True), f'Dữ liệu gốc sau lọc: {len(work)} dòng, {len(work.columns)} cột.', notes, None
    if spec.get("operation")=="profile":
        info=profile(work)
        table=pd.DataFrame([{"Cột":c,"Kiểu dữ liệu":str(work[c].dtype),"Ô trống":int(work[c].isna().sum())} for c in work])
        return table, f"Bảng có {len(work)} dòng, {len(work.columns)} cột, {info['missing_cells']} ô trống và {info['duplicate_rows']} dòng trùng.", notes, None
    if spec.get("operation")!="aggregate": raise ValueError("operation phải là profile, rows hoặc aggregate.")
    value=spec.get("value"); group=spec.get("group"); agg=spec.get("aggregation","sum"); period=spec.get("period","none"); chart=spec.get("chart","none")
    if value not in work.columns: raise ValueError(f"Không có cột số {value}.")
    if group is not None and (group not in work.columns or group==value): raise ValueError("Cột nhóm không hợp lệ hoặc trùng cột số.")
    if agg not in ("sum","mean","min","max","count"): raise ValueError("Phép tổng hợp không được hỗ trợ.")
    if period not in ("none","day","month","year"): raise ValueError("Đơn vị thời gian không hợp lệ.")
    if period!="none" and not group: raise ValueError("Cần cột nhóm ngày khi chọn đơn vị thời gian.")
    if chart not in ("none","bar","barh","line","pie","scatter"): raise ValueError("Loại biểu đồ không được hỗ trợ.")
    sort_desc=spec.get("sort_desc",False)
    if not isinstance(sort_desc,bool): raise ValueError("sort_desc phải là boolean.")
    top_n=spec.get("top_n")
    if top_n is not None:
        if isinstance(top_n,bool) or not isinstance(top_n,int) or top_n<1 or top_n>1000:
            raise ValueError("top_n phải là số nguyên từ 1 đến 1.000.")
        if not group: raise ValueError("top_n cần có cột nhóm.")
    nums=pd.to_numeric(work[value],errors="coerce")
    if (work[value].notna() & nums.isna()).any():
        raise ValueError(f"Cột {value} có chuỗi không phải số. Hãy chuẩn hóa đơn vị và dấu thập phân trong file.")
    if np.isinf(nums.dropna().to_numpy()).any(): raise ValueError("Cột số chứa giá trị vô hạn.")
    missing=int(nums.isna().sum()); work=work.loc[nums.notna()].copy(); work[value]=nums.loc[nums.notna()]
    notes.append(f"Loại {missing} dòng thiếu {value}; không tự điền số 0.")
    if work.empty: raise ValueError("Cột số không có giá trị hợp lệ.")
    if group:
        if period!="none":
            fmt=spec.get("date_format")
            if not fmt:
                # ISO dates are unambiguous. Other formats must be selected explicitly.
                if not pd.api.types.is_datetime64_any_dtype(work[group]) and not work[group].dropna().astype(str).str.match(r"^\d{4}-\d{2}-\d{2}").all():
                    raise ValueError("Ngày chưa theo ISO YYYY-MM-DD; chọn định dạng ngày cụ thể.")
            dates=pd.to_datetime(work[group],format=fmt,errors="coerce")
            bad=int(dates.isna().sum()); work=work.loc[dates.notna()].copy()
            if work.empty: raise ValueError("Cột ngày không có giá trị hợp lệ.")
            work[group]=dates.loc[dates.notna()].dt.to_period({"day":"D","month":"M","year":"Y"}[period]).astype(str)
            notes.append(f"Nhóm theo {period}; loại {bad} dòng thiếu hoặc sai ngày.")
        else:
            bad=int(work[group].isna().sum()); work=work.loc[work[group].notna()].copy()
            notes.append(f"Loại {bad} dòng thiếu cột nhóm {group}.")
            if work.empty: raise ValueError("Cột nhóm không có dữ liệu.")
        grouped=work.groupby(group,sort=True,dropna=False)[value]
        values=grouped.sum(min_count=1) if agg=="sum" else grouped.agg(agg)
        result=values.rename(f"{agg}_{value}").reset_index()
        col=result.columns[-1]
        if sort_desc or top_n is not None:
            result=result.sort_values(by=col,ascending=False,kind="mergesort").reset_index(drop=True)
            notes.append(f"Sắp xếp giảm dần theo {col}.")
        if top_n is not None and len(result)>top_n:
            total_groups=len(result)
            result=result.head(top_n).reset_index(drop=True)
            notes.append(f"Chọn top {top_n} trên tổng số {total_groups} nhóm.")
    else:
        vals=work[value]; result=pd.DataFrame({f"{agg}_{value}":[getattr(vals,agg)()]})
    if len(result)>1000: raise ValueError("Kết quả vượt 1.000 nhóm. Hãy lọc dữ liệu, dùng top_n hoặc chọn nhóm khác.")
    col=result.columns[-1]; maxrow=result.iloc[int(result[col].to_numpy().argmax())]
    text=f"{agg} của {value}: {len(result)} nhóm kết quả trên {len(work)} dòng hợp lệ."
    if group: text+=f" Nhóm có kết quả lớn nhất là {maxrow.iloc[0]}, giá trị {maxrow.iloc[-1]:,.2f}."
    else: text+=f" Giá trị {result.iloc[0,-1]:,.2f}."
    png=None
    if chart!="none":
        if not group: raise ValueError("Biểu đồ cần cột nhóm.")
        if len(result)>50: raise ValueError("Biểu đồ giới hạn 50 nhóm; hãy lọc dữ liệu hoặc dùng top_n.")
        if chart=="pie" and (len(result)>8 or (result[col]<0).any() or result[col].sum()<=0):
            raise ValueError("Biểu đồ tròn cần tối đa 8 nhóm, không có giá trị âm và tổng lớn hơn 0.")
        fig=Figure(figsize=(10,max(5.5,0.42*len(result)) if chart=="barh" else 5.5),layout="constrained"); ax=fig.subplots(); labels=result.iloc[:,0].astype(str)
        if chart=="bar": ax.bar(labels,result[col],color="#2563eb")
        elif chart=="barh": ax.barh(labels.iloc[::-1],result[col].iloc[::-1],color="#2563eb")
        elif chart=="line": ax.plot(labels,result[col],marker="o",color="#2563eb")
        elif chart=="pie": ax.pie(result[col],labels=labels,autopct="%1.1f%%")
        else:
            xs=pd.to_numeric(result.iloc[:,0],errors="coerce")
            if xs.isna().any(): raise ValueError("Biểu đồ phân tán cần cột nhóm là số.")
            ax.scatter(xs,result[col],color="#2563eb")
        ax.set_title(f"{agg} {value} theo {group}"+(f" (Top {top_n})" if top_n else ""))
        if chart=="barh":
            ax.set_xlabel(col); ax.set_ylabel(group)
        elif chart!="pie":
            ax.set_xlabel(group); ax.set_ylabel(col)
            ax.tick_params(axis="x",labelrotation=45)
        buff=io.BytesIO(); fig.savefig(buff,format="png",dpi=130); png=buff.getvalue()
    return result,text,notes,png

def spreadsheet_safe(df):
    # Prevent spreadsheet formula evaluation when an exported text cell starts with a formula marker.
    out=df.copy()
    for c in out.select_dtypes(include=["object","string"]).columns:
        out[c]=out[c].map(lambda v: "'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@","\t","\r")) else v)
    return out

def csv_bytes(df, separator=';'):
    if separator not in (',', ';', '\t', '|'):
        raise ValueError('Dấu phân cách CSV xuất không hợp lệ.')
    return spreadsheet_safe(df).to_csv(index=False,sep=separator).encode('utf-8-sig')

def wants_chart(question):
    text=normalized(question)
    if any(x in text for x in ('khong ve', 'khong can bieu do', 'khong tao bieu do', 'no chart')):
        return False
    return 'bieu do' in text or 'chart' in text

def read_result_table(folder):
    folder=Path(folder)
    info=json.loads((folder/'result.json').read_text(encoding='utf-8'))
    table=pd.read_excel(folder/'result.xlsx',engine='openpyxl',keep_default_na=False)
    if table.empty or table.shape != (info['rows'],info['columns']):
        raise ValueError('File kết quả thiếu dữ liệu hoặc không khớp số dòng/cột; hãy chạy lại.')
    if info.get('chart_created') and not (folder/'chart.png').exists():
        raise ValueError('Thiếu file biểu đồ của kết quả này; hãy chạy lại.')
    return table,info

def report_html(filename, question, table, summary, notes, png, spec):
    img=f'<img alt="Biểu đồ phân tích" src="data:image/png;base64,{base64.b64encode(png).decode()}">' if png else ""
    return f"""<!doctype html><html lang="vi"><meta charset="utf-8"><title>Báo cáo phân tích dữ liệu</title>
<style>body{{font:16px/1.6 Arial;margin:40px auto;max-width:1000px;padding:24px;color:#172033}}table{{border-collapse:collapse;width:100%;font-size:14px}}td,th{{padding:9px;border:1px solid #cbd5e1;text-align:left}}th{{background:#eff6ff}}img{{max-width:100%}}pre{{white-space:pre-wrap}}@media print{{body{{margin:0}}}}</style>
<h1>Báo cáo phân tích dữ liệu</h1><p><b>File</b>: {html.escape(filename)}</p>
<p><b>Yêu cầu</b>: {html.escape(question)}</p><h2>Kết quả</h2><p>{html.escape(summary)}</p>
<h2>Xử lý dữ liệu</h2><ul>{''.join('<li>'+html.escape(x)+'</li>' for x in notes)}</ul>
<h2>Bảng kết quả</h2>{table.to_html(index=False,escape=True)}{img}<h2>Kế hoạch đã thực thi</h2>
<pre>{html.escape(json.dumps(spec,ensure_ascii=False,indent=2))}</pre>
<p>Nhận xét được tạo từ số liệu đã tính. Các kết quả mô tả không chứng minh quan hệ nhân quả.</p></html>""".encode("utf-8")

def run_analysis(df,spec,output_dir,filename='data.csv',question='Phân tích dữ liệu',csv_separator=';'):
    import shutil
    start=time.perf_counter()
    chart_requested=wants_chart(question)
    if chart_requested and (spec.get('operation') != 'aggregate' or spec.get('chart','none') == 'none'):
        raise ValueError('Người dùng yêu cầu biểu đồ. Hãy gọi aggregate với cột nhóm và chart thích hợp; '
                         'nếu thiếu thông tin thì hỏi lại, không xuất tổng quan thay biểu đồ.')
    table,summary,notes,png=analyze(df,spec)
    if table.empty or len(table.columns)==0:
        raise ValueError('Kết quả trống; không xuất CSV chỉ có tên cột.')
    if spec.get('chart','none') != 'none' and not png:
        raise ValueError('Không tạo được biểu đồ; không đánh dấu kết quả là thành công.')
    safe=spreadsheet_safe(table)
    run_id=uuid.uuid4().hex; folder=Path(output_dir)/run_id; folder.mkdir(parents=True)
    try:
        (folder/'result.csv').write_bytes(csv_bytes(table,csv_separator))
        safe.to_excel(folder/'result.xlsx',index=False,engine='openpyxl')
        # Verify exported bytes contain the same complete matrix that was computed.
        actual=pd.read_csv(folder/'result.csv',sep=csv_separator,encoding='utf-8-sig',dtype=str,keep_default_na=False)
        expected=safe.fillna('').astype(str)
        if actual.shape!=expected.shape or actual.values.tolist()!=expected.values.tolist():
            raise ValueError('CSV xuất ra không khớp dữ liệu đã tính.')
        excel=pd.read_excel(folder/'result.xlsx',engine='openpyxl',keep_default_na=False)
        pd.testing.assert_frame_equal(excel,safe.fillna('').reset_index(drop=True),check_dtype=False,check_exact=False)
        (folder/'report.html').write_bytes(report_html(filename,question,table,summary,notes,png,spec))
        if png:
            if not png.startswith(b'\x89PNG\r\n\x1a\n'): raise ValueError('Ảnh biểu đồ không hợp lệ.')
            (folder/'chart.png').write_bytes(png)
        payload={'run_id':run_id,'summary':summary,'notes':notes,'spec':spec,
                 'question':question,'created_at':time.strftime('%H:%M:%S'),
                 'source_file':filename,'input_rows':len(df),'input_columns':len(df.columns),
                 'rows':len(table),'columns':len(table.columns),'result_kind':spec.get('operation'),
                 'csv_separator':csv_separator,'chart_created':bool(png),'chart_requested':chart_requested,
                 'seconds':round(time.perf_counter()-start,4),
                 'artifacts':['result.xlsx','result.csv','report.html']+(['chart.png'] if png else [])}
        (folder/'result.json').write_text(json.dumps(payload,ensure_ascii=False,indent=2),encoding='utf-8')
        return payload,folder
    except Exception:
        shutil.rmtree(folder,ignore_errors=True)
        raise
