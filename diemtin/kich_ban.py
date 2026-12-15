"""Nhờ mô hình (qua Milky API hoặc OpenAI API) chọn tin và viết hai kịch bản đọc (bản dọc 3 phút, bản ngang 5 phút)."""
import json
import os
import re

import openai

from . import cau_hinh as ch


def so_tieng(chu):
    return len(chu.split())


def muc_tieu(loai):
    return int(ch.BAN[loai]["giay"] * ch.TOC_DO_DOC)


def hoi(he_thong, tin_nhan, luoc_do, co_gang=None):
    """Gọi mô hình, trả về (dữ liệu JSON theo lược đồ, nguyên văn trả lời để nối hội thoại)."""
    tham_so = {}
    if co_gang:
        tham_so["reasoning_effort"] = co_gang
    yeu_cau = dict(
        messages=[{"role": "system", "content": he_thong}] + tin_nhan,
        # strict: câu trả lời luôn là JSON đúng lược đồ.
        response_format={"type": "json_schema",
                         "json_schema": {"name": "ket_qua", "strict": True, "schema": luoc_do}},
        **tham_so
    )
    if ch.dung_milky():
        # Milky tự đổi nhà cung cấp khi lỗi; thời gian chờ 310 giây theo hướng dẫn của Milky.
        khach = openai.OpenAI(base_url=ch.milky_dia_chi(), api_key=os.environ["MILKY_API_KEY"],
                              timeout=310, max_retries=2)
        try:
            tra_loi = khach.chat.completions.create(model=ch.model(), **yeu_cau)
        except openai.APIError as loi:
            if not os.environ.get("OPENAI_API_KEY"):
                raise
            print("  ! Milky API lỗi (%s: %s), gọi thẳng OpenAI thay." % (
                type(loi).__name__, str(loi)[:200]), flush=True)
            tra_loi = openai.OpenAI().chat.completions.create(
                model=os.environ.get("OPENAI_MODEL") or ch.MODEL_MAC_DINH, **yeu_cau)
    else:
        tra_loi = openai.OpenAI().chat.completions.create(model=ch.model(), **yeu_cau)
    lua_chon = tra_loi.choices[0]
    if getattr(lua_chon.message, "refusal", None):
        raise RuntimeError("Mô hình từ chối yêu cầu này: " + lua_chon.message.refusal)
    if lua_chon.finish_reason == "length":
        raise RuntimeError("Câu trả lời bị cắt vì quá dài.")
    chu = (lua_chon.message.content or "").strip()
    if not chu:
        raise RuntimeError("Mô hình trả về câu trả lời rỗng.")
    # Có mô hình bọc JSON trong hàng rào ```json … ```; gỡ ra trước khi đọc.
    chu = re.sub(r"^```(?:json)?\s*|\s*```$", "", chu)
    return json.loads(chu), chu


def chuan_hashtag(ds):
    """Hashtag nào cũng viết liền và có dấu # ở đầu: có mô hình trả về thiếu dấu # hoặc để khoảng trắng."""
    ket_qua = []
    for h in ds:
        for tu in re.split(r"[,;]|\s+(?=#)", h):  # một mục có thể chứa nhiều hashtag
            tu = re.sub(r"[\s#]+", "", tu)
            if tu and "#" + tu not in ket_qua:
                ket_qua.append("#" + tu)
    return ket_qua


# ---------- Bước 1: chọn tin ----------

HE_THONG_CHON = """Bạn là biên tập viên của một kênh video điểm tin tiếng Việt, khán giả là người Việt \
trong và ngoài nước. Việc của bạn ở bước này là chọn tin cho một bản tin từ danh sách bài báo được đưa.

Cách chọn:
- Gộp các bài cùng nói về một sự kiện thành một tin. Tin được nhiều báo cùng đưa thường quan trọng hơn.
- Ưu tiên tin thời sự có ảnh hưởng rộng: Việt Nam, quan hệ quốc tế, kinh tế, đời sống người Việt. \
Bỏ qua bài quảng cáo, chuyên mục giải trí nhẹ, thông báo cộng đồng, trừ khi không còn gì khác.
- Mỗi bài ghi rõ "đầy đủ" (tool đọc được toàn văn) hoặc "chỉ tóm tắt" (chỉ có vài câu). Tin chỉ có tóm tắt \
vẫn chọn được nhưng sẽ chỉ kể được ngắn, nên một bản tin cần đủ tin "đầy đủ" để có nội dung.
- Bài ghi "đã dùng" là bài đã lên một bản tin trước. Chỉ chọn lại khi thiếu tin mới, và chỉ khi sự kiện \
đủ lớn để kể lại theo góc khác.
- Chọn 6 đến 8 tin, xếp tin quan trọng nhất trước. Nếu danh sách không đủ tin đáng đưa thì chọn ít hơn; \
đừng chọn cho đủ số."""

