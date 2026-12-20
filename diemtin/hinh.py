"""Tìm và tải ảnh, video minh họa cho từng tin.

Nguồn hình:
- Ảnh đại diện của bài gốc (ghi nguồn tờ báo).
- Wikimedia Commons: không cần khóa, giấy phép tự do, phải ghi tên tác giả.
- Pexels và Pixabay: cần khóa miễn phí trong .env (PEXELS_API_KEY, PIXABAY_API_KEY); thiếu thì bỏ qua.
"""
import json
import os
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from . import cau_hinh as ch

# Wikimedia yêu cầu tên chương trình rõ ràng trong User-Agent.
TAC_NHAN = "diem-tin-video/1.0 (cong cu lam video diem tin; chay tren may ca nhan)"
DUOI_ANH = {"image/jpeg": ".jpg", "image/jpg": ".jpg", "image/png": ".png", "image/webp": ".webp"}


def _tai(url, tieu_de=None, timeout=60):
    dau = {"User-Agent": TAC_NHAN}
    dau.update(tieu_de or {})
    cua_wikimedia = "wikimedia.org" in url
    for lan in (1, 2):
        if cua_wikimedia:
            time.sleep(2.5)  # Wikimedia giới hạn tần suất; gọi dồn dập sẽ bị từ chối (mã 429)
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=dau), timeout=timeout) as tl:
                return tl.read(), tl.headers.get_content_type()
        except urllib.error.HTTPError as loi:
            if loi.code != 429 or lan == 2:
                raise
            time.sleep(60)


def _json(url, tieu_de=None):
    return json.loads(_tai(url, tieu_de, timeout=30)[0].decode("utf-8"))


def _bo_the(chu):
    return " ".join(re.sub(r"<[^>]+>", " ", chu or "").split())


# ---------- Các kho hình ----------

def tim_commons(tu_khoa, so_luong):
    tham_so = urllib.parse.urlencode({
        "action": "query", "format": "json", "generator": "search", "gsrsearch": tu_khoa,
        "gsrnamespace": 6, "gsrlimit": so_luong * 3, "prop": "imageinfo",
        "iiprop": "url|mime|size|extmetadata", "iiurlwidth": 1920,
    })
    du_lieu = _json("https://commons.wikimedia.org/w/api.php?" + tham_so)
    trang = sorted(du_lieu.get("query", {}).get("pages", {}).values(), key=lambda t: t.get("index", 0))
    ket_qua = []
    for t in trang:
        tt = (t.get("imageinfo") or [{}])[0]
        if tt.get("mime") not in ("image/jpeg", "image/png") or tt.get("width", 0) < 1000:
            continue  # bỏ bản đồ svg, tài liệu pdf, ảnh quá nhỏ
        md = tt.get("extmetadata", {})
        ket_qua.append({
            "loai": "anh", "nguon": "Wikimedia Commons", "url": tt.get("thumburl") or tt["url"],
            "trang": tt.get("descriptionurl", ""),
            "tac_gia": _bo_the(md.get("Artist", {}).get("value"))[:80] or "không rõ",
            "giay_phep": md.get("LicenseShortName", {}).get("value", "xem trang gốc"),
            "mo_ta": ("%s. %s" % (t.get("title", "").replace("File:", ""),
                                  _bo_the(md.get("ImageDescription", {}).get("value"))))[:300],
        })
    return ket_qua[:so_luong]


