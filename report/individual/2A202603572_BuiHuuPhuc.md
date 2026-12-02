# Báo cáo cá nhân — Day18 Track3: Memory Systems for AI Agent

## Thông tin và cách tái hiện

- Họ và tên: Bùi Hữu Phúc.
- MSSV: 2A202603572.
- Repository: https://github.com/phucbui66/K5-L3A-Track3-Day18-BuiHuuPhuc-2A202603572-MemorySystems4Agent
- Commit code được kiểm chứng: `7a70c2fb0c025e51430201fa8f960690deff3d06` (code và test cá nhân). Báo cáo và log được bổ sung ở commit sau.
- Ngày chạy: 02/12/2026, Windows, PowerShell, CPython 3.15.2; môi trường riêng `.venv`. Không cần API key, GPU, SDK LLM hoặc mạng khi chạy test/benchmark sau cài đặt.
- Dependency theo nguyên bản `lab/config/requirements.txt`: pytest 8.4.2, python-dotenv 1.0.1, tabulate 0.9.0. Không thay file dependency.

Từ root repository, tái hiện trên Windows:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r lab/config/requirements.txt
.\.venv\Scripts\python.exe lab/tools/check_frozen.py
.\.venv\Scripts\python.exe lab/tools/test_lab.py -q
.\.venv\Scripts\python.exe lab/src/benchmark.py
```

Repository đang giữ tên do người dùng cung cấp (`L3A`); mẫu trong đề là `K5-L34-Track3-DAY18-BuiHuuPhuc-2A202603572-MemorySystems4Agent`. Chưa đổi tên repository trên GitHub. Người học cần kiểm tra tên repo và tự nộp link trên LMS.

## Thiết kế CP1–CP3

[Kho nhớ](../../lab/src/memory_store.py) cung cấp estimator dùng chung: `ceil(len(text.strip()) / 4)`, chuỗi rỗng bằng 0. Đây là ước lượng ký tự, không phải tokenizer hoặc hóa đơn API.

`UserProfileStore` lưu UTF-8 trong `profiles/<sha256(user_id)>/User.md`. Hash phân biệt ID có khác chữ hoa/thường trên Windows, tránh hai ID như `A` và `a` dùng chung file. ID rỗng, có dấu phân cách đường dẫn hoặc dấu hai chấm bị từ chối; đường dẫn sau resolve phải nằm dưới root. `edit_text` thay đúng lần xuất hiện đầu và trả False khi không tìm thấy. Kích thước được đo từ file thực trên đĩa, theo byte UTF-8.

Profile dùng các dòng Markdown `- field: value`, gồm tên, nơi ở, nghề, preference, mối quan tâm, đồ uống, món ăn và thú cưng. `extract_profile_updates` chuẩn hóa NFC, tách câu, bỏ câu hỏi và lời yêu cầu nhắc lại, sau đó trích các mẫu khẳng định ngôi thứ nhất. Danh sách mối quan tâm giữ cả dấu phẩy và từ nối. Correction được tách thành mệnh đề: bỏ mệnh đề phủ định cũ, lấy mệnh đề khẳng định mới và cập nhật field. Câu đi họp, câu đùa, lời giả định không được dùng thay fact thật.

[Baseline](../../lab/src/agent_baseline.py) chỉ lưu danh sách user/assistant trong RAM, theo cặp user và thread. Khi trả lời, nó đọc lại các message user trong thread để tái tạo fact hiện hành. Thread mới không có dữ liệu cũ; không tạo file profile. Hai user dùng cùng tên thread vẫn tách lịch sử. Counter nhận thread ID và cộng các cặp thuộc thread đó, nên tên thread dùng chung không gây rò rỉ nội dung nhưng counter sẽ là tổng của các user đó.

[Advanced](../../lab/src/agent_advanced.py) có ba lớp: recent messages đầy đủ trong RAM; hồ sơ dài hạn trên đĩa; summary của phần lịch sử cũ trong từng cặp user/thread. Quy trình mỗi lượt: trích fact → cập nhật profile → append user và compact khi cần → đo prompt → trả lời từ context/profile → append assistant → cộng counter. Profile được đọc lại từ đĩa nên instance mới vẫn nhớ. Fact trong profile có ưu tiên cuối khi summary hoặc recent còn nhắc giá trị cũ.

`CompactMemoryManager` cộng token summary và recent để so ngưỡng. Chỉ compact khi có message cũ ngoài phần recent cần giữ; mỗi lần nén giữ nguyên tối đa `keep_messages` message gần nhất. `summarize_messages` mang tiếp các fact có cấu trúc từ summary trước và cập nhật bằng fact mới; đồng thời giữ tối đa sáu ghi chú chủ đề ngắn, mỗi ghi chú tối đa 18 từ khác nhau. Counter chỉ tăng khi thực sự chuyển message cũ sang summary. `context()` trả bản sao recent để người gọi không sửa trực tiếp state.

Response offline dùng chung helper cho hai agent: chọn field theo từ khóa câu hỏi rồi trả các fact đang biết; nếu chưa biết thì nói rõ. Response quality được đo trên mô phỏng này, không phải khả năng hiểu ngôn ngữ của LLM thật.

## Hai bảng benchmark CP4

Nguồn: [benchmark chạy thật](../../lab/results/benchmark.txt). Standard có 10 conversation, 101 lượt học, 14 câu recall. Stress có 1 conversation, 16 lượt học, 3 câu recall.

### Standard benchmark

| Agent | Agent tokens only | Prompt tokens processed | Cross-session recall | Response quality | Memory growth (bytes) | Compactions |
|---|---:|---:|---:|---:|---:|---:|
| Baseline | 2876 | 13073 | 0.000 | 1.000 | 0 | 0 |
| Advanced | 3168 | 20350 | 1.000 | 5.000 | 337 | 0 |

### Long-context stress benchmark

| Agent | Agent tokens only | Prompt tokens processed | Cross-session recall | Response quality | Memory growth (bytes) | Compactions |
|---|---:|---:|---:|---:|---:|---:|
| Baseline | 2639 | 22179 | 0.000 | 1.000 | 0 | 0 |
| Advanced | 2698 | 8831 | 1.000 | 5.000 | 293 | 11 |

[Benchmark runner](../../lab/src/benchmark.py) tạo `TemporaryDirectory` và config state mới cho mỗi suite, agent mới và `force_offline=True`. Cùng user trong một suite tiếp tục dùng profile qua các conversation. Sau mỗi conversation, hỏi recall ngay, mỗi câu một thread mới riêng. Chỉ truyền câu hỏi vào agent; `expected_contains` chỉ dùng trong hàm chấm. State tạm tự dọn, không xóa state thật của người dùng. Hai lần chạy liên tiếp đã được so sánh toàn bộ dòng output bằng `Compare-Object`: giống hệt nhau.

Các phép đo:

- Agent tokens only = tổng estimator(user hiện tại) + estimator(assistant hiện tại) trên tất cả lượt học và recall; mỗi message tính một lần.
- Prompt tokens processed = tổng context trước khi sinh response ở mỗi lượt. Baseline tính toàn bộ history đã gồm user hiện tại. Advanced tính profile + summary + recent đã gồm user hiện tại, không cộng user lần thứ hai. Không có system prompt trong mô phỏng.
- Recall: chuẩn hóa NFC + casefold cho response và từng chuỗi kỳ vọng. Đủ tất cả = 1; có một phần = 0.5; không có hoặc expected rỗng = 0. Lấy trung bình trên các câu recall.
- Quality: nếu answer rỗng thì 0; còn lại `Q = 4 * recall_points(answer, expected) + I(len(answer) <= 600)`. Khoảng 0–5; đây là heuristic 80% coverage và 20% độ gọn. Câu trả lời ngắn nhưng không biết được 1 điểm; điểm này không đồng nghĩa câu trả lời đúng.
- Memory growth: tổng byte profile của các user sau suite trừ trước suite; Baseline luôn 0.
- Compactions: tổng counter trên mọi thread học và recall.

## Phân tích và test CP5

Ở Standard, prompt Advanced tăng khoảng 55,7% so với Baseline (`20350/13073 - 1`) vì mỗi lượt đọc profile, trong khi thread ngắn chưa chạm ngưỡng compact 600 token. Token hội thoại chỉ tăng từ 2876 lên 3168 vì response recall có thông tin dài hơn. Recall Baseline bằng 0 đúng với giới hạn thread mới; Advanced đọc profile nên đạt 1 trên 14 câu trong dataset này.

Ở Stress, Advanced compact 11 lần và giảm prompt khoảng 60,2% (`1 - 8831/22179`). Token hội thoại gần nhau (2639 và 2698) vì đầu vào giống nhau; giảm prompt đến từ tránh xử lý lại toàn bộ lịch sử. Hai phép đo token vì vậy phản ánh hai chi phí khác nhau. 337 byte và 293 byte là profile cuối của hai suite độc lập; không thể coi số byte nhỏ hơn là mất dữ liệu hay hệ thống lưu trữ miễn phí. Recent/summary còn nằm trong RAM và không được tính trong chỉ số byte profile của đề.

[Bốn test cá nhân và test bổ sung](../../lab/tests/student/test_agents.py):

1. CRUD: file có thật, sửa lần đầu, giữ lần thứ hai, đọc qua store mới, kiểm byte.
2. Compact trigger: nhiều lần nén, giữ recent nguyên vẹn và tên từ đầu, summary ngắn hơn đầu vào dài, thread khác độc lập.
3. Cross-session: Baseline nhớ cùng thread nhưng quên thread mới; Advanced nhớ tên và địa danh Kyoto sau khi tạo instance mới.
4. Prompt load: luồng dài 25 lượt, Advanced có compact và prompt nhỏ hơn Baseline.

Ca bổ sung ngoài dataset: câu hỏi không dấu hỏi; correction Osaka → Kyoto và nghề data scientist → platform engineer; user `A`/`a` dùng cùng thread; Unicode NFD; sở thích Rust/robotics/toán; current user message được tính prompt đúng một lần; ID không an toàn và khác chữ hoa/thường.

Kết quả thực tế: [27 test autograder pass](../../lab/results/pytest-core.txt), [13 test cá nhân pass](../../lab/results/pytest-student.txt), toàn bộ suite 60 test pass. Checker báo `FROZEN OK: 39/39 protected files match.`

Lỗi tìm được khi đọc output benchmark: câu “Đồ uống yêu thích của mình là gì.” không có dấu hỏi bị nhận thành fact và ghi đè đồ uống bằng “gì”. Cách sửa: bỏ cả câu có từ nghi vấn hoặc yêu cầu nhắc lại, thay vì chỉ dựa vào dấu “?”. Test hồi quy tham số hóa kiểm cả câu hỏi có và không có dấu hỏi. Một lỗi khác là chia mọi field theo dấu phẩy khiến sở thích mất các mục sau; đã trích danh sách interests từ cả câu và kiểm bằng danh sách ngoài dataset. Khi kiểm toàn bộ hạ tầng, PowerShell ghi UTF-8 BOM gây lỗi `ast.parse`; đã chuyển các file bài làm sang UTF-8 không BOM và LF rồi chạy lại thành công.

Giới hạn còn lại:

- Regex tiếng Việt không bao phủ mọi cách diễn đạt, phủ định kép, lời kể người thứ ba hay câu hỏi không có từ nghi vấn quen thuộc. Việc bỏ cả câu nghi vấn cũng có thể bỏ fact thật trong câu hỗn hợp.
- Preference mới thay field cũ; chưa có mô hình phân biệt bổ sung với thay thế ở từng thuộc tính style.
- Summary giữ fact thuộc schema tốt hơn nội dung tự do. Sáu ghi chú gần nhất có thể mất chủ đề cũ hoặc chi tiết số liệu của tin tức; không khẳng định bảo toàn đầy đủ bốn bài news hay mọi follow-up. Benchmark recall chéo phiên chủ yếu đo fact profile.
- Substring recall có thể chấp nhận câu chứa cả thông tin sai hoặc phủ định; test correction kiểm cả sự vắng mặt giá trị cũ để bổ sung nhưng chưa thay được đánh giá ngữ nghĩa.
- Quality được xây từ recall và độ dài, không là phép đo độc lập về tính hữu ích, đúng sự thật hay trải nghiệm người dùng.
- Không có khóa ghi đa tiến trình, mã hóa profile, xóa dữ liệu theo vòng đời, hoặc xác thực danh tính. Summary không tồn tại qua khởi động lại; chỉ profile tồn tại bền vững.
- Ngưỡng compact là ngưỡng kích hoạt; một message quá dài hoặc summary có nhiều fact vẫn có thể vượt ngân sách. Kết quả đã kiểm trên Python 3.15.2, chưa chạy ma trận 3.11–3.14.

## Bonus và tự đánh giá

Không thực hiện confidence threshold, memory decay hoặc live mode; bonus tự đánh giá 0/10. Các hàm live tùy chọn báo `NotImplementedError` có thông điệp rõ; core luôn chạy offline.

Tự đánh giá sơ bộ, không suy điểm chỉ từ số test pass:

| Tiêu chí | Điểm tự đánh giá | Căn cứ / phần còn hạn chế |
|---|---:|---|
| C1 estimator | 5/5 | Dùng chung, xác định, xử lý chuỗi rỗng |
| C2 CRUD/path | 10/10 | File bền vững, isolation, edit một lần, path safety |
| C3 compact | 12/15 | Giữ recent/fact và giảm prompt; ghi chú chủ đề cũ còn mất |
| C4 Baseline | 10/10 | Nhớ đúng phạm vi thread, counter và không có profile |
| C5 persistent recall | 15/15 | Instance mới đọc disk, context gồm ba lớp |
| C6 correction/noise | 9/10 | Pass test và case mới; regex còn hạn chế cách diễn đạt |
| C7 metrics | 10/10 | Đủ sáu cột, công thức và giới hạn quality rõ |
| C8 protocol | 10/10 | Fresh recall, state tạm, đo cả recall, output lặp lại |
| C9 student tests | 5/5 | Bốn test bắt buộc và các case bổ sung có assertion |
| C10 report/evidence | 9/10 | Log thật và phân tích đủ; tên repo chưa theo mẫu L34 |
| Tổng bắt buộc | 95/100 | TA quyết định điểm thực tế |
| Bonus | 0/10 | Không thực hiện |

## AI, tài liệu tham khảo và khó khăn

Có sử dụng OpenAI Codex để đọc đề, triển khai bốn module, viết test, chạy lệnh kiểm chứng, phân tích lỗi và soạn báo cáo. Đây là hỗ trợ AI thực tế, không phải tuyên bố người học tự viết toàn bộ code. Người học cần tự đọc, kiểm chứng và giải thích được bài nộp theo quy định lớp; báo cáo không khẳng định đã hoàn tất bước tự bảo vệ/vấn đáp của người học.

Nguồn chính: [quy định](../../docs/RULES.md), [checkpoint](../../docs/CHECKPOINTS.md), [contracts](../../docs/contracts.md), [hướng dẫn thực hành](../../docs/student_guide.md), [rubric](../../docs/RUBRIC.md), [nộp bài](../../docs/SUBMISSION.md), scaffold/helper và test cố định trong repository. Không sao chép bài người khác, không sửa expected data/checksum/test khóa, không đưa đáp án expected vào agent, không dùng log mô phỏng thay kết quả chạy thật.

Khó khăn chính là phân biệt fact bền vững với lời hỏi/nhắc lại và nhiễu, đồng thời tách chi phí profile khỏi lợi ích compact. Quyết định thiết kế ưu tiên logic offline có thể đọc và tái hiện; đánh đổi là phạm vi ngôn ngữ và summary tự do còn giới hạn như đã nêu.
