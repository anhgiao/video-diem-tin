"""Chuyển kịch bản thành giọng đọc (edge-tts) và phụ đề khớp tiếng."""
import asyncio
import json
import time

import edge_tts

from . import cau_hinh as ch

# edge-tts trả về mp3 một kênh, tốc độ bit cố định 48 kbps, nên tính được thời lượng từ kích thước.
BYTE_MOI_GIAY = 48000 / 8.0
DAU_NGAT_CAU = (".", "?", "!", "…", ":", ";")


async def _doc(chu):
    """Đọc một đoạn. Trả về (dữ liệu mp3, [(bắt đầu, kết thúc, chữ)] theo giây)."""
    may = edge_tts.Communicate(chu, ch.GIONG, rate=ch.TOC_DO_GIONG, boundary="WordBoundary")
    am, moc = bytearray(), []
    async for manh in may.stream():
        if manh["type"] == "audio":
            am.extend(manh["data"])
        elif manh["type"] == "WordBoundary":
            dau = manh["offset"] / 1e7
            moc.append((dau, dau + manh["duration"] / 1e7, manh["text"]))
    return bytes(am), moc


def doc(chu):
    """Đọc một đoạn, tự thử lại khi dịch vụ đóng kết nối giữa chừng (xảy ra khá thường xuyên)."""
    for lan in range(ch.SO_LAN_THU_GIONG):
        try:
            am, moc = asyncio.run(_doc(chu))
            if am and moc:
                return am, moc
            loi = "không có âm thanh"
        except Exception as e:  # lỗi mạng hoặc dịch vụ từ chối tạm thời
            loi = type(e).__name__
        if lan + 1 < ch.SO_LAN_THU_GIONG:
            time.sleep(min(2 + 3 * lan, 15))
    raise RuntimeError("thử %d lần vẫn lỗi (%s)" % (ch.SO_LAN_THU_GIONG, loi))


def chia_dong(chu, moc, dai_toi_da):
    """Gom các mốc từng từ thành dòng phụ đề, lấy chữ từ kịch bản gốc để giữ dấu câu.

    Trả về [(bắt đầu, kết thúc, dòng chữ)].
    """
    # Tìm vị trí từng mốc trong kịch bản gốc; không tìm thấy thì dùng chữ của chính mốc đó.
    vi_tri, con_tro = [], 0
    for _, _, tu in moc:
        tim = chu.find(tu, con_tro)
        vi_tri.append(tim)
        if tim >= 0:
            con_tro = tim + len(tu)
    khop = all(v >= 0 for v in vi_tri)

    dong, dau = [], 0
    for i in range(len(moc)):
        het = i == len(moc) - 1
        if khop:
            doan = chu[vi_tri[dau]:len(chu) if het else vi_tri[i + 1]].strip()
            them = "" if het else chu[vi_tri[i + 1]:len(chu) if i + 2 >= len(moc) else vi_tri[i + 2]]
        else:
            doan = " ".join(m[2] for m in moc[dau:i + 1])
            them = "" if het else moc[i + 1][2]
        ngat = het or doan.endswith(DAU_NGAT_CAU) or len(doan) + len(them.strip()) + 1 > dai_toi_da \
            or (doan.endswith(",") and len(doan) > dai_toi_da * 0.6)
        if ngat:
            dong.append((moc[dau][0], moc[i][1], doan))
            dau = i + 1
    return dong


def _gio_srt(giay):
    ms = int(round(giay * 1000))
    return "%02d:%02d:%02d,%03d" % (ms // 3600000, ms // 60000 % 60, ms // 1000 % 60, ms % 1000)


def tao(thu_muc, loai):
    """Tạo giọng đọc và phụ đề cho một bản ("doc" hoặc "ngang"). Trả về bảng thời lượng."""
    ban = json.loads((thu_muc / "kich-ban.json").read_text(encoding="utf-8"))["kich_ban"][loai]
    phan = [("mo-dau", "Mở đầu", ban["mo_dau"])]
    phan += [("tin-%d" % i, t["tieu_de"], t["loi_doc"]) for i, t in enumerate(ban["cac_tin"], 1)]
    phan += [("ket", "Kết", ban["ket"])]

    am_tat_ca, phu_de, bang, luc = bytearray(), [], [], 0.0
    for ma, ten, chu in phan:
        try:
            am, moc = doc(chu)
        except RuntimeError as loi:
            raise RuntimeError('phần "%s": %s' % (ten, loi))
        dai = len(am) / BYTE_MOI_GIAY
        for dau, cuoi, dong in chia_dong(chu, moc, ch.BAN[loai]["phu_de"]):
            phu_de.append((luc + dau, luc + cuoi, dong))
        bang.append({"ma": ma, "ten": ten, "bat_dau": round(luc, 2), "ket_thuc": round(luc + dai, 2),
                     "so_tieng": len(chu.split())})
        am_tat_ca.extend(am)
        luc += dai

    (thu_muc / ("giong-doc-%s.mp3" % loai)).write_bytes(bytes(am_tat_ca))
    srt = ["%d\n%s --> %s\n%s\n" % (i, _gio_srt(a), _gio_srt(max(b, a + 0.3)), dong)
           for i, (a, b, dong) in enumerate(phu_de, 1)]
    (thu_muc / ("phu-de-%s.srt" % loai)).write_text("\n".join(srt), encoding="utf-8")
    ket_qua = {"giong": ch.GIONG, "tong_giay": round(luc, 2),
               "so_tieng": sum(p["so_tieng"] for p in bang), "phan": bang}
    (thu_muc / ("thoi-luong-%s.json" % loai)).write_text(
        json.dumps(ket_qua, ensure_ascii=False, indent=1), encoding="utf-8")
    return ket_qua
