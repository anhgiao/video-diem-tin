"""Lấy tin từ Tin 247, lọc nguồn, và ghi sổ những tin đã dùng."""
import json
import urllib.request
from datetime import datetime, timedelta, timezone

from . import cau_hinh as ch

TAC_NHAN = "Mozilla/5.0 (compatible; diem-tin-video/1.0)"


def tai(url, timeout=40):
    yeu_cau = urllib.request.Request(url, headers={"User-Agent": TAC_NHAN, "Accept-Language": "vi"})
    with urllib.request.urlopen(yeu_cau, timeout=timeout) as tra_loi:
        bang_ma = tra_loi.headers.get_content_charset() or "utf-8"
        return tra_loi.read().decode(bang_ma, errors="replace")


def lay_tin():
    """Trả về các tin của những nguồn đã chọn, mới nhất trước."""
    du_lieu = json.loads(tai(ch.API_TIN))
    tin = []
    for muc in du_lieu.get("items", []):
        if muc.get("source") not in ch.NGUON or not muc.get("title") or not muc.get("link"):
            continue
        if len(muc.get("summary") or "") < ch.TOM_TAT_TOI_THIEU:
            continue
        muc["luc"] = datetime.fromisoformat(muc["published"].replace("Z", "+00:00"))
        tin.append(muc)
    tin.sort(key=lambda m: m["luc"], reverse=True)
    return tin


# ---------- Sổ tin đã dùng: {id bài: [mã bản tin đã dùng bài đó]} ----------

def doc_so():
    if ch.SO_TIN.exists():
        return json.loads(ch.SO_TIN.read_text(encoding="utf-8"))
    return {}


def ghi_so(so, ma_ban_tin, cac_id):
    for id_bai in cac_id:
        lan = so.setdefault(id_bai, [])
        if ma_ban_tin not in lan:
            lan.append(ma_ban_tin)
    ch.SO_TIN.parent.mkdir(parents=True, exist_ok=True)
    ch.SO_TIN.write_text(json.dumps(so, ensure_ascii=False, indent=1), encoding="utf-8")


def da_xong(ma_ban_tin):
    """Bản tin này đã làm xong và gửi đi chưa."""
    if not ch.SO_XONG.exists():
        return False
    return ma_ban_tin in json.loads(ch.SO_XONG.read_text(encoding="utf-8"))


def ghi_xong(ma_ban_tin):
    """Ghi nhận bản tin đã làm xong và gửi đi. Chỉ giữ 60 bản gần nhất."""
    cac_ban = json.loads(ch.SO_XONG.read_text(encoding="utf-8")) if ch.SO_XONG.exists() else []
    if ma_ban_tin not in cac_ban:
        cac_ban.append(ma_ban_tin)
    ch.SO_XONG.parent.mkdir(parents=True, exist_ok=True)
    ch.SO_XONG.write_text(json.dumps(cac_ban[-60:], ensure_ascii=False, indent=1), encoding="utf-8")


def ung_vien(tin, so, ma_ban_tin, bay_gio=None):
    """Chọn danh sách tin đưa cho mô hình xét.

    Ưu tiên tin chưa dùng trong 24 giờ. Nếu chưa đủ thì nới ra 48 giờ, rồi mới
    thêm các tin đã dùng một lần (để kể lại theo góc khác). Trả về (danh sách, ghi chú).
    """
    bay_gio = bay_gio or datetime.now(timezone.utc)

    def so_lan(m):
        # Chạy lại cùng một bản tin thì không tính lần dùng của chính nó.
        return len([b for b in so.get(m["id"], []) if b != ma_ban_tin])

    def trong(gio):
        return [m for m in tin if bay_gio - m["luc"] <= timedelta(hours=gio)]

    chon = [m for m in trong(ch.GIO_UU_TIEN) if so_lan(m) == 0]
    ghi_chu = []
    if len(chon) < ch.SO_UNG_VIEN_TOI_THIEU:
        them = [m for m in trong(ch.GIO_NOI_RONG) if so_lan(m) == 0 and m not in chon]
        if them:
            chon += them
            ghi_chu.append("nới ra %d giờ (+%d tin)" % (ch.GIO_NOI_RONG, len(them)))
    if len(chon) < ch.SO_UNG_VIEN_TOI_THIEU:
        cu = [m for m in trong(ch.GIO_NOI_RONG)
              if 0 < so_lan(m) < ch.SO_LAN_DUNG_TOI_DA and m not in chon]
        if cu:
            chon += cu
            ghi_chu.append("thêm %d tin đã dùng một lần" % len(cu))
    for m in chon:
        m["da_dung"] = so_lan(m)
    return chon, ghi_chu


def thong_ke(tin, bay_gio=None):
    """Đếm số tin mỗi nguồn trong 24 và 48 giờ gần nhất."""
    bay_gio = bay_gio or datetime.now(timezone.utc)
    bang = {}
    for ma, ten in ch.NGUON.items():
        cua_nguon = [m for m in tin if m["source"] == ma]
        bang[ten] = {
            "24h": len([m for m in cua_nguon if bay_gio - m["luc"] <= timedelta(hours=24)]),
            "48h": len([m for m in cua_nguon if bay_gio - m["luc"] <= timedelta(hours=48)]),
        }
    return bang