LUOC_DO_CHON = {
    "type": "object",
    "properties": {
        "tin": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "ten": {"type": "string", "description": "Tên ngắn của sự kiện"},
                    "bai": {"type": "array", "items": {"type": "integer"},
                            "description": "Số thứ tự các bài trong danh sách nói về sự kiện này"},
                    "ly_do": {"type": "string", "description": "Một câu: vì sao chọn"},
                },
                "required": ["ten", "bai", "ly_do"],
                "additionalProperties": False,
            },
        },
    },
    "required": ["tin"],
    "additionalProperties": False,
}


def chon_tin(ung_vien, tong_hop=False, boi_canh=""):
    dong = []
    for i, m in enumerate(ung_vien):
        co_bai = m.get("noi_dung") or m.get("doc_trang", m["source"] not in ch.NGUON_CHI_CO_TOM_TAT)
        loai = "đầy đủ" if co_bai else "chỉ tóm tắt"
        dung = ", đã dùng" if m.get("da_dung") else ""
        dong.append("[%d] %s | %s | %s%s\n%s\n%s" % (
            i, ch.TEN_NGUON[m["source"]], m["luc"].astimezone(ch.GIO_VN).strftime("%d/%m %H:%M"),
            loai, dung, m["title"], m.get("summary") or ""))
    de_bai = (boi_canh + "\n\n" if boi_canh else "") + "Danh sách bài (giờ Việt Nam):\n\n" + "\n\n".join(dong)
    if tong_hop:
        de_bai += "\n\nĐây là bản tổng hợp cuối ngày: chọn những tin nổi bật nhất của cả ngày."
    ket_qua, _ = hoi(HE_THONG_CHON, [{"role": "user", "content": de_bai}], LUOC_DO_CHON)
    tin = []
    for t in ket_qua["tin"]:
        bai = [ung_vien[i] for i in dict.fromkeys(t["bai"]) if 0 <= i < len(ung_vien)]
        if bai:
            tin.append({"ten": t["ten"], "ly_do": t["ly_do"], "bai": bai[:ch.SO_BAI_MOI_TIN]})
    return tin


# ---------- Bước 2: viết kịch bản ----------

HE_THONG_VIET = """Bạn viết lời đọc cho video điểm tin tiếng Việt. Lời bạn viết sẽ được máy chuyển thành \
giọng đọc và hiện thành phụ đề, nên người xem chỉ nghe và đọc lướt, không xem lại được.

Từ bộ tin được đưa, bạn viết các kịch bản sau, mỗi kịch bản viết riêng:
{cac_ban}
"Tiếng" là âm tiết, đếm theo khoảng trắng. Độ dài tính cả mở đầu và lời kết.

Về nội dung:
- Chỉ dùng thông tin có trong tư liệu được đưa. Người xem tin vào kênh, nên một chi tiết bịa ra hay \
suy đoán là lỗi nặng nhất. Tin chỉ có đoạn tóm tắt thì kể trong một hai câu, không thêm chi tiết.
- Tư liệu được lấy tự động từ trang báo nên có thể lẫn vài dòng không thuộc bài, như lời mời đăng ký \
nhận thư, chú thích ảnh, tiêu đề các bài khác ở cuối. Bỏ qua những dòng đó.
- Nói rõ nguồn trong lời đọc khi đưa thông tin chính ("theo BBC", "Luật Khoa cho biết"). Giữ giọng trung lập; \
ý kiến, cáo buộc phải gắn với người nói.
- Nếu tư liệu không đủ để đạt độ dài mà không bịa hay lặp ý, hãy viết ngắn hơn và đặt thieu_tu_lieu là true.

Về lời văn:
- Văn nói, câu ngắn, mỗi câu một ý. Tránh ngoặc đơn, gạch đầu dòng, ký hiệu, chữ viết tắt khó đọc.
- Con số giữ dạng chữ số vì lời đọc cũng hiện thành phụ đề ("5 người", "F-16", "ngày 3 tháng 12"). \
Đơn vị và ký hiệu thì viết thành chữ để máy đọc đúng ("12 phần trăm", "3 tỷ đô la"). Tên nước ngoài giữ nguyên.
- Viết số theo kiểu Việt Nam: dấu chấm ngăn hàng nghìn, dấu phẩy cho phần thập phân ("40.826 phiếu", \
"29,06 phần trăm"), kể cả khi tư liệu là tiếng Anh viết ngược lại.
- Đừng nói giờ phát sóng cụ thể, vì video có thể được đăng muộn hơn; nói ngày là đủ.
- Mở đầu là một hai câu chào và nêu tin chính. Giữa các tin có câu chuyển ngắn nằm ngay trong lời đọc. \
Lời kết ngắn, mời theo dõi kênh.

Mỗi tin còn cần: tiêu đề hiện trên màn hình (tối đa 8 tiếng) và 3 đến 5 cụm từ tiếng Anh để tìm ảnh, \
video minh họa trên kho ảnh miễn phí (mô tả cảnh cụ thể nhìn thấy được, ví dụ "Hanoi street traffic smog")."""