def tim_pexels(tu_khoa, so_luong):
    khoa = os.environ.get("PEXELS_API_KEY")
    if not khoa:
        return []
    dau = {"Authorization": khoa}
    q = urllib.parse.urlencode({"query": tu_khoa, "per_page": so_luong})
    ket_qua = []
    for a in _json("https://api.pexels.com/v1/search?" + q, dau).get("photos", []):
        ket_qua.append({"loai": "anh", "nguon": "Pexels", "url": a["src"]["large2x"], "trang": a["url"],
                        "tac_gia": a.get("photographer", "không rõ"), "giay_phep": "Pexels License",
                        "mo_ta": a.get("alt") or ""})
    qv = urllib.parse.urlencode({"query": tu_khoa, "per_page": 2})
    for v in _json("https://api.pexels.com/videos/search?" + qv, dau).get("videos", []):
        # Lấy bản mp4 nhỏ nhất mà cạnh ngắn vẫn từ 720 điểm ảnh, để tải nhanh.
        tep = sorted((f for f in v.get("video_files", []) if f.get("file_type") == "video/mp4"
                      and min(f.get("width") or 0, f.get("height") or 0) >= 720),
                     key=lambda f: f["width"] * f["height"])
        if tep and v.get("duration", 0) >= 5:
            ket_qua.append({"loai": "video", "nguon": "Pexels", "url": tep[0]["link"], "trang": v["url"],
                            "tac_gia": v.get("user", {}).get("name", "không rõ"),
                            "giay_phep": "Pexels License",
                            "mo_ta": "video: " + v["url"].rstrip("/").split("/")[-1].replace("-", " ")})
    return ket_qua


def tim_pixabay(tu_khoa, so_luong):
    khoa = os.environ.get("PIXABAY_API_KEY")
    if not khoa:
        return []
    q = urllib.parse.urlencode({"key": khoa, "q": tu_khoa, "image_type": "photo",
                                "per_page": max(so_luong, 3), "safesearch": "true"})
    ket_qua = []
    for a in _json("https://pixabay.com/api/?" + q).get("hits", [])[:so_luong]:
        ket_qua.append({"loai": "anh", "nguon": "Pixabay", "url": a["largeImageURL"], "trang": a["pageURL"],
                        "tac_gia": a.get("user", "không rõ"), "giay_phep": "Pixabay Content License",
                        "mo_ta": a.get("tags") or ""})
    qv = urllib.parse.urlencode({"key": khoa, "q": tu_khoa, "per_page": 3, "safesearch": "true"})
    for v in _json("https://pixabay.com/api/videos/?" + qv).get("hits", [])[:2]:
        # "medium" thường là 1280x720: đủ nét mà tải nhanh; không có thì lấy "small".
        tep = v.get("videos", {}).get("medium") or v.get("videos", {}).get("small") or {}
        if tep.get("url") and v.get("duration", 0) >= 5:
            ket_qua.append({"loai": "video", "nguon": "Pixabay", "url": tep["url"], "trang": v["pageURL"],
                            "tac_gia": v.get("user", "không rõ"), "giay_phep": "Pixabay Content License",
                            "mo_ta": "video: " + (v.get("tags") or "")})
    return ket_qua


KHO = [("Pexels", tim_pexels), ("Pixabay", tim_pixabay), ("Wikimedia Commons", tim_commons)]


# ---------- Tìm hình cho cả bản tin ----------

def _luu(muc, thu_muc, ten):
    du_lieu, kieu = _tai(muc["url"])
    duoi = ".mp4" if muc["loai"] == "video" else DUOI_ANH.get(kieu)
    if not duoi or len(du_lieu) < 20000:
        raise ValueError("không phải ảnh dùng được (%s, %d byte)" % (kieu, len(du_lieu)))
    (thu_muc / (ten + duoi)).write_bytes(du_lieu)
    return ten + duoi


HE_THONG_LOC = """Bạn chọn hình minh họa cho video điểm tin. Với mỗi tin có lời đọc và một danh sách \
hình ứng viên, mỗi hình chỉ có dòng mô tả từ kho ảnh. Hãy chọn những hình dùng được.

Người xem sẽ hiểu hình trên màn hình là hình của chính sự việc đang được đọc, nên:
- Loại hình chụp một sự kiện, vụ án, cuộc họp hay nhân vật cụ thể không thuộc tin này, kể cả khi cùng \
chủ đề. Ví dụ: tin về một vụ án thì không dùng ảnh họp báo của vụ án khác; tin năm nay thì không dùng \
ảnh một chính khách của nhiều năm trước.
- Giữ hình đúng người, đúng nơi, đúng vật được nhắc trong tin, và hình minh họa chung không gắn với sự \
kiện nào (cảnh thành phố, lá cờ, máy chủ, máy bay cùng loại, phong cảnh địa danh trong tin).
- Loại hình mà mô tả không đủ để biết nó chụp gì.
Xếp hình hợp nhất lên trước. Tin nào không có hình đạt thì trả về danh sách rỗng."""

