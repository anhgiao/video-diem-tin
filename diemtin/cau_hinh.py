"""Cấu hình chung của tool làm video điểm tin."""
import os
from datetime import timedelta, timezone
from pathlib import Path

GOC = Path(__file__).resolve().parent.parent
THU_MUC_KET_QUA = GOC / "ket-qua"
SO_TIN = GOC / "du-lieu" / "da-dung.json"
SO_XONG = GOC / "du-lieu" / "da-xong.json"   # các bản tin đã làm xong và gửi đi
# Bản tin lỗi thì tự làm lại: số phút nghỉ trước mỗi lần thử lại (tổng cộng khoảng một tiếng rưỡi).
NGHI_THU_LAI_PHUT = (2, 5, 10, 15, 20, 30)
# Lúc chạy tự động, một bước chạy quá chừng này phút thì coi là bị treo và làm lại bước đó.
PHUT_MOI_BUOC = 20
# Video thành phẩm (mp4) được chép ra đây để tiện đăng.
THU_MUC_VIDEO = Path.home() / "Desktop" / "video_hang_ngay"

# Tin lấy từ Tin 247 (trang đã quét sẵn các báo mỗi 30 phút).
API_TIN = "https://tin247.vercel.app/api/news"
NGUON = {
    "bbc": "BBC Tiếng Việt",
    "rfa": "RFA Tiếng Việt",
    "rfi": "RFI Tiếng Việt",
    "nguoiviet": "Người Việt",
    "luatkhoa": "Luật Khoa tạp chí",
}

# Hai trang này chặn truy cập tự động vào trang bài (RFI: "Access denied", Người Việt:
# Cloudflare challenge). Tool không tìm cách vượt qua, nên với hai nguồn này chỉ có
# tiêu đề và đoạn tóm tắt ngắn từ Tin 247.
NGUON_CHI_CO_TOM_TAT = {"rfi", "nguoiviet"}
TOM_TAT_TOI_THIEU = 40  # bỏ các mục không phải bài viết (ví dụ "NGHE ĐÀI")

# Bản tin chuyên đề: lấy tin thẳng từ RSS của các báo, không qua Tin 247.
# doc_trang=False: trang bài chặn truy cập tự động, nhưng RSS đã kèm toàn văn bài.
CHUYEN_DE = {
    "thai-lan": {
        "ten": "Thái Lan",
        "mo_ta": "Bản tin chuyên đề: tin tức trong ngày ở Thái Lan, lấy từ báo Thái Lan viết bằng tiếng "
                 "Anh và tiếng Thái. Khán giả là người Việt, nên lời đọc viết bằng tiếng Việt, tên người "
                 "và địa danh Thái viết bằng chữ Latinh theo cách báo tiếng Anh thường viết, và giải "
                 "thích ngắn những gì người Việt có thể chưa biết (đảng phái, chức danh, địa danh).",
        "nguon": {
            "bangkokpost": {"ten": "Bangkok Post", "doc_trang": True, "rss": [
                "https://www.bangkokpost.com/rss/data/topstories.xml",
                "https://www.bangkokpost.com/rss/data/thailand.xml"]},
            "khaosod": {"ten": "Khaosod English", "doc_trang": False,
                        "rss": ["https://www.khaosodenglish.com/feed/"]},
            "thairath": {"ten": "Thai Rath", "doc_trang": True,
                         "rss": ["https://www.thairath.co.th/rss/news"]},
            "matichon": {"ten": "Matichon", "doc_trang": False,
                         "rss": ["https://www.matichon.co.th/feed"]},
        },
    },
}
# Tên hiển thị của mọi nguồn, kể cả nguồn của bản tin chuyên đề.
TEN_NGUON = dict(NGUON)
for _cd in CHUYEN_DE.values():
    TEN_NGUON.update({ma: n["ten"] for ma, n in _cd["nguon"].items()})

GIO_VN = timezone(timedelta(hours=7))
# Giờ đăng (giờ Việt Nam) của 4 bản tin mỗi ngày. Bản cuối là bản tổng hợp trong ngày.
GIO_BAN_TIN = [8, 12, 16, 20]
# Lần chạy tự động chỉ làm một bản tin từ lúc còn chừng này phút là đến giờ đăng. Chạy sớm hơn
# (lịch dự phòng của GitHub hay trễ vài tiếng) thì vẫn tính là lượt của bản tin trước đó.
PHUT_LAM_TRUOC = 40
TEN_BAN_TIN = ["sáng", "trưa", "chiều", "tối"]
# Các bản được làm cho mỗi bản tin. Thêm "ngang" nếu muốn có cả video ngang cho YouTube.
CAC_LOAI = ["doc"]
WATERMARK = "Tin nhanh 247"  # chữ mờ giữa khung hình; để trống thì không có
GUI_THUMBNAIL = False  # True: gửi kèm hình thumbnail về Telegram
GIAY_THUMBNAIL = 0  # số giây đầu video bị hình thumbnail phủ kín (ví dụ 2.5); 0: không ghép thumbnail vào video
CO_PHU_DE = True  # chèn phụ đề tiếng Việt vào video
# Video được gửi thẳng trong Telegram, mà bot chỉ gửi được file dưới 50 MB. Tool tính tốc độ bit
# của hình theo độ dài video sao cho file nặng tối đa chừng này (MB). Đặt 0: không ép dung lượng.
MB_TOI_DA = 46
# True: đưa file lên mục Releases của kho GitHub và gửi link tải thay vì gửi video (chỉ khi chạy trên GitHub).
GIAO_BANG_LINK = False

