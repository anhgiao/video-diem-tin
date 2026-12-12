"""Bản tin chuyên đề: lấy tin thẳng từ RSS của một nhóm báo (ví dụ báo Thái Lan)."""
import html
import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime

from . import cau_hinh as ch
from . import doc_bai
from .lay_tin import tai


def _the(khoi, ten):
    tim = re.search(r"<%s(?:\s[^>]*)?>(.*?)</%s>" % (ten, ten), khoi, re.S)
    return re.sub(r"<!\[CDATA\[(.*?)\]\]>", r"\1", tim.group(1), flags=re.S).strip() if tim else ""


def _chu_tron(ma_html):
    """Bỏ thẻ HTML, giữ ngắt đoạn."""
    chu = re.sub(r"(?i)</p>|<br\s*/?>|</h\d>|</li>", "\n", ma_html)
    chu = html.unescape(re.sub(r"<[^>]+>", " ", chu))
    return "\n\n".join(" ".join(d.split()) for d in chu.split("\n") if d.strip())


def _anh(khoi):
    for mau in (r'<enclosure[^>]+url="([^"]+)"', r'<media:content[^>]+url="([^"]+)"',
                r'<media:thumbnail[^>]+url="([^"]+)"', r'<img[^>]+src="([^"]+)"'):
        tim = re.search(mau, khoi)
        if tim and tim.group(1).startswith("https://"):
            return html.unescape(tim.group(1))
    return None


def lay_tin(ma_chuyen_de, bao=print):
    """Đọc RSS của mọi nguồn trong chuyên đề. Trả về danh sách bài, mới nhất trước."""
    tin, da_co = [], set()
    for ma, nguon in ch.CHUYEN_DE[ma_chuyen_de]["nguon"].items():
        so = 0
        for rss in nguon["rss"]:
            try:
                xml = tai(rss)
            except Exception as loi:  # một nguồn lỗi thì bỏ nguồn đó
                bao("  ! Không đọc được %s (%s: %s)" % (rss, type(loi).__name__, loi))
                continue
            for khoi in re.findall(r"<item[ >].*?</item>", xml, re.S):
                link, tieu_de = _the(khoi, "link"), html.unescape(_the(khoi, "title"))
                if not link or not tieu_de or link in da_co:
                    continue
                try:
                    luc = parsedate_to_datetime(_the(khoi, "pubDate"))
                except (TypeError, ValueError):
                    continue
                if luc.tzinfo is None:  # báo Thái không ghi múi giờ thì hiểu là giờ Bangkok (UTC+7)
                    luc = luc.replace(tzinfo=ch.GIO_VN)
                da_co.add(link)
                toan_van = _chu_tron(_the(khoi, "content:encoded"))
                tin.append({
                    "id": link, "source": ma, "title": tieu_de, "link": link, "luc": luc,
                    "published": luc.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                    "summary": _chu_tron(_the(khoi, "description"))[:400],
                    "image": _anh(khoi), "doc_trang": nguon["doc_trang"],
                    "noi_dung": toan_van if len(toan_van) > 300 else "",
                })
                so += 1
        bao("  %s: %d bài trong RSS" % (nguon["ten"], so))
    tin.sort(key=lambda m: m["luc"], reverse=True)
    return tin


def trong_ngay(tin, bay_gio):
    """Bài đăng trong ngày hôm nay (giờ Việt Nam, trùng giờ Bangkok); quá ít thì lấy 24 giờ gần nhất."""
    hom_nay = [m for m in tin if m["luc"].astimezone(ch.GIO_VN).date() == bay_gio.date()]
    if len(hom_nay) >= ch.SO_UNG_VIEN_TOI_THIEU:
        return hom_nay, "đăng trong ngày %s" % bay_gio.strftime("%d/%m")
    return [m for m in tin if bay_gio - m["luc"] <= timedelta(hours=24)], "đăng trong 24 giờ gần nhất"


def doc_bai_goc(da_chon, bao=print):
    """Đọc toàn văn các bài đã chọn mà RSS chưa kèm sẵn."""
    for t in da_chon:
        for m in t["bai"]:
            if m.get("noi_dung") or not m.get("doc_trang"):
                continue
            m["noi_dung"], loi = doc_bai.doc_bai(m["link"])
            if loi:
                bao("  ! Không đọc được, dùng tóm tắt thay: %s (%s)" % (m["link"], loi))