LUOC_DO_LOC = {
    "type": "object",
    "properties": {"tin": {"type": "array", "items": {
        "type": "object",
        "properties": {"so_tin": {"type": "integer"},
                       "hinh": {"type": "array", "items": {"type": "integer"},
                                "description": "Số của các hình được chọn, hợp nhất trước"}},
        "required": ["so_tin", "hinh"], "additionalProperties": False}}},
    "required": ["tin"], "additionalProperties": False,
}


def loc(cac_tin):
    """Nhờ mô hình loại hình không hợp. cac_tin: [(so_tin, tên, lời đọc, [ứng viên])]."""
    from .kich_ban import hoi
    phan = []
    for so_tin, ten, loi_doc, ung_vien in cac_tin:
        dong = ["[%d] %s | %s" % (i, m["nguon"], m["mo_ta"] or "(không có mô tả)")
                for i, m in enumerate(ung_vien)]
        phan.append("===== TIN %d: %s =====\nLời đọc: %s\nHình ứng viên:\n%s" % (
            so_tin, ten, loi_doc, "\n".join(dong)))
    ket_qua, _ = hoi(HE_THONG_LOC, [{"role": "user", "content": "\n\n".join(phan)}], LUOC_DO_LOC)
    chon = {t["so_tin"]: t["hinh"] for t in ket_qua["tin"]}
    return {so_tin: [ung_vien[i] for i in dict.fromkeys(chon.get(so_tin, [])) if 0 <= i < len(ung_vien)]
            for so_tin, _, _, ung_vien in cac_tin}