MO_TA_BAN = {
    "doc": '- "doc": video dọc cho Reels, khoảng {tieng} tiếng (khoảng 3 phút), gồm {tin} tin quan trọng '
           'nhất. Vào thẳng tin, câu ngắn, nhịp nhanh.',
    "ngang": '- "ngang": video ngang cho YouTube, khoảng {tieng} tiếng (khoảng 5 phút), gồm {tin} tin. '
             'Kể kỹ hơn: bối cảnh, con số, phát biểu của các bên. Không phải bản dọc kéo dài.',
}

_BAN = {
    "type": "object",
    "properties": {
        "tieu_de_video": {"type": "string", "description": "Tiêu đề khi đăng video"},
        "mo_dau": {"type": "string"},
        "cac_tin": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "so_tin": {"type": "integer", "description": "Số của tin trong tư liệu"},
                    "tieu_de": {"type": "string"},
                    "loi_doc": {"type": "string"},
                    "tu_khoa_hinh": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["so_tin", "tieu_de", "loi_doc", "tu_khoa_hinh"],
                "additionalProperties": False,
            },
        },
        "ket": {"type": "string"},
        "mo_ta": {"type": "string", "description": "Đoạn mô tả ngắn khi đăng video"},
        "hashtag": {"type": "array", "items": {"type": "string"},
                    "description": "Mỗi hashtag viết liền, bắt đầu bằng dấu #, ví dụ #tinnhanh"},
        "thieu_tu_lieu": {"type": "boolean"},
    },
    "required": ["tieu_de_video", "mo_dau", "cac_tin", "ket", "mo_ta", "hashtag", "thieu_tu_lieu"],
    "additionalProperties": False,
}
LUOC_DO_VIET = {
    "type": "object",
    "properties": {"doc": _BAN, "ngang": _BAN},
    "required": ["doc", "ngang"],
    "additionalProperties": False,
}


def loi_doc_day_du(ban):
    return "\n\n".join([ban["mo_dau"]] + [t["loi_doc"] for t in ban["cac_tin"]] + [ban["ket"]])


def lech(ban, loai):
    """Tỉ lệ lệch so với độ dài mục tiêu (âm: ngắn hơn, dương: dài hơn)."""
    return so_tieng(loi_doc_day_du(ban)) / float(muc_tieu(loai)) - 1


def viet_kich_ban(tin, ngay_gio, cac_loai=("doc", "ngang"), boi_canh=""):
    phan = []
    for i, t in enumerate(tin):
        bai = []
        for m in t["bai"]:
            than = m.get("noi_dung") or ("(Chỉ có đoạn tóm tắt)\n" + (m.get("summary") or ""))
            bai.append("Nguồn: %s\nTiêu đề: %s\n%s" % (ch.TEN_NGUON[m["source"]], m["title"], than))
        phan.append("===== TIN %d: %s =====\n%s" % (i, t["ten"], "\n\n---\n\n".join(bai)))
    de_bai = "%s%s\n\nTư liệu:\n\n%s" % (
        boi_canh + "\n\n" if boi_canh else "", ngay_gio, "\n\n".join(phan))
    he_thong = HE_THONG_VIET.format(cac_ban="\n".join(
        MO_TA_BAN[loai].format(tieng=muc_tieu(loai), tin=ch.BAN[loai]["so_tin"]) for loai in cac_loai))
    luoc_do = {"type": "object", "properties": {loai: _BAN for loai in cac_loai},
               "required": list(cac_loai), "additionalProperties": False}
    hoi_thoai = [{"role": "user", "content": de_bai}]
    kich_ban, tra_loi = hoi(he_thong, hoi_thoai, luoc_do, co_gang="high")

    # Mô hình khó đếm chính xác độ dài; nếu lệch nhiều thì báo con số thật và nhờ sửa một lần.
    can_sua = []
    for loai in cac_loai:
        do_lech = lech(kich_ban[loai], loai)
        qua_dai = do_lech > ch.SAI_SO_DO_DAI
        qua_ngan = do_lech < -ch.SAI_SO_DO_DAI and not kich_ban[loai]["thieu_tu_lieu"]
        if qua_dai or qua_ngan:
            can_sua.append('Bản "%s" hiện dài %d tiếng, mục tiêu là %d tiếng.' % (
                loai, so_tieng(loi_doc_day_du(kich_ban[loai])), muc_tieu(loai)))
    if can_sua:
        hoi_thoai += [
            {"role": "assistant", "content": tra_loi},
            {"role": "user", "content": " ".join(can_sua) + " Hãy sửa cho gần mục tiêu hơn và trả lại "
             "đủ mọi bản. Bản nào đã đạt thì giữ nguyên."},
        ]
        kich_ban, _ = hoi(he_thong, hoi_thoai, luoc_do, co_gang="high")
    for loai in cac_loai:
        kich_ban[loai]["hashtag"] = chuan_hashtag(kich_ban[loai]["hashtag"])
    return kich_ban
