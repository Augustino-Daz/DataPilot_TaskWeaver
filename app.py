from pathlib import Path
import hashlib
import io
import json
import os
import tempfile
import pandas as pd
import streamlit as st
from dotenv import load_dotenv
from engine import load_data,profile,sheet_names,read_result_table,check_upload
from bridge import ask_taskweaver
from gemini_api import GEMINI_BASE,DEFAULT_MODEL,list_models,check_gemini
from session_state import clear_history,clear_results,reset_source,sync_results

ROOT=Path(__file__).resolve().parent
load_dotenv(ROOT/'.env')
st.set_page_config(page_title='DataPilot — Excel Chat',page_icon='📊',layout='wide')
st.title('DataPilot')
st.caption('Tải Excel hoặc CSV • Hỏi chatbot • Xem bảng và biểu đồ • Tải báo cáo')
if 'workspace' not in st.session_state:
    st.session_state.workspace=tempfile.mkdtemp(prefix='datapilot_')
    st.session_state.messages=[]
    st.session_state.results=[]
    st.session_state.last_error=''
work=Path(st.session_state.workspace)

with st.sidebar:
    st.header('File của bạn')
    uploaded=st.file_uploader('Tải file Excel hoặc CSV',type=['xlsx','csv'])
    st.caption('Tối đa 10 MB, 100.000 dòng, 100 cột. Hàng tiêu đề cần có tên riêng cho từng cột.')
    st.divider()
    st.header('Gemini')
    api_key=st.text_input('Gemini API key',value=os.getenv('GEMINI_API_KEY',''),type='password')
    model=st.text_input('Tên mô hình Gemini',value=os.getenv('GEMINI_MODEL',DEFAULT_MODEL))
    if st.button('Tải danh sách mô hình'):
        try:
            st.session_state.models=list_models(api_key)
        except Exception as exc: st.error(str(exc))
    if st.session_state.get('models'):
        st.caption('Chọn mô hình chat hỗ trợ JSON và gọi công cụ. Sao chép tên vào ô phía trên.')
        st.code('\n'.join(st.session_state.models),language=None)
    if st.button('Kiểm tra Gemini'):
        try:
            with st.spinner('Kiểm tra JSON và gọi công cụ...'):
                check_gemini(api_key,model)
            st.success('Kết nối Gemini thành công. Bạn có thể gửi câu hỏi.')
        except Exception as exc: st.error(str(exc))
    st.caption('Câu hỏi, cấu trúc bảng, bối cảnh hội thoại và kết quả công cụ được gửi tới Google.')
    with st.expander('Tùy chọn'):
        timeout=st.slider('Thời gian chờ mỗi lượt',60,600,300,30)
        csv_label=st.selectbox('Dấu phân cách CSV tải về',['Chấm phẩy (;)','Dấu phẩy (,)'])
        csv_separator=';' if csv_label.startswith('Chấm') else ','
        st.caption('Nếu Excel dồn CSV vào một cột, chọn dấu phân cách phù hợp hoặc tải result.xlsx.')

if uploaded is None:
    st.info('Tải file Excel hoặc CSV của bạn ở thanh bên để bắt đầu.')
    st.stop()
raw=uploaded.getvalue(); filename=uploaded.name
source_key=hashlib.sha256(raw).hexdigest()[:16]
try:
    check_upload(raw,filename)
    sheet=0
    separator='auto'
    if filename.lower().endswith('.xlsx'):
        sheet=st.selectbox('Sheet dữ liệu',sheet_names(raw,filename),key='sheet_'+source_key)
    else:
        label=st.selectbox('Dấu phân cách CSV đầu vào',['Tự nhận diện','Dấu phẩy (,)','Chấm phẩy (;)','Tab','Dấu |'],key='sep_'+source_key)
        separator={'Tự nhận diện':'auto','Dấu phẩy (,)':',','Chấm phẩy (;)':';','Tab':'\t','Dấu |':'|'}[label]
    header_row=int(st.number_input('Dòng chứa tên cột',min_value=1,max_value=100,value=1,step=1,key='header_'+source_key))-1
    if filename.lower().endswith('.xlsx'):
        with st.expander('Xem 10 dòng đầu để chọn đúng dòng tiêu đề'):
            raw_preview=pd.read_excel(io.BytesIO(raw),sheet_name=sheet,header=None,nrows=10,engine='openpyxl')
            st.dataframe(raw_preview.fillna('').astype(str),width='stretch')
    df=load_data(raw,filename,sheet,header_row,separator)
except Exception as exc:
    st.error('Không đọc được bảng: '+str(exc))
    st.stop()
identity=hashlib.sha256(raw+str((sheet,header_row,separator)).encode()).hexdigest()
reset_source(st.session_state,identity)
info=profile(df)
boxes=st.columns(4)
for box,label,key in zip(boxes,['Dòng dữ liệu','Cột dữ liệu','Ô trống','Dòng trùng'],['rows','columns','missing_cells','duplicate_rows']):
    box.metric(label,info[key])
data_tab,chat_tab,results_tab=st.tabs(['Dữ liệu','Hội thoại','Kết quả và báo cáo'])

with data_tab:
    st.subheader(filename)
    preview=df.head(100)
    st.dataframe(preview.fillna('').astype(str),width='stretch')
    st.caption(f'Xem trước 100 dòng đầu; phân tích dùng đủ {len(df):,} dòng và {len(df.columns)} cột đã đọc.')
    st.write('Tên cột: '+', '.join(df.columns))
    if len(df.columns)==1:
        st.warning('Chỉ đọc được một cột. Nếu file có nhiều cột, kiểm tra sheet/dòng tiêu đề; với CSV hãy chọn lại dấu phân cách.')
    if any(str(c).startswith('Unnamed:') for c in df.columns):
        st.warning('Có cột chưa có tên. Kiểm tra Dòng chứa tên cột và các ô gộp trong Excel trước khi hỏi chatbot.')
    with st.expander('Kiểu dữ liệu và thông tin bảng'): st.json(info)

