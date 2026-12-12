"""Mở bài gốc và lấy phần chữ của bài (RSS chỉ có đoạn tóm tắt ngắn)."""
from html.parser import HTMLParser

from .lay_tin import tai

BO_QUA = {"script", "style", "nav", "footer", "header", "aside", "figure", "figcaption",
          "form", "noscript", "button", "svg"}
DOAN = {"p", "h2", "h3", "li"}
DAI_TOI_DA = 30000  # bài dài hơn mức này là bất thường; sẽ báo ra màn hình khi cắt


class _LayChu(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.bo_qua = 0
        self.trong = {"article": 0, "main": 0}
        self.the_doan = None
        self.chu = []
        self.doan = []  # (trong <article>, trong <main>, nội dung)

    def handle_starttag(self, the, _):
        if the in BO_QUA:
            self.bo_qua += 1
        elif the in self.trong:
            self.trong[the] += 1
        elif the in DOAN and not self.bo_qua and self.the_doan is None:
            self.the_doan, self.chu = the, []

    def handle_endtag(self, the):
        if the in BO_QUA:
            self.bo_qua = max(self.bo_qua - 1, 0)
        elif the in self.trong:
            self.trong[the] = max(self.trong[the] - 1, 0)
        elif the == self.the_doan:
            noi_dung = " ".join("".join(self.chu).split())
            if noi_dung:
                self.doan.append((self.trong["article"] > 0, self.trong["main"] > 0, noi_dung))
            self.the_doan = None

    def handle_data(self, du_lieu):
        if self.the_doan and not self.bo_qua:
            self.chu.append(du_lieu)


def lay_chu(html):
    may = _LayChu()
    may.feed(html)
    # Ưu tiên phần <article> (ít lẫn mục "bài liên quan" nhất), rồi <main>, cuối cùng là cả trang.
    doan = [d for _, _, d in may.doan]
    for vi_tri in (1, 0):
        rieng = [d[2] for d in may.doan if d[vi_tri]]
        if sum(map(len, rieng)) > 500:
            doan = rieng
    # Bỏ các dòng vụn (nhãn, nút, chú thích) nhưng giữ câu ngắn có dấu chấm.
    doan = [d for d in doan if len(d) >= 40 or d.endswith((".", "”", '"'))]
    return "\n\n".join(doan)


def doc_bai(link):
    """Trả về (nội dung, lỗi). Lỗi thì nội dung rỗng và tool dùng đoạn tóm tắt thay thế."""
    try:
        chu = lay_chu(tai(link))
    except Exception as loi:  # mạng, mã hóa, trang chặn: không làm hỏng cả bản tin
        return "", "%s: %s" % (type(loi).__name__, loi)
    if len(chu) < 300:
        return "", "không lấy được nội dung bài"
    if len(chu) > DAI_TOI_DA:
        print("  ! Bài dài %d ký tự, chỉ dùng %d ký tự đầu: %s" % (len(chu), DAI_TOI_DA, link))
        chu = chu[:DAI_TOI_DA]
    return chu, None
