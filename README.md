# DataPilot với Excel và Gemini

Bản này chỉ phân tích file Excel/CSV do bạn tải lên qua hội thoại TaskWeaver + Gemini.
Đã bỏ toàn bộ tab Tạo phân tích, chế độ demo bằng quy tắc, dữ liệu UCI và script chuẩn bị UCI.
Không có dữ liệu mặc định hoặc số liệu mẫu tự động điền vào ứng dụng.

## Dùng lại trên máy đã cài bản trước

1. Dừng Streamlit bằng Ctrl+C.
2. Giải nén bản mới ra một thư mục riêng, rồi chép các file mã mới và thư mục project vào thư mục dự án đang chạy để thay code cũ.
3. Giữ nguyên .venv, _vendor và .env đang dùng, không cần di chuyển môi trường. Thay thư mục tests cũ bằng tests mới. Có thể xóa prepare_uci_data.py, demo_cli.py và thư mục data/examples chứa dữ liệu UCI cũ vì bản này không sử dụng. Nếu có .env, kiểm tra GEMINI_MODEL không còn đặt là gemini-2.5-flash; nhập lại tên mô hình đang được cấp trên giao diện. Không chia sẻ .env hoặc API key.
4. Nếu .venv thực tế nằm ở thư mục cha, giữ Terminal đã kích hoạt môi trường đó và dùng python thay đường dẫn .venv bên dưới. Kiểm tra python -c "import sys; print(sys.executable)" để biết môi trường đang dùng.
5. Trong Terminal tại thư mục mới, chạy lại cài thư viện; không cần tải mô hình hoặc Ollama.

Windows PowerShell khi .venv nằm trong dự án:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
$env:PYTHONUTF8 = "1"
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Nếu giữ môi trường cũ đang được kích hoạt:

```powershell
python -m pip install -r requirements.txt
$env:PYTHONUTF8 = "1"
python -m streamlit run app.py
```

Chỉ cần chạy setup_taskweaver.py nếu chưa có _vendor/TaskWeaver hoặc môi trường thiếu thư viện Agent. Chạy nó bằng cùng Python dùng để mở Streamlit. Git phải được cài trước.

## Cài từ đầu

Cần Python 3.12 và Git. Mở Terminal tại thư mục chứa app.py:

```powershell
uv venv --python 3.12 --seed .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe setup_taskweaver.py
$env:PYTHONUTF8 = "1"
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Nếu không dùng uv nhưng đã có Python 3.12, thay lệnh đầu bằng python -m venv .venv.
Các lần mở sau có thể nhấp run_windows.cmd; script tìm .venv trong dự án, rồi .venv ở thư mục cha, cuối cùng mới dùng python trong môi trường hiện tại.
Không cần kích hoạt một môi trường khác khi đã gọi trực tiếp .venv/Scripts/python.exe.

macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python setup_taskweaver.py
python -m streamlit run app.py
```

## Tải và kiểm tra file của bạn

1. Tải Excel .xlsx hoặc CSV .csv ở thanh bên. Ứng dụng không nhận đường link.
2. Với Excel, chọn đúng sheet. Dùng phần xem 10 dòng đầu để xác định Dòng chứa tên cột. Nếu dòng 1 là tên báo cáo và dòng 2 mới có tên cột thì chọn 2.
3. Với CSV, chọn dấu phân cách nếu tự nhận diện cho ra một cột.
4. Tab Dữ liệu hiển thị 100 dòng đầu của toàn bộ các cột, số dòng/cột và kiểu dữ liệu. Chỉ tiếp tục khi bảng đã đọc đúng.
5. Nếu Excel chỉ chứa công thức chưa có giá trị được lưu, mở và lưu lại bằng Excel trước khi tải lên. Ứng dụng không tự tính công thức hoặc điền các ô thiếu bằng số giả.

Giới hạn giữ nguyên: file 10 MB, 100.000 dòng, 100 cột; Excel giải nén tối đa 100 MB.
Ứng dụng không hỗ trợ .xls cũ, PDF, macro hoặc nhiều hàng tiêu đề cùng lúc. Chuyển .xls sang .xlsx trước.
Các số lưu như chuỗi có đơn vị hoặc dấu phân cách không rõ ràng cần chuẩn hóa trong file; hệ thống báo lỗi thay vì tự biến thành 0.

## Hỏi chatbot

Nhập API key vào thanh bên hoặc sao chép .env.example thành .env và điền khóa. Không ghi khóa vào mã nguồn.
Tên mặc định là gemini-3.8-flash theo lỗi API được tài khoản thử nghiệm trả về. Bấm Tải danh sách mô hình và kiểm tra tên được cấp cho tài khoản của bạn nếu tên mặc định không dùng được.
Kiểm tra Gemini gửi hai yêu cầu để thử JSON và gọi công cụ; không phải kiểm chứng Agent đầu cuối.

Ví dụ, chỉ khi file của bạn có đúng các tên cột tương ứng:

- Tổng Doanh thu theo Sản phẩm và vẽ biểu đồ cột.
- Tính tổng Doanh thu theo tháng từ cột Ngày bán và vẽ biểu đồ đường. Ngày có dạng DD/MM/YYYY.
- Xem dữ liệu gốc sau lọc với Sản phẩm bằng A.
- Tổng quan dữ liệu và các ô bị thiếu.

