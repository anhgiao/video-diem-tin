"""Gửi video thành phẩm và thông báo về Telegram qua Bot API (chỉ dùng thư viện có sẵn)."""
import json
import os
import urllib.error
import urllib.request
import uuid

GIOI_HAN_TEP = 50 * 1000 * 1000  # bot Telegram chỉ gửi được file dưới 50 MB
CHU_THICH_TOI_DA = 1024
TIN_NHAN_TOI_DA = 4000


def co_khoa():
    return bool(os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID"))


def _goi(lenh, truong, tep=None, timeout=600):
    """Gọi một lệnh của Bot API. truong: các trường chữ; tep: {tên trường: (tên file, kiểu, dữ liệu)}."""
    ranh = uuid.uuid4().hex
    than = bytearray()
    truong = dict(truong, chat_id=os.environ["TELEGRAM_CHAT_ID"])
    for ten, gia_tri in truong.items():
        than += ("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n" % (
            ranh, ten, gia_tri)).encode("utf-8")
    for ten, (ten_tep, kieu, du_lieu) in (tep or {}).items():
        than += ("--%s\r\nContent-Disposition: form-data; name=\"%s\"; filename=\"%s\"\r\n"
                 "Content-Type: %s\r\n\r\n" % (ranh, ten, ten_tep, kieu)).encode("utf-8")
        than += du_lieu + b"\r\n"
    than += ("--%s--\r\n" % ranh).encode("utf-8")
    yeu_cau = urllib.request.Request(
        "https://api.telegram.org/bot%s/%s" % (os.environ["TELEGRAM_BOT_TOKEN"], lenh), data=bytes(than),
        headers={"Content-Type": "multipart/form-data; boundary=" + ranh})
    try:
        with urllib.request.urlopen(yeu_cau, timeout=timeout) as tra_loi:
            return json.loads(tra_loi.read().decode("utf-8"))
    except urllib.error.HTTPError as loi:
        # Không in URL ra vì trong đó có khóa của bot.
        try:
            mo_ta = json.loads(loi.read().decode("utf-8")).get("description", "")
        except ValueError:
            mo_ta = ""
        raise RuntimeError("Telegram báo lỗi %d: %s" % (loi.code, mo_ta))
    except urllib.error.URLError as loi:
        raise RuntimeError("Không kết nối được tới Telegram (%s)" % loi.reason)


def gui_tin(chu):
    return _goi("sendMessage", {"text": chu[:TIN_NHAN_TOI_DA], "disable_web_page_preview": "true"},
                timeout=60)


def gui_anh(tep, chu_thich=""):
    return _goi("sendPhoto", {"caption": chu_thich[:CHU_THICH_TOI_DA]},
                {"photo": (tep.name, "image/jpeg", tep.read_bytes())})


def gui_video(tep, chu_thich, rong, cao, giay, bia=None):
    if tep.stat().st_size >= GIOI_HAN_TEP:
        raise RuntimeError("Video nặng %.1f MB, quá giới hạn 50 MB của bot Telegram." % (
            tep.stat().st_size / 1e6))
    kem = {"video": (tep.name, "video/mp4", tep.read_bytes())}
    if bia:
        kem["thumbnail"] = (bia.name, "image/jpeg", bia.read_bytes())
    return _goi("sendVideo", {"caption": chu_thich[:CHU_THICH_TOI_DA], "width": rong, "height": cao,
                              "duration": int(round(giay)), "supports_streaming": "true"}, kem)