# Tốc độ đọc (tiếng/giây), đo bằng giọng vi-VN-HoaiMyNeural ở tốc độ +0%:
# 731 tiếng đọc hết 216 giây. Đổi giọng hoặc TOC_DO_GIONG thì đo lại bằng lệnh giong-doc.
TOC_DO_DOC = 3.4
BAN = {
    # phu_de: số ký tự tối đa của một dòng phụ đề (khổ dọc hẹp nên dòng ngắn hơn)
    "doc": {"ten": "Bản dọc (Reels)", "giay": 180, "so_tin": "5 đến 6", "phu_de": 30,
            "kho": (1080, 1920)},
    "ngang": {"ten": "Bản ngang (YouTube)", "giay": 300, "so_tin": "6 đến 8", "phu_de": 46,
              "kho": (1920, 1080)},
}

# Giọng đọc của Microsoft qua edge-tts. Giọng nam: "vi-VN-NamMinhNeural".
GIONG = "vi-VN-HoaiMyNeural"
CAC_GIONG = {"nu": "vi-VN-HoaiMyNeural", "nam": "vi-VN-NamMinhNeural"}  # nam: giọng miền Bắc
TOC_DO_GIONG = "+0%"  # ví dụ "+10%" để đọc nhanh hơn
GIAY_MOI_CANH = 6       # mỗi hình hiện khoảng bấy nhiêu giây
HINH_MOI_TU_KHOA = 4   # số hình lấy từ mỗi kho cho một cụm từ khóa
HINH_MOI_TIN = 14      # số hình tối đa tải về cho một tin
TU_KHOA_MOI_TIN = 6    # số cụm từ khóa hình tối đa dùng cho một tin
PHUT_TIM_HINH = 6      # tìm hình ở các kho quá chừng này phút thì dừng, dùng những hình đã có
SO_LAN_THU_GIONG = 8   # edge-tts hay đóng kết nối ngẫu nhiên; thử lại vài lần là qua
SAI_SO_DO_DAI = 0.08  # lệch quá mức này thì nhờ mô hình viết lại một lần

# Chọn tin: ưu tiên tin chưa dùng trong 24 giờ; thiếu thì nới dần.
GIO_UU_TIEN = 24
GIO_NOI_RONG = 48
SO_UNG_VIEN_TOI_THIEU = 14
SO_LAN_DUNG_TOI_DA = 2  # một tin xuất hiện tối đa ở 2 bản tin
SO_BAI_MOI_TIN = 3      # số bài gốc tối đa đọc cho một tin

MODEL_MAC_DINH = "gpt-5.4"
# Milky API (cổng gọi mô hình theo kiểu OpenAI, xem AI_INTEGRATION_GUIDE.md): có MILKY_API_KEY thì tool
# gọi qua đây; Milky lỗi mà còn OPENAI_API_KEY thì gọi thẳng OpenAI thay.
MILKY_DIA_CHI = "https://milkyagents-production.up.railway.app"
MILKY_MODEL_MAC_DINH = "flash-3.8"   # Gemini 3.8 Flash


def dung_milky():
    return bool(os.environ.get("MILKY_API_KEY"))


def co_khoa_ai():
    """Có khóa để gọi mô hình (Milky hoặc OpenAI) hay không."""
    return dung_milky() or bool(os.environ.get("OPENAI_API_KEY"))


def ten_ai():
    return "Milky" if dung_milky() else "ChatGPT"


def milky_dia_chi():
    return (os.environ.get("MILKY_BASE_URL") or MILKY_DIA_CHI).rstrip("/") + "/v1"


def model():
    """Mô hình chọn tin và viết kịch bản; đổi bằng MILKY_MODEL (tên bí danh của Milky) hoặc OPENAI_MODEL."""
    if dung_milky():
        return os.environ.get("MILKY_MODEL") or MILKY_MODEL_MAC_DINH
    return os.environ.get("OPENAI_MODEL") or MODEL_MAC_DINH
