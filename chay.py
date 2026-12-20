#!/usr/bin/env python3
"""Tool làm video điểm tin: lấy tin, viết kịch bản, tạo giọng đọc, tìm hình, dựng video, gửi Telegram.

Cách dùng:
  python3 chay.py thong-ke            Đếm số tin mỗi nguồn trong 24 và 48 giờ
  python3 chay.py kich-ban            Soạn kịch bản cho bản tin theo giờ hiện tại
  python3 chay.py kich-ban --ban 2    Soạn cho bản tin số 2 trong ngày
  python3 chay.py kich-ban --thu      Chỉ xem danh sách tin ứng viên, không gọi ChatGPT
  python3 chay.py giong-doc           Tạo giọng đọc và phụ đề cho bản tin mới nhất đã có kịch bản
  python3 chay.py giong-doc --ngay 2026-12-06 --ban 2
  python3 chay.py hinh                Tìm và tải hình minh họa cho bản tin mới nhất
  python3 chay.py video               Dựng hai video và chép ra ~/Desktop/video_hang_ngay
  python3 chay.py video --thu 20      Chỉ dựng 20 giây đầu để xem thử (không chép ra)
  python3 chay.py tu-dong             Làm trọn bản tin đang đến lượt rồi gửi Telegram (lịch chạy dùng lệnh này)
  python3 chay.py chuyen-de thai-lan  Làm trọn một video dọc điểm tin chuyên đề (báo Thái Lan)
"""
import argparse
import json
import os
import sys
import contextlib
import signal
import time
from datetime import datetime

from diemtin import cau_hinh as ch
from diemtin import doc_bai, lay_tin


def nap_env():
    """Đọc khóa từ file .env cạnh chay.py (nếu có) mà không cần cài thêm thư viện."""
    tep = ch.GOC / ".env"
    if not tep.exists():
        return
    for dong in tep.read_text(encoding="utf-8").splitlines():
        dong = dong.strip()
        if dong and not dong.startswith("#") and "=" in dong:
            ten, gia_tri = dong.split("=", 1)
            os.environ.setdefault(ten.strip(), gia_tri.strip().strip("\"'"))


def ban_theo_gio(bay_gio):
    """Bản tin đang đến lượt làm: bản có giờ đăng gần nhất, tính cả bản sắp đăng trong ít phút tới
    (ch.PHUT_LAM_TRUOC). Trả về None khi chưa đến lượt bản nào trong ngày (quá sớm so với bản sáng)."""
    phut = bay_gio.hour * 60 + bay_gio.minute + ch.PHUT_LAM_TRUOC
    da_den = [i for i, gio in enumerate(ch.GIO_BAN_TIN, 1) if phut >= gio * 60]
    return da_den[-1] if da_den else None


@contextlib.contextmanager
def gioi_han_gio(ten_buoc):
    """Một bước đứng im quá ch.PHUT_MOI_BUOC phút (kết nối treo, không báo lỗi) thì coi là lỗi,
    để vòng tự thử lại làm tiếp thay vì chờ mãi. Chỉ có ở Linux và macOS."""
    if not hasattr(signal, "SIGALRM"):
        yield
        return

    def het_gio(*_):
        raise TimeoutError("bước %s chạy quá %d phút mà chưa xong" % (ten_buoc, ch.PHUT_MOI_BUOC))
    cu = signal.signal(signal.SIGALRM, het_gio)
    signal.alarm(ch.PHUT_MOI_BUOC * 60)
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, cu)


def ten_ban_tin(so_ban):
    return "Bản tin " + ch.TEN_BAN_TIN[so_ban - 1]


def ngay_chu(luc):
    return "Ngày %d tháng %d năm %d" % (luc.day, luc.month, luc.year)


