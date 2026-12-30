"""Dựng video từ giọng đọc, phụ đề và hình minh họa bằng ffmpeg."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import imageio_ffmpeg

from . import cau_hinh as ch

FF = imageio_ffmpeg.get_ffmpeg_exe()
FPS = 30


def _tim_phong():
    """Phông chữ có dấu tiếng Việt: Arial trên macOS; trên Linux (máy chủ GitHub) hỏi fontconfig.

    Trả về (file phông đậm, file phông thường, tên họ phông để ghi vào phụ đề).
    """
    mac = Path("/System/Library/Fonts/Supplemental")
    if (mac / "Arial Bold.ttf").exists():
        return str(mac / "Arial Bold.ttf"), str(mac / "Arial.ttf"), "Arial"
    for ho in ("Liberation Sans", "DejaVu Sans"):
        try:
            tep = [subprocess.run(["fc-match", "-f", "%{family[0]}|%{file}", "%s:%s" % (ho, kieu)],
                                  capture_output=True, text=True).stdout.split("|")
                   for kieu in ("bold", "regular")]
        except OSError:
            break
        if all(len(t) == 2 and t[0] == ho and Path(t[1]).exists() for t in tep):
            return tep[0][1], tep[1][1], ho
    raise RuntimeError("Không tìm thấy phông chữ (Arial, Liberation Sans hoặc DejaVu Sans).")


PHONG_DAM, PHONG_THUONG, HO_PHONG = _tim_phong()

# Vị trí chữ theo từng khổ. Khổ dọc né phần trên và dưới mà giao diện Reels che mất.
# logo: (x, y, cỡ) trong video; chữ tiêu đề nằm bên dưới (khổ dọc) hoặc bên phải (khổ ngang) logo.
BO_CUC = {
    "doc": {"tieu_de": (50, 250, 56), "nguon": (50, 332, 30), "nhan": 150, "phu_de": (56, 430),
            "logo": (50, 80, 150)},
    "ngang": {"tieu_de": (190, 48, 50), "nguon": (190, 120, 28), "nhan": 44, "phu_de": (52, 70),
              "logo": (50, 36, 120)},
}
LOGO = ch.GOC / "tai-san" / "logo.png"  # không có file này thì video không gắn logo


def _ff(tham_so, cwd):
    kq = subprocess.run([FF, "-hide_banner", "-loglevel", "error", "-y"] + tham_so,
                        cwd=str(cwd), capture_output=True, text=True)
    if kq.returncode != 0:
        raise RuntimeError("ffmpeg lỗi: " + kq.stderr.strip()[-600:])


def _kich_thuoc(tep):
    """Chiều rộng, chiều cao của ảnh (đọc từ thông tin ffmpeg in ra)."""
    kq = subprocess.run([FF, "-hide_banner", "-i", str(tep)], capture_output=True, text=True)
    tim = re.search(r"Video:.*?\b(\d{2,5})x(\d{2,5})\b", kq.stderr)
    return (int(tim.group(1)), int(tim.group(2))) if tim else (16, 9)


def _chan(so):
    return int(so) // 2 * 2


def _chu(thu_muc, ten, noi_dung):
    """Ghi chữ ra file để đưa vào drawtext, tránh phải thoát ký tự đặc biệt. Các drawtext đều đặt
    expansion=none, nếu không dấu % trong chữ (như "thuế VAT 10%") làm ffmpeg báo lỗi."""
    (thu_muc / ten).write_text(noi_dung, encoding="utf-8")
    return ten


# ---------- Lên danh sách cảnh ----------

def len_canh(thu_muc, loai, gioi_han=None):
    """Chia thời lượng từng phần thành các cảnh, mỗi cảnh một hình. Trả về (cảnh, phần)."""
    tl = json.loads((thu_muc / ("thoi-luong-%s.json" % loai)).read_text(encoding="utf-8"))
    du_lieu = json.loads((thu_muc / "kich-ban.json").read_text(encoding="utf-8"))
    ban = du_lieu["kich_ban"][loai]
    hinh = {t["so_tin"]: [dict(m, duong_dan=thu_muc / t["thu_muc"] / m["tep"]) for m in t["hinh"]]
            for t in json.loads((thu_muc / "hinh.json").read_text(encoding="utf-8"))["tin"]}
    # Mở đầu và kết dùng ảnh đầu tiên của từng tin trong bản này.
    chung = [next((m for m in hinh.get(t["so_tin"], []) if m["loai"] == "anh"), None)
             for t in ban["cac_tin"]]
    chung = [m for m in chung if m]

    canh, phan = [], []
    for p in tl["phan"]:
        if gioi_han and p["bat_dau"] >= gioi_han:
            break
        ket_thuc = min(p["ket_thuc"], gioi_han) if gioi_han else p["ket_thuc"]
        if p["ma"].startswith("tin-"):
            tin = ban["cac_tin"][int(p["ma"][4:]) - 1]
            kho = hinh.get(tin["so_tin"], []) or chung
            bai = du_lieu["tin"][tin["so_tin"]]["bai"] if tin["so_tin"] < len(du_lieu["tin"]) else []
            nguon = ", ".join(dict.fromkeys(ch.TEN_NGUON[b["source"]] for b in bai))
            phan.append({"bat_dau": p["bat_dau"], "ket_thuc": ket_thuc, "tieu_de": tin["tieu_de"],
                         "nguon": "Nguồn: " + nguon if nguon else ""})
        else:
            kho = chung
            if p["ma"] == "mo-dau":
                phan.append({"bat_dau": p["bat_dau"], "ket_thuc": ket_thuc,
                             "tieu_de": du_lieu.get("tieu_de_mo_dau") or (
                                 "Điểm tin " + "/".join(reversed(du_lieu["ma"][:10].split("-")))),
                             "nguon": ""})
        if not kho:
            raise RuntimeError("Không có hình nào cho phần: " + p["ten"])
        dai = ket_thuc - p["bat_dau"]
        so_canh = max(1, int(round(dai / ch.GIAY_MOI_CANH)))
        for i in range(so_canh):
            dau = p["bat_dau"] + dai * i / so_canh
            cuoi = p["bat_dau"] + dai * (i + 1) / so_canh
            # Tính theo số khung hình tuyệt đối để tổng độ dài hình khớp đúng với tiếng.
            canh.append({"hinh": kho[i % len(kho)],
                         "so_khung": int(round(cuoi * FPS)) - int(round(dau * FPS))})
    return canh, phan


# ---------- Dựng từng cảnh ----------

def _nhan(muc):
    if "(ảnh bài gốc)" in muc["nguon"]:
        return "Ảnh: " + muc["tac_gia"]
    return ("Video minh họa: " if muc["loai"] == "video" else "Ảnh minh họa: ") + muc["nguon"]


def dung_canh(tam, loai, stt, canh):
    rong, cao = ch.BAN[loai]["kho"]
    muc, n = canh["hinh"], canh["so_khung"]
    ten = "canh-%03d.mp4" % stt
    nhan = "drawtext=fontfile=thuong.ttf:textfile=%s:expansion=none:fontsize=24:fontcolor=white@0.9:box=1:" \
           "boxcolor=black@0.45:boxborderw=8:x=w-tw-28:y=%d" % (
               _chu(tam, "nhan-%03d.txt" % stt, _nhan(muc)), BO_CUC[loai]["nhan"])
    ma_hoa = ["-an", "-frames:v", str(n), "-r", str(FPS), "-c:v", "libx264", "-preset", "veryfast",
              "-crf", "18", "-pix_fmt", "yuv420p", ten]
    if muc["loai"] == "video":
        loc = "scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,fps=%d,%s" % (
            rong, cao, rong, cao, FPS, nhan)
        _ff(["-stream_loop", "-1", "-i", str(muc["duong_dan"]), "-vf", loc] + ma_hoa, tam)
        return ten

    r, c = _kich_thuoc(muc["duong_dan"])
    ti_le = r / float(c)
    # Ảnh khác khổ nhiều thì đặt ảnh giữa khung, nền là chính ảnh đó làm mờ, để không cắt mất quá nhiều.
    if loai == "doc":
        fr, fc = rong, min(cao, _chan(rong / min(ti_le, 1.0)))
    else:
        fr, fc = min(rong, _chan(cao * max(ti_le, 1.0))), cao
    # Phóng to hoặc thu nhỏ chậm 8% cho ảnh tĩnh đỡ đơ; dựng ở cỡ gấp đôi để chuyển động mượt.
    zoom = "1+0.08*on/%d" % n if stt % 2 == 0 else "1.08-0.08*on/%d" % n
    loc = (
        "[0:v]split=2[a][b];"
        "[a]scale=%(w)d:%(h)d:force_original_aspect_ratio=increase,crop=%(w)d:%(h)d,"
        "boxblur=24:4,eq=brightness=-0.12[nen];"
        "[b]scale=%(fw)d:%(fh)d:force_original_aspect_ratio=increase,crop=%(fw)d:%(fh)d[anh];"
        "[nen][anh]overlay=(W-w)/2:(H-h)/2,scale=%(w2)d:%(h2)d,"
        "zoompan=z='%(z)s':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':d=%(n)d:s=%(w)dx%(h)d:fps=%(fps)d,"
        "%(nhan)s[v]"
    ) % {"w": rong, "h": cao, "fw": fr, "fh": fc, "w2": rong * 2, "h2": cao * 2, "z": zoom, "n": n,
         "fps": FPS, "nhan": nhan}
    _ff(["-i", str(muc["duong_dan"]), "-filter_complex", loc, "-map", "[v]"] + ma_hoa, tam)
    return ten


# ---------- Phụ đề ----------

def _gio_ass(giay):
    cs = int(round(giay * 100))
    return "%d:%02d:%02d.%02d" % (cs // 360000, cs // 6000 % 60, cs // 100 % 60, cs % 100)


def viet_ass(thu_muc, tam, loai, gioi_han=None):
    rong, cao = ch.BAN[loai]["kho"]
    co_chu, le_duoi = BO_CUC[loai]["phu_de"]
    dong = []
    for khoi in (thu_muc / ("phu-de-%s.srt" % loai)).read_text(encoding="utf-8").strip().split("\n\n"):
        hang = khoi.split("\n")
        tim = re.findall(r"(\d+):(\d+):(\d+),(\d+)", hang[1])
        dau, cuoi = [int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000.0 for h, m, s, ms in tim]
        dong.append([dau, cuoi, " ".join(hang[2:])])
    for i in range(len(dong) - 1):  # nối liền các dòng sát nhau để phụ đề không nhấp nháy
        if dong[i + 1][0] - dong[i][1] < 0.4:
            dong[i][1] = dong[i + 1][0]
    dau_tep = """[Script Info]
