"""Đưa video thành phẩm lên mục Releases của kho GitHub để có link tải file gốc, không bị nén.

Chỉ dùng được khi chạy trong GitHub Actions (có GITHUB_TOKEN và GITHUB_REPOSITORY).
"""
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone

TIEN_TO = "ban-tin-"
GIU_NGAY = 7  # bản phát hành cũ hơn bấy nhiêu ngày thì xóa cho kho khỏi phình


def dung_duoc():
    return bool(os.environ.get("GITHUB_TOKEN") and os.environ.get("GITHUB_REPOSITORY"))


def _goi(phuong_thuc, url, than=None, kieu="application/json", timeout=900):
    yeu_cau = urllib.request.Request(url, data=than, method=phuong_thuc, headers={
        "Authorization": "Bearer " + os.environ["GITHUB_TOKEN"],
        "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28",
        "Content-Type": kieu, "User-Agent": "diem-tin-video"})
    try:
        with urllib.request.urlopen(yeu_cau, timeout=timeout) as tra_loi:
            chu = tra_loi.read().decode("utf-8")
            return json.loads(chu) if chu else None
    except urllib.error.HTTPError as loi:
        if loi.code == 404:
            return None
        raise RuntimeError("GitHub báo lỗi %d khi %s %s: %s" % (
            loi.code, phuong_thuc, url.split("?")[0], loi.read().decode("utf-8", "replace")[:300]))
    except urllib.error.URLError as loi:
        raise RuntimeError("Không kết nối được tới GitHub (%s)" % loi.reason)


def _api(duong):
    return "https://api.github.com/repos/%s/%s" % (os.environ["GITHUB_REPOSITORY"], duong)


def _xoa(ban_phat_hanh):
    _goi("DELETE", _api("releases/%d" % ban_phat_hanh["id"]))
    _goi("DELETE", _api("git/refs/tags/" + urllib.parse.quote(ban_phat_hanh["tag_name"])))


def dua_len(ten, tieu_de, cac_tep):
    """Tạo bản phát hành mang thẻ ban-tin-<ten> và tải các file lên. Trả về {tên file: link tải}."""
    the = TIEN_TO + ten
    cu = _goi("GET", _api("releases/tags/" + the))
    if cu:  # chạy lại cùng một bản tin thì thay bản cũ
        _xoa(cu)
    moi = _goi("POST", _api("releases"), json.dumps(
        {"tag_name": the, "name": tieu_de, "body": "Video thành phẩm, tự xóa sau %d ngày." % GIU_NGAY}
    ).encode("utf-8"))
    noi_tai = moi["upload_url"].split("{")[0]
    link = {}
    for tep, kieu in cac_tep:
        kq = _goi("POST", "%s?name=%s" % (noi_tai, urllib.parse.quote(tep.name)), tep.read_bytes(), kieu)
        link[tep.name] = kq["browser_download_url"]
    return link


def don_cu(bao=print):
    """Xóa các bản phát hành video đã quá hạn giữ."""
    han = datetime.now(timezone.utc) - timedelta(days=GIU_NGAY)
    for b in _goi("GET", _api("releases?per_page=100")) or []:
        luc = datetime.fromisoformat(b["created_at"].replace("Z", "+00:00"))
        if b["tag_name"].startswith(TIEN_TO) and luc < han:
            _xoa(b)
            bao("  Đã xóa bản phát hành cũ: " + b["tag_name"])