def lenh_thong_ke(_):
    tin = lay_tin.lay_tin()
    bang = lay_tin.thong_ke(tin)
    print("%-18s %6s %6s   %s" % ("Nguồn", "24 giờ", "48 giờ", "Đọc được toàn văn"))
    for ma, ten in ch.NGUON.items():
        doc_duoc = "không (chỉ tóm tắt)" if ma in ch.NGUON_CHI_CO_TOM_TAT else "có"
        print("%-18s %6d %6d   %s" % (ten, bang[ten]["24h"], bang[ten]["48h"], doc_duoc))
    print("%-18s %6d %6d" % ("Tổng", sum(b["24h"] for b in bang.values()),
                             sum(b["48h"] for b in bang.values())))
    so_ban = len(ch.GIO_BAN_TIN)
    print("\nMỗi ngày %d bản tin cần khoảng %d đến %d tin." % (so_ban, so_ban * 5, so_ban * 6))


def viet_md(ban, loai, tin, tieu_de_trang):
    from diemtin.kich_ban import loi_doc_day_du, muc_tieu, so_tieng
    tieng = so_tieng(loi_doc_day_du(ban))
    giay = int(tieng / ch.TOC_DO_DOC)
    dong = [
        "# %s — %s" % (tieu_de_trang, ch.BAN[loai]["ten"]),
        "",
        "**Tiêu đề video:** %s" % ban["tieu_de_video"],
        "",
        "**Độ dài:** %d tiếng, ước khoảng %d phút %02d giây (mục tiêu %d tiếng, %d phút)%s" % (
            tieng, giay // 60, giay % 60, muc_tieu(loai), ch.BAN[loai]["giay"] // 60,
            " — mô hình báo thiếu tư liệu nên viết ngắn" if ban["thieu_tu_lieu"] else ""),
        "",
        "## Mở đầu", "", ban["mo_dau"], "",
    ]
    for stt, t in enumerate(ban["cac_tin"], 1):
        dong += ["## %d. %s" % (stt, t["tieu_de"]), "", t["loi_doc"], ""]
        if 0 <= t["so_tin"] < len(tin):
            for m in tin[t["so_tin"]]["bai"]:
                dong.append("- Nguồn: [%s — %s](%s)" % (ch.TEN_NGUON[m["source"]], m["title"], m["link"]))
        dong += ["- Từ khóa hình: " + "; ".join(t["tu_khoa_hinh"]), ""]
    dong += ["## Kết", "", ban["ket"], "", "## Khi đăng", "", ban["mo_ta"], "",
             " ".join(ban["hashtag"]), ""]
    return "\n".join(dong)