Chatbot cần hỏi lại nếu chưa rõ cột, phép tính hoặc định dạng ngày. Mỗi lượt Agent dùng một phiên thực thi mới; tối đa 6 tin nhắn trước được truyền làm bối cảnh.

## Xóa lịch sử

Nút Xóa lịch sử hội thoại nằm ngay trong tab Hội thoại. Nút xóa các tin nhắn hiển thị và bối cảnh dùng cho câu hỏi tiếp theo. Các kết quả đã tạo vẫn ở tab Kết quả và báo cáo.
Đây là thao tác xóa bối cảnh hội thoại trong phiên, không phải yêu cầu xóa dữ liệu đã gửi tới dịch vụ Google hay các báo cáo đã tải về.
Đổi file, sheet hoặc dòng tiêu đề sẽ xóa bối cảnh và kết quả cũ trong phiên để tránh trộn dữ liệu.

## Bảng, biểu đồ và file tải về

- result.xlsx: mở bằng Excel để xem các cột độc lập với thiết lập dấu phân cách CSV trên Windows.
- result.csv: đầy đủ giá trị bảng kết quả, mã UTF-8 BOM. Mặc định dùng dấu chấm phẩy; có thể chọn dấu phẩy trong Tùy chọn ở thanh bên. Nếu Excel vẫn dồn vào một cột, dùng Data > From Text/CSV để chọn đúng delimiter, hoặc mở result.xlsx.
- chart.png: chỉ có khi công cụ thực sự tạo biểu đồ. Yêu cầu biểu đồ không được âm thầm đổi thành báo cáo tổng quan.
- report.html: bảng, biểu đồ (nếu có), tên file gốc, câu hỏi và thông tin xử lý.

Mỗi kết quả hiển thị rõ là tổng quan cột, dữ liệu gốc sau lọc hay số liệu tổng hợp.
Báo cáo tổng quan cột có tên cột, kiểu dữ liệu và ô trống; không phải bảng doanh thu hoặc toàn bộ giao dịch.
Trước khi công bố kết quả, chương trình đọc lại CSV/XLSX, đối chiếu giá trị và số hàng/cột với bảng đã tính. Kết quả rỗng không được xuất thành CSV chỉ có tiêu đề. Khi xuất lỗi, thư mục kết quả dở dang được xóa.
Dữ liệu Excel được chuyển sang TaskWeaver bằng snapshot có kiểu dữ liệu, không nhận diện lại dấu phân cách qua CSV trung gian.

Phạm vi công cụ: lọc, tổng quan, xuất tối đa 1.000 dòng gốc sau lọc, sum/mean/min/max/count, nhóm theo một cột hoặc thời gian, biểu đồ bar/line/pie/scatter. Chưa hỗ trợ nối bảng, dự báo hoặc sinh mã Python tùy ý.

## Khi có lỗi

- Error 503: Gemini không phản hồi. — mô hình tạm thời không phục vụ; chờ và thử lại hoặc chọn mô hình khác được cấp.
- 404 — kiểm tra tên mô hình.
- 429 — kiểm tra quota.
- Chưa cài TaskWeaver — chạy setup_taskweaver.py bằng đúng Python của ứng dụng.
- Lỗi đọc YAML Windows — worker tự bật PYTHONUTF8; run_windows.cmd cũng bật UTF-8 khi khởi động.
- Lượt thất bại — tải nhật ký lỗi ở tab Kết quả và báo cáo. Chi tiết lỗi nội bộ của TaskWeaver được giữ trong nhật ký, không chỉ thông báo chung.

Không cần đổi hoặc tạo thêm .venv chỉ vì Gemini trả lỗi HTTP.

## Kiểm thử và thực nghiệm

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Các kiểm thử tạo workbook tạm trong bộ nhớ, không nạp dữ liệu UCI hoặc dữ liệu mặc định vào ứng dụng.
Chúng kiểm tra đọc nhiều sheet/dòng tiêu đề, giữ giá trị ngày/số, CSV dấu phẩy/chấm phẩy và ô chứa delimiter, XLSX, ảnh PNG, kết quả rỗng, giao diện và xóa lịch sử.
Kiểm thử kết nối giả lập không chứng minh chất lượng suy luận Gemini. Xem evidence/validation_summary.json về phạm vi xác nhận.

Thực nghiệm thật với file của bạn cần GEMINI_API_KEY trong .env:

```powershell
.\.venv\Scripts\python.exe experiment.py --file "C:\duong-dan\du-lieu.xlsx" --sheet "Sheet1" --header 1 --question "Tổng Doanh thu theo Sản phẩm và vẽ biểu đồ cột"
```

Kết quả và nhật ký ở runs/<thời gian>. Luôn đối chiếu số liệu với file gốc trước khi dùng làm minh chứng.
Tại môi trường bàn giao chưa có API key của bạn để gọi Gemini thật, và kernel CES từng bị môi trường chặn socket nội bộ. Chưa tuyên bố đã chạy Agent đầu cuối trên máy Windows của bạn.
