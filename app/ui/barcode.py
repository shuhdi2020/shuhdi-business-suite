# -*- coding: utf-8 -*-
"""طباعة ملصقات الباركود — ترميز Code 39 خالص (بلا مكتبات خارجية)،
يُرسم على صورة ويُضمَّن في HTML للطباعة عبر print_html القائم.
مثل طباعة الباركود بالزر الأيمن في نظام دلفي للتجارة."""
import base64

# كل حرف = 9 عناصر (عمود/فراغ بالتناوب)، 1 تعني عريض و0 تعني ضيق.
_CODE39 = {
    "0": "000110100", "1": "100100001", "2": "001100001", "3": "101100000",
    "4": "000110001", "5": "100110000", "6": "001110000", "7": "000100101",
    "8": "100100100", "9": "001100100",
    "A": "100001001", "B": "001001001", "C": "101001000", "D": "000011001",
    "E": "100011000", "F": "001011000", "G": "000001101", "H": "100001100",
    "I": "001001100", "J": "000011100", "K": "100000011", "L": "001000011",
    "M": "101000010", "N": "000010011", "O": "100010010", "P": "001010010",
    "Q": "000000111", "R": "100000110", "S": "001000110", "T": "000010110",
    "U": "110000001", "V": "011000001", "W": "111000000", "X": "010010001",
    "Y": "110010000", "Z": "011010000",
    "-": "010000101", ".": "110000100", " ": "011000100",
    "$": "010101000", "/": "010100010", "+": "010001010", "%": "000101010",
    "*": "010010100",
}


def barcode_png_base64(code, height=56, narrow=2, wide=6):
    """صورة الباركود (Code 39 مع * بداية/نهاية) كسلسلة base64 لصيغة PNG."""
    from PySide6.QtGui import QImage, QPainter, QColor
    from PySide6.QtCore import QBuffer, QIODevice
    text = f"*{code.strip().upper()}*"
    for ch in text:
        if ch not in _CODE39:
            raise ValueError(f"الحرف غير مدعوم في الباركود: {ch}")
    # حساب العرض: مجموع الوحدات × عرض الوحدة + فاصل ضيق بين الحروف.
    units = 0
    for ch in text:
        units += sum(3 if b == "1" else 1 for b in _CODE39[ch]) + 1
    width = units * narrow + 20
    img = QImage(width, height, QImage.Format_RGB32)
    img.fill(QColor("white"))
    p = QPainter(img)
    p.setPen(QColor("black"))
    x = 10
    for ch in text:
        pattern = _CODE39[ch]
        for i, b in enumerate(pattern):
            w = wide if b == "1" else narrow
            if i % 2 == 0:  # عمود (بار) في المواضع الزوجية
                p.fillRect(x, 0, w, height, QColor("black"))
            x += w
        x += narrow  # فاصل بين الحروف
    p.end()
    buf = QBuffer()
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return base64.b64encode(bytes(buf.data())).decode("ascii")


def barcode_label_html(name, code, price_text=""):
    """ملصق باركود واحد: الاسم + صورة الباركود + الرقم + السعر."""
    img = barcode_png_base64(code)
    return f"""<div style="text-align:center;font-family:sans-serif">
      <div style="font-size:14px;font-weight:bold">{name}</div>
      <img src="data:image/png;base64,{img}" style="margin:4px 0"/>
      <div style="font-size:13px;letter-spacing:2px">{code}</div>
      <div style="font-size:13px">{price_text}</div>
    </div>"""