def lenh_kich_ban(tham_so):
    bay_gio = datetime.now(ch.GIO_VN)
    so_ban = tham_so.ban or ban_theo_gio(bay_gio) or 1
    ngay = bay_gio.strftime("%Y-%m-%d")
    ma_ban_tin = "%s/ban-%d" % (ngay, so_ban)
    tong_hop = so_ban == len(ch.GIO_BAN_TIN)

    tin = lay_tin.lay_tin()
    so = lay_tin.doc_so()
    ung_vien, ghi_chu = lay_tin.ung_vien(tin, so, ma_ban_tin)
    print("Bản tin %s: %d tin ứng viên%s" % (
        ma_ban_tin, len(ung_vien), " (" + "; ".join(ghi_chu) + ")" if ghi_chu else ""))
    if tham_so.thu:
        for m in ung_vien:
            print("  %s  %-15s %s%s" % (
                m["luc"].astimezone(ch.GIO_VN).strftime("%d/%m %H:%M"), ch.TEN_NGUON[m["source"]],
                m["title"], "  [đã dùng]" if m["da_dung"] else ""))
        return
    if not ung_vien:
        sys.exit("Không có tin nào để làm bản tin.")

    nap_env()
    if not ch.co_khoa_ai():
        sys.exit("Chưa có khóa Milky API hay OpenAI API. Chép .env.example thành .env rồi điền khóa vào.")
    try:
        import openai
        from diemtin import kich_ban
    except ImportError:
        sys.exit("Chưa cài thư viện openai. Xem README.md, mục Cài đặt.")

    try:
        print("%s (%s) đang chọn tin…" % (ch.ten_ai(), ch.model()))
        da_chon = kich_ban.chon_tin(ung_vien, tong_hop)
        if not da_chon:
            sys.exit("Mô hình không chọn được tin nào đáng đưa.")
        for t in da_chon:
            print("  • %s (%d bài)" % (t["ten"], len(t["bai"])))
        print("Đang đọc bài gốc…")
        for t in da_chon:
            for m in t["bai"]:
                if m["source"] in ch.NGUON_CHI_CO_TOM_TAT:
                    continue
                m["noi_dung"], loi = doc_bai.doc_bai(m["link"])
                if loi:
                    print("  ! Không đọc được, dùng tóm tắt thay: %s (%s)" % (m["link"], loi))
        print("%s đang viết kịch bản…" % ch.ten_ai())
        ten = ten_ban_tin(so_ban)
        hai_ban = kich_ban.viet_kich_ban(
            da_chon, "Đây là %s, %s. Trong lời chào mở đầu, gọi đúng tên là \"%s\" và nói ngày." % (
                ten.lower(), ngay_chu(bay_gio).lower(), ten.lower()), cac_loai=tuple(ch.CAC_LOAI))
    except openai.AuthenticationError:
        sys.exit("Khóa %s API không hợp lệ. Xem README.md, mục Cài đặt." % ch.ten_ai())
    except openai.NotFoundError:
        sys.exit("Không dùng được mô hình %s. Đặt MILKY_MODEL hoặc OPENAI_MODEL trong .env "
                 "thành một mô hình dùng được." % ch.model())
    except openai.RateLimitError:
        sys.exit("%s API báo quá giới hạn lượt gọi hoặc tài khoản hết số dư." % ch.ten_ai())
    except openai.APIStatusError as loi:
        sys.exit("%s API báo lỗi %s: %s" % (ch.ten_ai(), loi.status_code, loi.message))
    except openai.APIConnectionError:
        sys.exit("Không kết nối được tới %s API. Kiểm tra mạng rồi chạy lại." % ch.ten_ai())
    except RuntimeError as loi:
        sys.exit(str(loi))

    thu_muc = ch.THU_MUC_KET_QUA / ngay / ("ban-%d" % so_ban)
    luu_kich_ban(thu_muc, ma_ban_tin, da_chon, hai_ban,
                 "%s ngày %s" % (ten, bay_gio.strftime("%d/%m/%Y")),
                 {"tieu_de_mo_dau": "%s %s" % (ten, bay_gio.strftime("%d/%m/%Y")),
                  "ten_ban_tin": ten, "ngay_chu": ngay_chu(bay_gio),
                  "ten_tep": "%s-%d-ban-tin-%s" % (ngay, so_ban, ["sang", "trua", "chieu", "toi"][so_ban - 1])})

    # Chỉ ghi sổ những tin thật sự lên kịch bản.
    da_len = {t["so_tin"] for loai in ch.CAC_LOAI for t in hai_ban[loai]["cac_tin"]}
    lay_tin.ghi_so(so, ma_ban_tin, [m["id"] for i, t in enumerate(da_chon) if i in da_len
                                    for m in t["bai"]])
    print("Xong. Kịch bản nằm ở: %s" % thu_muc)


def thu_muc_ban_tin(tham_so):
    """Thư mục bản tin được chỉ định, hoặc bản tin mới nhất đã có kịch bản."""
    if tham_so.ngay and tham_so.ban:
        return ch.THU_MUC_KET_QUA / tham_so.ngay / ("ban-%d" % tham_so.ban)
    if tham_so.ngay or tham_so.ban:
        sys.exit("Cần cả --ngay và --ban, hoặc bỏ cả hai để lấy bản tin mới nhất.")
    co_san = sorted(ch.THU_MUC_KET_QUA.glob("*/ban-*/kich-ban.json"))
    if not co_san:
        sys.exit("Chưa có kịch bản nào. Chạy lệnh kich-ban trước.")
    return co_san[-1].parent