ScriptType: v4.00+
PlayResX: %d
PlayResY: %d
WrapStyle: 0
ScaledBorderAndShadow: yes

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,%s,%d,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,4,1,2,50,50,%d,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
""" % (rong, cao, HO_PHONG, co_chu, le_duoi)
    su_kien = ["Dialogue: 0,%s,%s,Default,,0,0,0,,%s" % (_gio_ass(a), _gio_ass(b), chu.replace("{", "(").replace("}", ")"))
               for a, b, chu in dong if not gioi_han or a < gioi_han]
    (tam / "phu-de.ass").write_text(dau_tep + "\n".join(su_kien) + "\n", encoding="utf-8")


# ---------- Ghép thành video ----------

def dung(thu_muc, loai, bao=print, gioi_han=None, phu_de=True):
    """Dựng video cho một bản. Trả về đường dẫn file mp4."""
    tam = thu_muc / "tam" / loai
    if tam.exists():
        shutil.rmtree(str(tam))
    tam.mkdir(parents=True)
    shutil.copy(PHONG_DAM, str(tam / "dam.ttf"))
    shutil.copy(PHONG_THUONG, str(tam / "thuong.ttf"))

    canh, phan = len_canh(thu_muc, loai, gioi_han)
    tep_canh = []
    for stt, c in enumerate(canh):
        if stt % 10 == 0:
            bao("    cảnh %d/%d…" % (stt + 1, len(canh)))
        tep_canh.append(dung_canh(tam, loai, stt, c))
    (tam / "ds.txt").write_text("".join("file '%s'\n" % t for t in tep_canh), encoding="utf-8")
    _ff(["-f", "concat", "-safe", "0", "-i", "ds.txt", "-c", "copy", "hinh.mp4"], tam)

    if phu_de:
        viet_ass(thu_muc, tam, loai, gioi_han)
    bo = BO_CUC[loai]
    loc = []
    for i, p in enumerate(phan):
        luc = "enable='between(t,%.2f,%.2f)'" % (p["bat_dau"], p["ket_thuc"])
        x, y, co = bo["tieu_de"]
        loc.append("drawtext=fontfile=dam.ttf:textfile=%s:expansion=none:fontsize=%d:fontcolor=white:box=1:"
                   "boxcolor=0xB80000@0.92:boxborderw=14:x=%d:y=%d:%s" % (
                       _chu(tam, "tieu-de-%d.txt" % i, p["tieu_de"]), co, x, y, luc))
        if p["nguon"]:
            x, y, co = bo["nguon"]
            loc.append("drawtext=fontfile=thuong.ttf:textfile=%s:expansion=none:fontsize=%d:fontcolor=white:box=1:"
                       "boxcolor=black@0.6:boxborderw=10:x=%d:y=%d:%s" % (
                           _chu(tam, "nguon-%d.txt" % i, p["nguon"]), co, x, y, luc))
    if ch.WATERMARK:  # chữ mờ ở giữa khung hình, hiện suốt video
        loc.append("drawtext=fontfile=dam.ttf:textfile=%s:expansion=none:fontsize=%d:fontcolor=white@0.32:"
                   "shadowcolor=black@0.25:shadowx=2:shadowy=2:x=(w-tw)/2:y=(h-th)/2" % (
                       _chu(tam, "watermark.txt", ch.WATERMARK), 64 if loai == "doc" else 72))
    ra = thu_muc / ("video-%s.mp4" % loai)
    bao("    ghép hình, tiếng%s…" % (" và phụ đề" if phu_de else ""))
    vao = ["-i", "hinh.mp4", "-i", str(thu_muc / ("giong-doc-%s.mp3" % loai))]
    tran_bit = []
    if ch.MB_TOI_DA and not gioi_han:
        # Chia dung lượng cho phép theo độ dài video, trừ phần tiếng (128k) và 3% cho phần đóng gói.
        giay = json.loads((thu_muc / ("thoi-luong-%s.json" % loai)).read_text(encoding="utf-8"))["tong_giay"]
        kbit = min(6000, int(ch.MB_TOI_DA * 8000 * 0.97 / giay - 128))
        tran_bit = ["-maxrate", "%dk" % kbit, "-bufsize", "%dk" % (kbit * 2)]
    # Xếp lớp từ dưới lên: hình + chữ, logo, thumbnail phủ kín mấy giây đầu, rồi phụ đề trên cùng.
    chuoi, lop, so_vao = ["[0:v]%s[l0]" % (",".join(loc) or "null")], 0, 2
    if LOGO.exists():
        x, y, co = bo["logo"]
        vao += ["-loop", "1", "-i", str(LOGO)]  # lặp ảnh để nó hiện suốt video
        chuoi.append("[%d:v]scale=%d:%d[lg];[l%d][lg]overlay=%d:%d:shortest=1[l%d]" % (
            so_vao, co, co, lop, x, y, lop + 1))
        lop, so_vao = lop + 1, so_vao + 1
    bia = thu_muc / ("thumbnail-%s.jpg" % loai)
    if ch.GIAY_THUMBNAIL and bia.exists():
        vao += ["-loop", "1", "-i", str(bia)]
        chuoi.append("[l%d][%d:v]overlay=0:0:enable='lt(t,%.2f)':shortest=1[l%d]" % (
            lop, so_vao, ch.GIAY_THUMBNAIL, lop + 1))
        lop, so_vao = lop + 1, so_vao + 1
    chuoi.append("[l%d]%s[v]" % (lop, "ass=phu-de.ass:fontsdir=." if phu_de else "null"))
    chuoi = ";".join(chuoi)
    _ff(vao + ["-filter_complex", chuoi, "-map", "[v]", "-map", "1:a",
         "-c:v", "libx264", "-preset", "medium", "-crf", "20"]
        + tran_bit
        # Giọng đọc gốc là một kênh 24 kHz; tiếng kiểu đó có điện thoại không phát được trong Telegram,
        # nên đổi sang dạng phổ thông nhất: AAC-LC hai kênh 48 kHz.
        + ["-pix_fmt", "yuv420p", "-c:a", "aac", "-profile:a", "aac_low", "-ar", "48000", "-ac", "2",
           "-b:a", "128k", "-shortest", "-movflags", "+faststart"]
        + (["-t", str(gioi_han)] if gioi_han else []) + ["dang-dung.mp4"], tam)
    # Dựng ra file tạm rồi mới đổi tên: ffmpeg lỗi giữa chừng thì không để lại video hỏng mang tên
    # thật, kẻo lần tự thử lại tưởng bước video đã xong.
    shutil.move(str(tam / "dang-dung.mp4"), str(ra))
    shutil.rmtree(str(tam))
    return ra


def ve_thumbnail(thu_muc, loai):
    """Vẽ hình thumbnail: ảnh của tin đầu làm nền, giữa hình ghi tên bản tin và ngày tháng năm."""
    du_lieu = json.loads((thu_muc / "kich-ban.json").read_text(encoding="utf-8"))
    dong_1 = du_lieu.get("ten_ban_tin") or "BẢN TIN"
    dong_2 = du_lieu.get("ngay_chu") or ""
    rong, cao = ch.BAN[loai]["kho"]
    ban = du_lieu["kich_ban"][loai]
    kho = {t["so_tin"]: t for t in json.loads((thu_muc / "hinh.json").read_text(encoding="utf-8"))["tin"]}
    nen = None
    for t in ban["cac_tin"]:
        muc = kho.get(t["so_tin"])
        anh = [m for m in (muc["hinh"] if muc else []) if m["loai"] == "anh"]
        if anh:
            nen = thu_muc / muc["thu_muc"] / anh[0]["tep"]
            break
    tam = thu_muc / "tam" / "thumbnail"
    if tam.exists():
        shutil.rmtree(str(tam))
    tam.mkdir(parents=True)
    shutil.copy(PHONG_DAM, str(tam / "dam.ttf"))
    co_1 = 112 if loai == "doc" else 170
    co_2 = 64 if loai == "doc" else 76
    giua = cao // 2
    chu = ("drawbox=x=0:y=%d:w=iw:h=%d:color=black@0.55:t=fill,"
           "drawtext=fontfile=dam.ttf:textfile=%s:expansion=none:fontsize=%d:fontcolor=white:box=1:boxcolor=0xB80000@0.95:"
           "boxborderw=34:x=(w-tw)/2:y=%d,"
           "drawtext=fontfile=dam.ttf:textfile=%s:expansion=none:fontsize=%d:fontcolor=white:x=(w-tw)/2:y=%d" % (
               giua - 260, 520, _chu(tam, "d1.txt", dong_1.upper()), co_1, giua - 150,
               _chu(tam, "d2.txt", dong_2), co_2, giua + 90))
    ra = thu_muc / ("thumbnail-%s.jpg" % loai)
    if nen:
        vao = ["-i", str(nen)]
        loc = "scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,eq=brightness=-0.08,%s" % (
            rong, cao, rong, cao, chu)
    else:
        vao, loc = ["-f", "lavfi", "-i", "color=c=0x14213D:s=%dx%d" % (rong, cao)], chu
    chuoi = "[0:v]%s[v]" % loc
    if LOGO.exists():  # logo lớn, giữa hình, phía trên dải chữ
        vao += ["-i", str(LOGO)]
        chuoi = "[0:v]%s[nen];[1:v]scale=360:360[lg];[nen][lg]overlay=(W-w)/2:%d[v]" % (loc, giua - 680)
    _ff(vao + ["-filter_complex", chuoi, "-map", "[v]", "-frames:v", "1", "-q:v", "3", str(ra)], tam)
    shutil.rmtree(str(tam))
    return ra


def chep_ra(thu_muc, loai, tep_video):
    """Chép video, chú thích để đăng và danh sách nguồn ra thư mục video thành phẩm."""
    du_lieu = json.loads((thu_muc / "kich-ban.json").read_text(encoding="utf-8"))
    ban = du_lieu["kich_ban"][loai]
    ch.THU_MUC_VIDEO.mkdir(parents=True, exist_ok=True)
    ten = "%s-%s" % (du_lieu.get("ten_tep") or du_lieu["ma"].replace("/", "-"), loai)
    dich = ch.THU_MUC_VIDEO / (ten + ".mp4")
    shutil.copy(str(tep_video), str(dich))
    nguon, ten_nguon = [], []
    for t in ban["cac_tin"]:
        if t["so_tin"] < len(du_lieu["tin"]):
            bai = du_lieu["tin"][t["so_tin"]]["bai"]
            nguon += ["- %s: %s" % (ch.TEN_NGUON[b["source"]], b["link"]) for b in bai]
            ten_nguon += [ch.TEN_NGUON[b["source"]] for b in bai]
    # Chú thích để dán khi đăng: không có link nào, vì Facebook giảm lượt tiếp cận của bài nhiều link.
    chu_thich = [ban["tieu_de_video"], "", ban["mo_ta"], "",
                 "Nguồn: " + ", ".join(dict.fromkeys(ten_nguon)), "", " ".join(ban["hashtag"])]
    (ch.THU_MUC_VIDEO / (ten + "-chu-thich.txt")).write_text("\n".join(chu_thich), encoding="utf-8")
    # Danh sách link bài gốc và nguồn hình: để lưu và tra cứu, không đăng.
    ghi_nguon = thu_muc / "ghi-nguon-hinh.txt"
    luu = ["Nguồn tin:"] + list(dict.fromkeys(nguon))
    luu += ["", ghi_nguon.read_text(encoding="utf-8") if ghi_nguon.exists() else ""]
    (ch.THU_MUC_VIDEO / (ten + "-nguon.txt")).write_text("\n".join(luu), encoding="utf-8")
    bia = thu_muc / ("thumbnail-%s.jpg" % loai)
    if bia.exists():
        shutil.copy(str(bia), str(ch.THU_MUC_VIDEO / (ten + "-thumbnail.jpg")))
    return dich