with chat_tab:
    title,actions=st.columns([3,1])
    title.subheader('Hội thoại với dữ liệu')
    if actions.button('Xóa lịch sử hội thoại',key='clear_chat'):
        clear_history(st.session_state)
        st.rerun()
    st.caption('Xóa lịch sử sẽ bỏ tin nhắn và bối cảnh trao đổi; các kết quả đã tạo vẫn ở tab Kết quả và báo cáo.')
    st.caption('Ví dụ: “Tính tổng [cột số] theo [cột nhóm] và vẽ biểu đồ cột”. Dùng đúng tên cột trong file của bạn.')
    for message in st.session_state.messages:
        with st.chat_message(message['role']): st.write(message['content'])
    question=st.chat_input('Nhập yêu cầu phân tích file của bạn',
                           key='chat_'+str(st.session_state.get('chat_generation',0)))
    if question:
        history=list(st.session_state.messages)
        st.session_state.messages.append({'role':'user','content':question})
        with st.chat_message('user'): st.write(question)
        with st.chat_message('assistant'):
            try:
                with st.spinner('TaskWeaver đang phân tích...'):
                    reply,trace=ask_taskweaver(question,df,work,GEMINI_BASE,model,history,timeout,api_key,
                                              filename=filename,csv_separator=csv_separator)
                # Validate all result files before making a result available for download.
                folders=trace.get('result_folders',[])
                for folder in folders: read_result_table(folder)
                st.session_state.results.extend(x for x in folders if x not in st.session_state.results)
                st.session_state.messages.append({'role':'assistant','content':reply})
                st.session_state.last_error=''
                st.write(reply)
                if folders: st.success('Đã tạo kết quả. Mở tab Kết quả và báo cáo để xem bảng, biểu đồ và tải file.')
                else: st.info('Lượt này chỉ trả lời bằng văn bản, không tạo bảng hoặc biểu đồ mới ở tab Kết quả và báo cáo.')
            except Exception as exc:
                st.session_state.last_error=str(exc)
                st.error(str(exc))
    elif st.session_state.get('last_error'):
        st.error(st.session_state.last_error)

with results_tab:
    synced_results=sync_results(st.session_state,work)
    if not synced_results: st.info('Kết quả sẽ xuất hiện sau khi chatbot chạy công cụ thành công.')
    else:
        hdr,clr=st.columns([3,1])
        hdr.caption(f'Đã lưu {len(synced_results)} kết quả phân tích (mới nhất ở trên cùng).')
        if clr.button('Xóa danh sách kết quả',key='clear_results'):
            clear_results(st.session_state,work)
            st.rerun()
    total_results=len(synced_results)
    for index,path in enumerate(reversed(synced_results)):
        folder=Path(path)
        try: table,result=read_result_table(folder)
        except Exception as exc:
            st.error(str(exc)); continue
        turn_no=total_results-index
        created=result.get('created_at','')
        q_text=str(result.get('question','')).strip().strip('"')
        q_short=(q_text[:68]+'...') if len(q_text)>70 else q_text
        prefix=f"#{turn_no}"+(f" ({created})" if created else "")
        expander_label=f"{prefix} • {q_short} — {result['summary']}" if q_short else f"{prefix} • {result['summary']}"
        with st.expander(expander_label,expanded=index==0,key=f"res_card_{folder.name}"):
            kind={'profile':'Tổng quan cột và chất lượng dữ liệu','aggregate':'Số liệu đã tổng hợp','rows':'Dữ liệu gốc sau lọc'}[result['result_kind']]
            if q_text: st.markdown(f"**Yêu cầu:** {q_text}")
            st.caption(f"{kind} • {result['rows']} dòng × {result['columns']} cột • Nguồn: {result['source_file']}")
            st.dataframe(table,width='stretch')
            if result['chart_created']: st.image(str(folder/'chart.png'))
            else: st.caption('Lượt này không tạo biểu đồ. Để có ảnh, yêu cầu rõ loại biểu đồ và các cột cần dùng.')
            for note in result['notes']: st.write('• '+note)
            if st.toggle('Xem chi tiết phép phân tích',key=f'spec_{folder.name}'): st.json(result['spec'])
            st.caption('Mở trực tiếp bằng Excel: tải result.xlsx. CSV được xuất với UTF-8 và dấu phân cách đã chọn ở thanh bên.')
            for artifact in result['artifacts']:
                mime={'.xlsx':'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet',
                      '.csv':'text/csv','.html':'text/html','.png':'image/png'}[Path(artifact).suffix]
                st.download_button('Tải '+artifact,(folder/artifact).read_bytes(),artifact,mime,key=folder.name+'_'+artifact)
    if (work/'last_round.json').exists():
        st.download_button('Tải nhật ký lượt Agent',(work/'last_round.json').read_bytes(),'taskweaver_round.json','application/json')
    if (work/'last_error.log').exists():
        st.download_button('Tải nhật ký lỗi',(work/'last_error.log').read_bytes(),'taskweaver_error.log','text/plain')
    if (work/'experiments.jsonl').exists():
        st.download_button('Tải nhật ký thực nghiệm',(work/'experiments.jsonl').read_bytes(),'experiments.jsonl','application/x-ndjson')