def lenh_giong_doc(tham_so):
    thu_muc = thu_muc_ban_tin(tham_so)
    if not (thu_muc / "kich-ban.json").exists():
        sys.exit("Không thấy kịch bản ở %s" % thu_muc)
    try:
        from diemtin import giong_doc
    except ImportError:
        sys.exit("Chưa cài thư viện edge-tts. Xem README.md, mục Cài đặt.")
    for loai in ch.CAC_LOAI:
        print("Đang tạo giọng đọc: %s…" % ch.BAN[loai]["ten"])
        try:
            kq = giong_doc.tao(thu_muc, loai)
        except Exception as loi:  # edge-tts là dịch vụ không chính thức, có thể bị chặn bất chợt
            sys.exit("Không tạo được giọng đọc (%s: %s)" % (type(loi).__name__, loi))
        giay = int(round(kq["tong_giay"]))
        print("  %d phút %02d giây, %d tiếng, tốc độ thật %.2f tiếng/giây (mục tiêu %d phút)" % (
            giay // 60, giay % 60, kq["so_tieng"], kq["so_tieng"] / kq["tong_giay"],
            ch.BAN[loai]["giay"] // 60))
    print("Xong. Giọng đọc và phụ đề nằm ở: %s" % thu_muc)


def lenh_hinh(tham_so):
    thu_muc = thu_muc_ban_tin(tham_so)
    if not (thu_muc / "kich-ban.json").exists():
        sys.exit("Không thấy kịch bản ở %s" % thu_muc)
    nap_env()
    from diemtin import hinh
    thieu = [k for k in ("PEXELS_API_KEY", "PIXABAY_API_KEY") if not os.environ.get(k)]
    if thieu:
        print("Chưa có %s trong .env: bỏ qua kho tương ứng." % ", ".join(thieu))
    print("Đang tìm hình…")
    ket_qua = hinh.tim(thu_muc)
    print("Xong: %d hình cho %d tin, nằm ở %s" % (
        sum(len(t["hinh"]) for t in ket_qua), len(ket_qua), thu_muc / "hinh"))


def lenh_video(tham_so):
    thu_muc = thu_muc_ban_tin(tham_so)
    cac_loai = [tham_so.chi] if tham_so.chi else ch.CAC_LOAI
    for loai in cac_loai:
        thieu = [t for t in ("giong-doc-%s.mp3" % loai, "phu-de-%s.srt" % loai, "hinh.json")
                 if not (thu_muc / t).exists()]
        if thieu:
            sys.exit("Thiếu %s. Chạy các lệnh giong-doc và hinh trước." % ", ".join(thieu))
    try:
        from diemtin import dung_video
    except ImportError:
        sys.exit("Chưa cài imageio-ffmpeg. Xem README.md, mục Cài đặt.")
    for loai in cac_loai:
        print("Đang dựng video: %s…" % ch.BAN[loai]["ten"])
        try:
            dung_video.ve_thumbnail(thu_muc, loai)  # vẽ trước, vì thumbnail được ghép vào đầu video
            tep = dung_video.dung(thu_muc, loai, gioi_han=tham_so.thu, phu_de=ch.CO_PHU_DE)
        except RuntimeError as loi:
            sys.exit(str(loi))
        if tham_so.thu:
            print("  Bản xem thử: %s" % tep)
        else:
            print("  Đã chép ra: %s" % dung_video.chep_ra(thu_muc, loai, tep))


def luu_kich_ban(thu_muc, ma, da_chon, kich_ban_cac_loai, tieu_de_trang, them=None):
    thu_muc.mkdir(parents=True, exist_ok=True)
    for loai, ban in kich_ban_cac_loai.items():
        (thu_muc / ("kich-ban-%s.md" % loai)).write_text(
            viet_md(ban, loai, da_chon, tieu_de_trang), encoding="utf-8")
    du_lieu = {
        "ma": ma,
        "tin": [{"ten": t["ten"], "ly_do": t["ly_do"],
                 "bai": [{k: m.get(k) for k in ("id", "source", "title", "link", "image", "published")}
                         for m in t["bai"]]} for t in da_chon],
        "kich_ban": kich_ban_cac_loai,
    }
    du_lieu.update(them or {})
    (thu_muc / "kich-ban.json").write_text(
        json.dumps(du_lieu, ensure_ascii=False, indent=1), encoding="utf-8")


def lenh_chuyen_de(tham_so):
    """Làm trọn một video dọc cho bản tin chuyên đề: kịch bản, giọng đọc, hình, video."""
    from diemtin import chuyen_de
    cd = ch.CHUYEN_DE[tham_so.ten]
    bay_gio = datetime.now(ch.GIO_VN)
    ngay = bay_gio.strftime("%Y-%m-%d")
    thu_muc = ch.THU_MUC_KET_QUA / ngay / tham_so.ten
    buoc = ["kich-ban", "giong-doc", "hinh", "video"]
    buoc = buoc[buoc.index(tham_so.tu):buoc.index(tham_so.den) + 1]
    nap_env()
    if not ch.co_khoa_ai():
        sys.exit("Chưa có khóa Milky API hay OpenAI API. Chép .env.example thành .env rồi điền khóa vào.")
    import openai
    from diemtin import dung_video, giong_doc, hinh, kich_ban

    try:
        if "kich-ban" in buoc:
            print("Đang đọc RSS các báo %s…" % cd["ten"])
            tin, pham_vi = chuyen_de.trong_ngay(chuyen_de.lay_tin(tham_so.ten), bay_gio)
            print("%d bài %s." % (len(tin), pham_vi))
            if tham_so.thu:
                for m in tin:
                    print("  %s  %-16s %s" % (m["luc"].astimezone(ch.GIO_VN).strftime("%d/%m %H:%M"),
                                              ch.TEN_NGUON[m["source"]], m["title"][:90]))
                return
            if not tin:
                sys.exit("Không có bài nào để làm bản tin.")
            print("%s (%s) đang chọn tin…" % (ch.ten_ai(), ch.model()))
            da_chon = kich_ban.chon_tin(tin, tong_hop=True, boi_canh=cd["mo_ta"])
            if not da_chon:
                sys.exit("Mô hình không chọn được tin nào đáng đưa.")
            for t in da_chon:
                print("  • %s (%d bài)" % (t["ten"], len(t["bai"])))
            print("Đang đọc bài gốc…")
            chuyen_de.doc_bai_goc(da_chon)
            print("%s đang viết kịch bản…" % ch.ten_ai())
            ban = kich_ban.viet_kich_ban(da_chon, bay_gio.strftime("Bản tin ngày %d/%m/%Y."), cac_loai=("doc",),
                                         boi_canh=cd["mo_ta"])
            luu_kich_ban(thu_muc, "%s/%s" % (ngay, tham_so.ten), da_chon, ban,
                         "Điểm tin %s ngày %s" % (cd["ten"], bay_gio.strftime("%d/%m/%Y")),
                         {"tieu_de_mo_dau": "Điểm tin %s %s" % (cd["ten"], bay_gio.strftime("%d/%m"))})
            print("  Kịch bản: %s" % (thu_muc / "kich-ban-doc.md"))
        if "giong-doc" in buoc:
            ch.GIONG = ch.CAC_GIONG[tham_so.giong]
            ch.TOC_DO_GIONG = tham_so.toc_do
            print("Đang tạo giọng đọc (%s, tốc độ %s)…" % (ch.GIONG, ch.TOC_DO_GIONG))
            kq = giong_doc.tao(thu_muc, "doc")
            giay = int(round(kq["tong_giay"]))
            print("  %d phút %02d giây, %d tiếng" % (giay // 60, giay % 60, kq["so_tieng"]))
        if "hinh" in buoc:
            print("Đang tìm hình…")
            hinh.tim(thu_muc)
        if "video" in buoc:
            print("Đang dựng video dọc…")
            tep = dung_video.dung(thu_muc, "doc", phu_de=not tham_so.khong_phu_de)
            print("  Đã chép ra: %s" % dung_video.chep_ra(thu_muc, "doc", tep))
    except openai.APIStatusError as loi:
        sys.exit("%s API báo lỗi %s: %s" % (ch.ten_ai(), loi.status_code, loi.message))
    except openai.APIConnectionError:
        sys.exit("Không kết nối được tới %s API. Kiểm tra mạng rồi chạy lại." % ch.ten_ai())
    except RuntimeError as loi:
        sys.exit(str(loi))


def gui_telegram(thu_muc, bao=print):
    """Gửi thumbnail, video và phần mô tả của một bản tin về Telegram. Mỗi bản chỉ gửi một lần."""
    from diemtin import kho_tai, telegram
    du_lieu = json.loads((thu_muc / "kich-ban.json").read_text(encoding="utf-8"))
    dau = thu_muc / "da-gui-telegram.txt"
    if dau.exists():
        bao("Bản tin này đã gửi Telegram rồi, không gửi lại.")
        return
    for loai in ch.CAC_LOAI:
        ban = du_lieu["kich_ban"][loai]
        ten = "%s-%s" % (du_lieu.get("ten_tep") or du_lieu["ma"].replace("/", "-"), loai)
        video, bia = ch.THU_MUC_VIDEO / (ten + ".mp4"), ch.THU_MUC_VIDEO / (ten + "-thumbnail.jpg")
        giay = json.loads((thu_muc / ("thoi-luong-%s.json" % loai)).read_text(encoding="utf-8"))["tong_giay"]
        nhan = "%s, %s" % (du_lieu.get("ten_ban_tin") or "Bản tin", (du_lieu.get("ngay_chu") or "").lower())
        chu_thich = ch.THU_MUC_VIDEO / (ten + "-chu-thich.txt")
        nguon = ch.THU_MUC_VIDEO / (ten + "-nguon.txt")
        nang = video.stat().st_size / 1e6
        co_bia = ch.GUI_THUMBNAIL and bia.exists()
        if co_bia:
            telegram.gui_anh(bia, "Thumbnail: " + nhan)
        if ch.GIAO_BANG_LINK and kho_tai.dung_duoc():
            # Giao bằng link tải file gốc: Telegram không nén, và không vướng giới hạn 50 MB của bot.
            link = kho_tai.dua_len(ten, nhan, [(video, "video/mp4")] + (
                [(bia, "image/jpeg")] if co_bia else []))
            telegram.gui_tin("🎬 %s\n%s\n\nTải video gốc (%d phút %02d giây, %.0f MB):\n%s%s" % (
                nhan, ban["tieu_de_video"], giay // 60, giay % 60, nang, link[video.name],
                "\n\nTải thumbnail:\n" + link[bia.name] if co_bia else ""))
            kho_tai.don_cu(bao)
        elif video.stat().st_size < telegram.GIOI_HAN_TEP:
            rong, cao = ch.BAN[loai]["kho"]
            telegram.gui_video(video, "%s\n%s" % (nhan, ban["tieu_de_video"]), rong, cao, giay,
                               bia if co_bia else None)
        else:
            telegram.gui_tin("🎬 %s đã xong (%.0f MB, quá 50 MB nên không gửi được qua bot). "
                             "File nằm ở %s trên máy làm video." % (nhan, nang, video))
        telegram.gui_tin("📋 CHÚ THÍCH ĐỂ DÁN KHI ĐĂNG (không có link):")
        telegram.gui_tin(chu_thich.read_text(encoding="utf-8"))
        telegram.gui_tin("🗂 NGUỒN ĐỂ LƯU, KHÔNG ĐĂNG:\n\n" + nguon.read_text(encoding="utf-8"))
    dau.write_text(datetime.now(ch.GIO_VN).isoformat(), encoding="utf-8")
    bao("Đã gửi Telegram.")


def lenh_tu_dong(tham_so):
    """Làm trọn một bản tin: kịch bản, giọng đọc, hình, video, thumbnail, rồi gửi Telegram."""
    from diemtin import telegram
    nap_env()
    bay_gio = datetime.now(ch.GIO_VN)
    so_ban = tham_so.ban or ban_theo_gio(bay_gio)
    if not so_ban:
        # Lần chạy dự phòng của GitHub có khi trễ sang sau nửa đêm: không làm bản tin sáng từ lúc đó.
        print("Chưa đến giờ làm bản tin nào (%s), bỏ qua." % bay_gio.strftime("%H:%M"))
        return
    ngay = bay_gio.strftime("%Y-%m-%d")
    thu_muc = ch.THU_MUC_KET_QUA / ngay / ("ban-%d" % so_ban)
    ten = "%s ngày %s" % (ten_ban_tin(so_ban), bay_gio.strftime("%d/%m/%Y"))
    print("===== %s — bắt đầu lúc %s =====" % (ten, bay_gio.strftime("%H:%M")), flush=True)
    ma = "%s/ban-%d" % (ngay, so_ban)
    if tham_so.bo_qua_neu_da_lam and lay_tin.da_xong(ma):
        # Lần chạy dự phòng chỉ làm khi lần chạy trước chưa gửi được video: bản tin chỉ được ghi là
        # đã xong sau khi video đã gửi về Telegram, nên lần trước hỏng giữa chừng thì lần này làm lại.
        print("Bản tin này đã làm xong và gửi đi rồi, bỏ qua.")
        return
    viec = argparse.Namespace(ban=so_ban, ngay=ngay, thu=None, chi=None)
    # Bước nào đã có kết quả thì dùng lại, để chạy lại sau lỗi không phải làm từ đầu.
    buoc = [
        ("kịch bản", lenh_kich_ban, ["kich-ban.json"]),
        ("giọng đọc", lenh_giong_doc, ["giong-doc-%s.mp3" % l for l in ch.CAC_LOAI]),
        ("hình", lenh_hinh, ["hinh.json"]),
        ("video", lenh_video, ["video-%s.mp4" % l for l in ch.CAC_LOAI]
         + ["thumbnail-%s.jpg" % l for l in ch.CAC_LOAI]),
    ]
    def lam():
        nonlocal dang_lam
        for dang_lam, ham, tep in buoc:
            if not tham_so.lam_lai and all((thu_muc / t).exists() for t in tep):
                print("Đã có %s, dùng lại." % dang_lam, flush=True)
                continue
            with gioi_han_gio(dang_lam):
                ham(viec)
            sys.stdout.flush()
        dang_lam = "gửi Telegram"
        if tham_so.khong_gui:
            print("Không gửi Telegram (--khong-gui).")
        elif not telegram.co_khoa():
            print("Chưa có TELEGRAM_BOT_TOKEN và TELEGRAM_CHAT_ID trong .env: không gửi được Telegram.")
        else:
            gui_telegram(thu_muc)
            lay_tin.ghi_xong(ma)

    def bao_telegram(chu):
        print(chu, flush=True)
        if telegram.co_khoa() and not tham_so.khong_gui:
            try:
                telegram.gui_tin(chu)
            except RuntimeError as loi_gui:
                print("Không báo được lỗi qua Telegram: %s" % loi_gui)

    # Lỗi thì tự làm lại sau mỗi quãng nghỉ dài dần; bước đã xong được dùng lại nên lần sau làm tiếp
    # từ bước hỏng. Chỉ báo Telegram ở lần lỗi đầu và khi đã hết lượt, để không nhắn dồn dập.
    nghi = list(ch.NGHI_THU_LAI_PHUT) if tham_so.thu_lai else []
    dang_lam, lan = "", 0
    while True:
        lan += 1
        try:
            lam()
            break
        except (SystemExit, Exception) as loi:
            if isinstance(loi, SystemExit) and loi.code in (0, None):
                raise
            tham_so.lam_lai = False  # lần thử lại chỉ làm tiếp, không xóa những bước đã xong
            ly_do = str(loi.code if isinstance(loi, SystemExit)
                        else "%s: %s" % (type(loi).__name__, loi))[:600]
            if not nghi:
                bao_telegram("⚠️ %s: lỗi ở bước %s%s.\n%s" % (
                    ten, dang_lam, ", đã thử %d lần vẫn chưa được" % lan if lan > 1 else "", ly_do))
                sys.exit(1)
            cho = nghi.pop(0)
            chu = "⚠️ %s: lỗi ở bước %s (lần %d). Tự thử lại sau %d phút.\n%s" % (
                ten, dang_lam, lan, cho, ly_do)
            if lan == 1:
                bao_telegram(chu + "\nTool sẽ tự thử thêm %d lần trong khoảng %d phút tới." % (
                    len(nghi) + 1, cho + sum(nghi)))
            else:
                print(chu, flush=True)
            time.sleep(cho * 60)
    if lan > 1:
        print("Thành công ở lần thử thứ %d." % lan, flush=True)
    xong = datetime.now(ch.GIO_VN)
    print("===== Xong lúc %s, mất %d phút =====" % (
        xong.strftime("%H:%M"), (xong - bay_gio).total_seconds() // 60), flush=True)


def main():
    phan_tich = argparse.ArgumentParser(description="Tool làm video điểm tin")
    lenh = phan_tich.add_subparsers(dest="lenh")
    lenh.add_parser("thong-ke", help="đếm số tin mỗi nguồn")
    kb = lenh.add_parser("kich-ban", help="chọn tin và viết kịch bản")
    kb.add_argument("--ban", type=int, choices=range(1, len(ch.GIO_BAN_TIN) + 1),
                    help="số bản tin trong ngày (mặc định: theo giờ hiện tại)")
    kb.add_argument("--thu", action="store_true", help="chỉ liệt kê tin ứng viên")
    gd = lenh.add_parser("giong-doc", help="tạo giọng đọc và phụ đề từ kịch bản")
    gd.add_argument("--ngay", help="ngày của bản tin, dạng 2026-12-06")
    gd.add_argument("--ban", type=int, choices=range(1, len(ch.GIO_BAN_TIN) + 1))
    hi = lenh.add_parser("hinh", help="tìm và tải hình minh họa")
    hi.add_argument("--ngay", help="ngày của bản tin, dạng 2026-12-06")
    hi.add_argument("--ban", type=int, choices=range(1, len(ch.GIO_BAN_TIN) + 1))
    vi = lenh.add_parser("video", help="dựng hai video từ giọng đọc, phụ đề và hình")
    vi.add_argument("--ngay", help="ngày của bản tin, dạng 2026-12-06")
    vi.add_argument("--ban", type=int, choices=range(1, len(ch.GIO_BAN_TIN) + 1))
    vi.add_argument("--thu", type=float, help="chỉ dựng số giây đầu để xem thử")
    vi.add_argument("--chi", choices=["doc", "ngang"], help="chỉ dựng một bản")
    cd = lenh.add_parser("chuyen-de", help="làm trọn một video dọc điểm tin chuyên đề")
    cd.add_argument("ten", choices=sorted(ch.CHUYEN_DE))
    cd.add_argument("--thu", action="store_true", help="chỉ liệt kê bài tìm được")
    cd.add_argument("--tu", choices=["kich-ban", "giong-doc", "hinh", "video"], default="kich-ban",
                    help="chạy tiếp từ bước này (dùng lại kết quả các bước trước)")
    cd.add_argument("--giong", choices=sorted(ch.CAC_GIONG), default="nu", help="giọng đọc nữ hoặc nam")
    cd.add_argument("--toc-do", default=ch.TOC_DO_GIONG, help='tốc độ đọc, ví dụ "+10%%"')
    cd.add_argument("--khong-phu-de", action="store_true", help="không chèn phụ đề vào video")
    cd.add_argument("--den", choices=["kich-ban", "giong-doc", "hinh", "video"], default="video",
                    help="dừng sau bước này")
    td = lenh.add_parser("tu-dong", help="làm trọn một bản tin rồi gửi Telegram (dùng cho lịch chạy)")
    td.add_argument("--ban", type=int, choices=range(1, len(ch.GIO_BAN_TIN) + 1),
                    help="số bản tin trong ngày (mặc định: theo giờ hiện tại)")
    td.add_argument("--khong-gui", action="store_true", help="không gửi Telegram")
    td.add_argument("--lam-lai", action="store_true", help="làm lại từ đầu, không dùng kết quả đã có")
    td.add_argument("--thu-lai", action="store_true",
                    help="lỗi thì tự làm lại nhiều lần, nghỉ dài dần giữa các lần")
    td.add_argument("--bo-qua-neu-da-lam", action="store_true",
                    help="không làm gì nếu sổ tin cho thấy bản tin này đã được làm (dùng cho lịch dự phòng)")
    tham_so = phan_tich.parse_args()
    if tham_so.lenh == "thong-ke":
        lenh_thong_ke(tham_so)
    elif tham_so.lenh == "kich-ban":
        lenh_kich_ban(tham_so)
    elif tham_so.lenh == "giong-doc":
        lenh_giong_doc(tham_so)
    elif tham_so.lenh == "hinh":
        lenh_hinh(tham_so)
    elif tham_so.lenh == "video":
        lenh_video(tham_so)
    elif tham_so.lenh == "tu-dong":
        lenh_tu_dong(tham_so)
    elif tham_so.lenh == "chuyen-de":
        lenh_chuyen_de(tham_so)
    else:
        phan_tich.print_help()


if __name__ == "__main__":
    main()
