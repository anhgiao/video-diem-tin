# Tool làm video điểm tin

Lấy tin của BBC, RFA, RFI, Người Việt và Luật Khoa từ Tin 247, chọn tin, rồi nhờ ChatGPT (OpenAI API) viết
kịch bản đọc cho mỗi bản tin: bản dọc khoảng 3 phút (Reels). Muốn có thêm bản ngang 5 phút (YouTube) thì
thêm `"ngang"` vào `CAC_LOAI` trong `diemtin/cau_hinh.py`.

Mỗi ngày 4 bản tin: sáng (đăng 8 giờ), trưa (12 giờ), chiều (16 giờ), tối (20 giờ, bản tổng hợp cả ngày).
Mỗi bản gồm video, hình thumbnail ghi "BẢN TIN SÁNG, Ngày … tháng … năm …" và file mô tả khi đăng.

Bốn bước chạy lần lượt: `kich-ban`, `giong-doc`, `hinh`, `video`; lệnh `tu-dong` chạy cả bốn rồi gửi
video, chú thích và danh sách nguồn về Telegram (thumbnail vẫn được vẽ và lưu cạnh video, nhưng
không gửi; muốn gửi thì đặt `GUI_THUMBNAIL = True`). Video thành phẩm được chép ra `~/Desktop/video_hang_ngay`.

## Lịch chạy tự động trên GitHub

File `.github/workflows/ban-tin.yml` chạy lệnh `tu-dong`. Lịch hẹn của GitHub trễ một đến hai tiếng và có
khi bỏ hẳn một lần chạy, nên lần chạy chính do cron-job.org gọi vào lúc 7:30, 11:30, 15:30, 19:30 giờ Việt
Nam: gửi `POST https://api.github.com/repos/<chủ kho>/<kho>/actions/workflows/ban-tin.yml/dispatches` với
nội dung `{"ref":"main"}` và một mã truy cập GitHub chỉ có quyền Actions (đọc và ghi) trên kho này. Lịch của
GitHub (7:45, 11:45, 15:45, 19:45, sau lần chạy chính) chỉ là dự phòng. Lần chạy tự động chỉ làm một bản
tin từ 40 phút trước giờ đăng, nên chạy lệch giờ cũng không gửi bản tin sớm. Bản tin chỉ được ghi là đã xong
(`du-lieu/da-xong.json`) sau khi video đã gửi về Telegram; lần chạy sau thấy vậy thì tự bỏ qua, còn nếu lần
trước hỏng giữa chừng thì lần sau làm lại. Cần bốn secret trong Settings → Secrets and variables → Actions:
`MILKY_API_KEY`, `PIXABAY_API_KEY`, `TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID`. Tool lỗi ở bước nào thì
báo về Telegram một lần rồi tự làm lại (`--thu-lai`): tiếp từ bước bị hỏng, nghỉ 2, 5, 10, 15, 20, 30 phút
giữa các lần (`NGHI_THU_LAI_PHUT` trong `diemtin/cau_hinh.py`); hết lượt mà vẫn lỗi thì báo lần nữa. Video được gửi thẳng trong Telegram. Đặt `GIAO_BANG_LINK = True` trong
`diemtin/cau_hinh.py` nếu muốn đưa file lên mục Releases của kho và nhận link tải thay vì nhận video. Trong tab Actions có nút Run workflow để chạy tay một bản. Sổ tin đã dùng
(`du-lieu/da-dung.json`) được quy trình tự lưu vào kho sau mỗi lần chạy.

## Cài đặt

Cần Python 3.9 trở lên. Trong thư mục này:

```bash
python3 -m venv .venv
```

```bash
.venv/bin/pip install -r requirements.txt
```