def tim(thu_muc_ban_tin, bao=print):
    du_lieu = json.loads((thu_muc_ban_tin / "kich-ban.json").read_text(encoding="utf-8"))
    # Bản ngang có nhiều tin hơn nên lấy từ khóa và lời đọc từ đó trước, thiếu thì lấy ở bản dọc.
    tin = {}
    for loai in ("ngang", "doc"):
        for t in du_lieu["kich_ban"].get(loai, {}).get("cac_tin", []):
            tin.setdefault(t["so_tin"], t)

    # Bước 1: gom hình ứng viên từ các kho (chưa tải).
    bai_goc, kho_hinh, loi_kho = {}, [], set()
    bat_dau, het_gio = time.monotonic(), False
    for so_tin in sorted(tin):
        bai_goc[so_tin] = []
        for bai in du_lieu["tin"][so_tin]["bai"] if so_tin < len(du_lieu["tin"]) else []:
            if bai.get("image"):
                # BBC chỉ đưa ảnh nhỏ 240 điểm ảnh trong RSS; đổi sang bản rộng 1024.
                anh = re.sub(r"/ace/ws/\d+/", "/ace/ws/1024/", bai["image"])
                bai_goc[so_tin].append({
                    "loai": "anh", "nguon": ch.TEN_NGUON[bai["source"]] + " (ảnh bài gốc)", "url": anh,
                    "trang": bai["link"], "tac_gia": ch.TEN_NGUON[bai["source"]],
                    "giay_phep": "bản quyền của báo", "mo_ta": bai["title"], "tu_khoa": ""})
        ung_vien, da_co = [], set()
        # Mô hình có khi trả về một danh sách từ khóa dài bất thường; tìm hết thì mất cả tiếng.
        cac_cum = list(dict.fromkeys(c.strip() for c in tin[so_tin]["tu_khoa_hinh"] if c and c.strip()))
        if len(cac_cum) > ch.TU_KHOA_MOI_TIN:
            bao("  ! Tin %d có %d cụm từ khóa hình, chỉ dùng %d cụm đầu." % (
                so_tin, len(cac_cum), ch.TU_KHOA_MOI_TIN))
            cac_cum = cac_cum[:ch.TU_KHOA_MOI_TIN]
        for cum in cac_cum:
            if time.monotonic() - bat_dau > ch.PHUT_TIM_HINH * 60:
                if not het_gio:
                    bao("  ! Tìm hình đã quá %d phút, dừng tìm và dùng những hình đã có." % ch.PHUT_TIM_HINH)
                het_gio = True
                break
            for ten_kho, ham in KHO:
                if ten_kho in loi_kho:
                    continue
                try:
                    tim_thay = ham(cum, ch.HINH_MOI_TU_KHOA)
                except Exception as loi:  # một kho lỗi thì bỏ kho đó, không dừng cả bản tin
                    loi_kho.add(ten_kho)
                    bao("  ! Bỏ qua kho %s (%s: %s)" % (ten_kho, type(loi).__name__, loi))
                    continue
                for muc in tim_thay:
                    if muc["url"] not in da_co:
                        da_co.add(muc["url"])
                        muc["tu_khoa"] = cum
                        ung_vien.append(muc)
        kho_hinh.append((so_tin, tin[so_tin]["tieu_de"], tin[so_tin]["loi_doc"], ung_vien))
    bao("  Tìm được %d hình ứng viên từ các kho." % sum(len(k[3]) for k in kho_hinh))

    # Bước 2: lọc theo mô tả, để không dùng nhầm ảnh của sự kiện hay nhân vật khác.
    if ch.co_khoa_ai():
        bao("  %s đang lọc hình theo mô tả…" % ch.ten_ai())
        da_loc = loc(kho_hinh)
    else:
        bao("  ! Không có khóa Milky hay OpenAI nên không lọc được hình; cần tự xem lại trước khi dùng.")
        da_loc = {k[0]: k[3] for k in kho_hinh}

    # Bước 3: tải ảnh bài gốc và các hình đã qua lọc.
    ket_qua, bi_chan = [], set()
    for so_tin, ten, _, ung_vien in kho_hinh:
        thu_muc = thu_muc_ban_tin / "hinh" / ("tin-%d" % so_tin)
        thu_muc.mkdir(parents=True, exist_ok=True)
        for cu in thu_muc.iterdir():  # chạy lại thì thay hình cũ
            cu.unlink()
        tep = []
        for muc in bai_goc[so_tin] + da_loc[so_tin]:
            if len(tep) >= ch.HINH_MOI_TIN:
                break
            if muc["nguon"] in bi_chan:
                continue
            try:
                muc["tep"] = _luu(muc, thu_muc, "%02d" % (len(tep) + 1))
            except Exception as loi:
                bao("  ! Không tải được %s (%s)" % (muc["url"][:70], loi))
                if isinstance(loi, urllib.error.HTTPError) and loi.code == 429:
                    # Đã chờ 60 giây và thử lại mà kho vẫn từ chối: bỏ kho này cho phần còn lại, vì mỗi
                    # hình thử tiếp lại mất thêm một phút và làm bản tin trễ giờ đăng.
                    bi_chan.add(muc["nguon"])
                    bao("  ! Kho %s đang giới hạn lượt tải, bỏ qua các hình còn lại của kho này." % muc["nguon"])
                continue
            del muc["url"]
            tep.append(muc)
        bao("  Tin %d — %s: giữ %d trên %d hình ứng viên, tải được %d" % (
            so_tin, ten, len(da_loc[so_tin]), len(ung_vien), len(tep)))
        ket_qua.append({"so_tin": so_tin, "ten": ten, "thu_muc": "hinh/tin-%d" % so_tin, "hinh": tep})

    (thu_muc_ban_tin / "hinh.json").write_text(
        json.dumps({"tin": ket_qua}, ensure_ascii=False, indent=1), encoding="utf-8")
    dong = ["Nguồn hình minh họa:"]
    for t in ket_qua:
        for m in t["hinh"]:
            dong.append("- %s: %s / %s (%s) %s" % (t["ten"], m["tac_gia"], m["nguon"], m["giay_phep"], m["trang"]))
    (thu_muc_ban_tin / "ghi-nguon-hinh.txt").write_text("\n".join(dong) + "\n", encoding="utf-8")
    return ket_qua