Tạo file `.env` (chép từ `.env.example`) và điền `MILKY_API_KEY` (khóa dạng `mk-…` của cổng Milky, cách
gọi xem `AI_INTEGRATION_GUIDE.md`). Tool chọn tin, viết kịch bản và lọc hình qua Milky với mô hình `flash-3.8`;
đổi bằng `MILKY_MODEL`. Nếu điền thêm `OPENAI_API_KEY` (lấy ở https://platform.openai.com/api-keys) thì khi
Milky lỗi tool gọi thẳng OpenAI thay; không có khóa Milky thì tool chỉ dùng OpenAI. File `.env` không được đưa lên git.

## Cách dùng

```bash
.venv/bin/python chay.py thong-ke
```

Đếm số tin mỗi nguồn trong 24 và 48 giờ gần nhất. Không cần khóa API.

```bash
.venv/bin/python chay.py kich-ban --thu
```

Xem danh sách tin ứng viên cho bản tin hiện tại. Không cần khóa API.

```bash
.venv/bin/python chay.py kich-ban
```

Chọn tin và viết kịch bản cho bản tin đang đến lượt (tính cả bản sắp đăng trong 40 phút tới).
Thêm `--ban 2` để chỉ định bản tin số 2 trong ngày (bản tin trưa).
Kết quả nằm ở `ket-qua/<ngày>/ban-<số>/`:

- `kich-ban-doc.md`: kịch bản để đọc.
- `kich-ban.json`: cùng nội dung, là file các bước sau dùng. Muốn sửa lời đọc thì sửa ở file này.

```bash
.venv/bin/python chay.py giong-doc
```

Tạo giọng đọc và phụ đề cho bản tin mới nhất đã có kịch bản (hoặc thêm `--ngay 2026-12-06 --ban 2`).
Không cần khóa API. Kết quả cho mỗi bản (`doc`, `ngang`):

- `giong-doc-<bản>.mp3`: giọng đọc.
- `phu-de-<bản>.srt`: phụ đề khớp tiếng.
- `thoi-luong-<bản>.json`: mốc bắt đầu, kết thúc của từng tin, dùng khi dựng video.

```bash
.venv/bin/python chay.py hinh
```

Tìm và tải hình minh họa cho từng tin vào `hinh/tin-<số>/`. Tool gom hình ứng viên từ các kho,
nhờ ChatGPT lọc theo dòng mô tả (để không dùng nhầm ảnh của sự kiện hay nhân vật khác), rồi mới tải.

- Kho hình: ảnh đại diện của bài gốc, Wikimedia Commons (không cần khóa), Pexels và Pixabay
  (cần `PEXELS_API_KEY`, `PIXABAY_API_KEY` trong `.env`; thiếu thì bỏ qua kho đó).
  Pexels đang tạm ngưng cấp khóa mới (tháng 12/2026), nên hiện chỉ cần khóa Pixabay.
- `hinh.json`: danh sách hình của từng tin kèm tác giả, giấy phép, trang gốc.
- `ghi-nguon-hinh.txt`: dòng ghi nguồn hình để dán vào phần mô tả khi đăng.

```bash
.venv/bin/python chay.py video
```

Dựng video dọc 1080×1920 từ giọng đọc, phụ đề và hình, vẽ thumbnail (gửi riêng, không ghép vào
video; muốn ghép thì đặt `GIAY_THUMBNAIL`), rồi chép ra
`~/Desktop/video_hang_ngay` kèm hai file: `-chu-thich.txt` (tiêu đề, mô tả, tên nguồn, hashtag; không có
link, để dán khi đăng) và `-nguon.txt` (link bài gốc và nguồn hình; để lưu, không đăng).
Thêm `--thu 30` để chỉ dựng 30 giây đầu xem thử. Tốc độ bit của hình được tính theo độ dài video để
file nặng tối đa khoảng 46 MB (`MB_TOI_DA`), vì bot Telegram chỉ gửi được file dưới 50 MB.

```bash
.venv/bin/python chay.py tu-dong --khong-gui
```

Làm trọn bản tin đang đến lượt mà không gửi Telegram. Bỏ `--khong-gui` thì gửi (cần
`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` trong `.env`). Bước nào đã có kết quả thì dùng lại;
thêm `--lam-lai` để làm lại từ đầu.

## Những điều cần biết

- RFI và Người Việt chặn truy cập tự động vào trang bài, nên tool chỉ có tiêu đề và đoạn
  tóm tắt ngắn của hai nguồn này. Tin từ hai nguồn đó chỉ kể được trong một hai câu.
- VOA Tiếng Việt không dùng được: trang ngừng ra tin mới từ ngày 18/3/2025.
- `du-lieu/da-dung.json` ghi tin nào đã lên bản tin nào. Một tin lên tối đa 2 bản tin.
- Độ dài kịch bản tính theo tốc độ đọc đo được là 3,4 tiếng mỗi giây (`diemtin/cau_hinh.py`).
- Giọng đọc dùng dịch vụ miễn phí, không chính thức của Microsoft (edge-tts). Dịch vụ hay đóng
  kết nối ngẫu nhiên nên tool tự thử lại; có lúc một bản mất hơn 10 phút hoặc thất bại hẳn.
