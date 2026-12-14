# -*- coding: utf-8 -*-
"""
MODULE HỖ TRỢ QUẢN LÝ PHƯƠNG TIỆN, NHẬP EXCEL & XUẤT MÃ QR THEO TỪNG LỚP
Trường THPT số 2 Bảo Yên - Tỉnh Lào Cai
"""
import os
import io
import re
import base64
import zipfile
import unicodedata
from datetime import datetime
import pandas as pd

try:
    import qrcode
    from PIL import Image, ImageDraw, ImageFont
    HAS_QR_PIL = True
except Exception:
    HAS_QR_PIL = False

try:
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    HAS_OPENPYXL = True
except Exception:
    HAS_OPENPYXL = False

_QR_CACHE = {}

COT_CHUAN_XE = [
    "Mã xe", "Họ và tên", "Lớp", "SĐT Học sinh", "Loại xe", "Biển số xe",
    "Màu xe", "Nơi gửi xe", "GVCN", "SĐT GVCN", "Họ tên Phụ huynh",
    "SĐT Phụ huynh", "Địa chỉ", "Tình trạng", "Số lần vi phạm", "Ghi chú"
]

DS_LOP_21 = [
    "10A1", "10A2", "10A3", "10A4", "10A5", "10A6", "10A7",
    "11A1", "11A2", "11A3", "11A4", "11A5", "11A6", "11A7",
    "12A1", "12A2", "12A3", "12A4", "12A5", "12A6", "12A7"
]


def bo_dau_slug(text):
    """Chuyển chuỗi tiếng Việt sang tên file an toàn không dấu"""
    raw = str(text or "").replace("Đ", "D").replace("đ", "d")
    s = unicodedata.normalize("NFKD", raw).encode("ascii", "ignore").decode("ascii")
    s = re.sub(r"[^A-Za-z0-9_-]+", "_", s).strip("_")
    return s[:45] if s else "xe"


def dinh_dang_sdt(s):
    """Chuẩn hóa SĐT 10 chữ số bắt đầu bằng 0"""
    if s is None or (isinstance(s, float) and pd.isna(s)):
        return ""
    s_str = str(s).replace(".0", "").strip()
    if not s_str or s_str.lower() in ["nan", "none", "chưa cập nhật"]:
        return ""
    clean = re.sub(r"[^0-9]", "", s_str)
    if len(clean) == 9 and not clean.startswith("0"):
        clean = "0" + clean
    elif len(clean) == 11 and clean.startswith("84"):
        clean = "0" + clean[2:]
    return clean


def tao_noi_dung_qr_xe(r):
    """Tạo chuỗi văn bản mã hóa chuẩn trong mã QR phương tiện THPT số 2 Bảo Yên"""
    ma_xe = str(r.get("Mã xe", "")).strip()
    bien_so = str(r.get("Biển số xe", "")).strip() or "Chưa đăng ký"
    ten_hs = str(r.get("Họ và tên", "")).strip()
    lop = str(r.get("Lớp", "")).replace("\n", " / ").strip()
    sdt_hs = dinh_dang_sdt(r.get("SĐT Học sinh", "")) or "Chưa có"
    loai_xe = str(r.get("Loại xe", "")).strip() or "Xe học sinh"
    mau_xe = str(r.get("Màu xe", "")).strip()
    loai_mau = f"{loai_xe} - {mau_xe}" if mau_xe and mau_xe.lower() not in ["nan", "không rõ"] else loai_xe
    noi_de = str(r.get("Nơi gửi xe", r.get("Nơi để xe", ""))).replace("\n", " ").strip() or "Trong trường"
    ten_ph = str(r.get("Họ tên Phụ huynh", "")).strip() or "Phụ huynh"
    sdt_ph = dinh_dang_sdt(r.get("SĐT Phụ huynh", ""))
    ph_str = f"PH: {ten_ph} ({sdt_ph})" if sdt_ph else f"PH: {ten_ph}"

    return (
        f"THPT SỐ 2 BẢO YÊN\n"
        f"Mã xe: {ma_xe} - Biển: {bien_so}\n"
        f"HS: {ten_hs} - {lop}\n"
        f"SĐT: {sdt_hs}\n"
        f"Loại/Màu xe: {loai_mau}\n"
        f"Nơi để xe: {noi_de}\n"
        f"{ph_str}"
    )


def tao_anh_qr_bytes(text_data, box_size=6):
    """Tạo dữ liệu bytes PNG của mã QR"""
    if HAS_QR_PIL:
        qr = qrcode.QRCode(
            version=None,
            error_correction=qrcode.constants.ERROR_CORRECT_M,
            box_size=box_size,
            border=2,
        )
        qr.add_data(text_data)
        qr.make(fit=True)
        img = qr.make_image(fill_color="black", back_color="white")
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        return buf.getvalue()
    return b""


def tao_anh_qr_base64(text_data):
    """Tạo data URI base64 của ảnh QR (có bộ nhớ đệm)"""
    if text_data in _QR_CACHE:
        return _QR_CACHE[text_data]
    raw = tao_anh_qr_bytes(text_data, box_size=5)
    if raw:
        b64 = base64.b64encode(raw).decode("utf-8")
        res = f"data:image/png;base64,{b64}"
        _QR_CACHE[text_data] = res
        return res
    import urllib.parse
    res = f"https://api.qrserver.com/v1/create-qr-code/?size=240x240&data={urllib.parse.quote(text_data)}"
    _QR_CACHE[text_data] = res
    return res


def tao_anh_tem_qr_png(r):
    """
    Tạo ảnh PNG tem QR hoàn chỉnh (gồm mã QR + tiêu đề trường + Mã xe/Lớp + Biển số + Tên HS)
    để gửi Zalo GVCN hoặc in lẻ cực kỳ rõ nét.
    """
    txt_qr = tao_noi_dung_qr_xe(r)
    qr_bytes = tao_anh_qr_bytes(txt_qr, box_size=7)
    if not (HAS_QR_PIL and qr_bytes):
        return qr_bytes

    try:
        qr_img = Image.open(io.BytesIO(qr_bytes)).convert("RGB")
        qr_w, qr_h = qr_img.size
        qr_target = 260
        qr_img = qr_img.resize((qr_target, qr_target), Image.NEAREST)

        card_w = qr_target + 60
        card_h = qr_target + 145
        card = Image.new("RGB", (card_w, card_h), "white")
        draw = ImageDraw.Draw(card)

        # Khung viền xanh ngọc đậm
        draw.rectangle([4, 4, card_w - 5, card_h - 5], outline="#0D5C75", width=3)
        draw.rectangle([4, 4, card_w - 5, 44], fill="#0D5C75")

        # Tải font hỗ trợ tiếng Việt trên Windows/Linux nếu có
        font_bold_16 = font_bold_14 = font_reg_13 = ImageFont.load_default()
        for fpath in [
            r"C:\Windows\Fonts\arialbd.ttf",
            r"C:\Windows\Fonts\tahomabd.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        ]:
            if os.path.exists(fpath):
                font_bold_16 = ImageFont.truetype(fpath, 16)
                font_bold_14 = ImageFont.truetype(fpath, 14)
                break
        for fpath in [
            r"C:\Windows\Fonts\arial.ttf",
            r"C:\Windows\Fonts\tahoma.ttf",
            "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        ]:
            if os.path.exists(fpath):
                font_reg_13 = ImageFont.truetype(fpath, 13)
                break

        ma_xe = str(r.get("Mã xe", "")).strip()
        lop = str(r.get("Lớp", "")).replace("\n", "/").strip()
        ten_hs = str(r.get("Họ và tên", "")).strip()[:32]
        bien_so = str(r.get("Biển số xe", "")).strip() or "Chưa đăng ký"

        draw.text((card_w // 2, 24), "THPT SỐ 2 BẢO YÊN", fill="white", font=font_bold_16, anchor="mm")
        card.paste(qr_img, (30, 52))

        y0 = 52 + qr_target + 12
        draw.text((card_w // 2, y0), f"{ma_xe}  •  Lớp {lop}", fill="#0D5C75", font=font_bold_16, anchor="mm")
        draw.text((card_w // 2, y0 + 24), f"Biển số: {bien_so}", fill="#B45309", font=font_bold_14, anchor="mm")
        draw.text((card_w // 2, y0 + 48), ten_hs, fill="#0F172A", font=font_reg_13, anchor="mm")
        draw.text((card_w // 2, y0 + 70), "Quét mã QR để tra cứu phương tiện", fill="#64748B", font=font_reg_13, anchor="mm")

        out = io.BytesIO()
        card.save(out, format="PNG")
        return out.getvalue()
    except Exception:
        return qr_bytes


def tao_zip_anh_qr_theo_lop(df_in):
    """Đóng gói toàn bộ ảnh tem PNG mã QR trong df_in thành file .ZIP"""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for _, r in df_in.iterrows():
            ma_xe = bo_dau_slug(r.get("Mã xe", "XE"))
            lop = bo_dau_slug(str(r.get("Lớp", "")).split("\n")[0])
            ten = bo_dau_slug(r.get("Họ và tên", "HS"))
            fname = f"{lop}/{ma_xe}_{lop}_{ten}.png" if lop else f"{ma_xe}_{ten}.png"
            png_bytes = tao_anh_tem_qr_png(r)
            if png_bytes:
                zf.writestr(fname, png_bytes)
    buf.seek(0)
    return buf.getvalue()


def tao_html_in_tem_qr(df_in, tieu_de_pham_vi):
    """Tạo file HTML chuẩn khổ giấy A4 in decal tem dán xe hàng loạt (2 cột, viền cắt nét đứt)"""
    html_items = []
    for _, r in df_in.iterrows():
        txt_qr = tao_noi_dung_qr_xe(r)
        img_qr = tao_anh_qr_base64(txt_qr)
        sdt_hs = dinh_dang_sdt(r.get("SĐT Học sinh", "")) or "Chưa có"
        sdt_ph = dinh_dang_sdt(r.get("SĐT Phụ huynh", "")) or "Chưa có"
        ten_ph = str(r.get("Họ tên Phụ huynh", "")).strip() or "Phụ huynh"
        noi_de = str(r.get("Nơi gửi xe", "")).replace("\n", " ").strip() or "Trong trường"
        lop_hien = str(r.get("Lớp", "")).replace("\n", " / ").strip()
        mau_xe = str(r.get("Màu xe", "")).strip() or "Theo thực tế"
        bien_so = str(r.get("Biển số xe", "")).strip() or "Chưa đăng ký"

        html_items.append(f"""
        <div class="sticker">
            <div class="sticker-header">
                <div class="school-name">TRƯỜNG THPT SỐ 2 BẢO YÊN</div>
                <div class="sticker-code">{r.get('Mã xe', '')} • {lop_hien}</div>
            </div>
            <div class="sticker-body">
                <div class="qr-col">
                    <img class="qr-img" src="{img_qr}" alt="QR">
                </div>
                <div class="info-col">
                    <div class="plate-number">{bien_so}</div>
                    <div class="info-line">👤 <b>HS:</b> {r.get('Họ và tên', '')}</div>
                    <div class="info-line">📱 <b>SĐT HS:</b> {sdt_hs}</div>
                    <div class="info-line">🛵 <b>Loại:</b> {r.get('Loại xe', '')} ({mau_xe})</div>
                    <div class="info-line">📍 <b>Nơi gửi:</b> {noi_de}</div>
                    <div class="info-line">👨‍👩‍👧 <b>PH:</b> {ten_ph} ({sdt_ph})</div>
                </div>
            </div>
            <div class="sticker-footer">
                Tem quản lý phương tiện học sinh • Quét mã QR bằng Zalo / Camera • Năm học 2026 - 2027
            </div>
        </div>
        """)

    all_stickers = "\n".join(html_items)
    ngay_in = datetime.now().strftime("%d/%m/%Y %H:%M")

    return f"""<!DOCTYPE html>
<html lang="vi">
<head>
<meta charset="utf-8">
<title>Tem Mã QR Xe - {tieu_de_pham_vi} - THPT Số 2 Bảo Yên</title>
<style>
    @page {{ size: A4 portrait; margin: 8mm; }}
    * {{ box-sizing: border-box; -webkit-print-color-adjust: exact !important; print-color-adjust: exact !important; }}
    body {{ font-family: 'Segoe UI', Tahoma, Arial, sans-serif; margin: 0; padding: 12px; background: #F1F5F9; }}
    .no-print {{
        background: linear-gradient(135deg, #0D5C75, #087B82);
        color: white; padding: 14px 22px; margin-bottom: 18px; border-radius: 10px;
        display: flex; justify-content: space-between; align-items: center; gap: 12px; flex-wrap: wrap;
        box-shadow: 0 4px 12px rgba(13,92,117,0.2);
    }}
    .btn-print {{
        background: #F59E0B; color: #111827; font-weight: 800; border: none;
        padding: 10px 22px; border-radius: 8px; cursor: pointer; font-size: 14px;
    }}
    .btn-print:hover {{ background: #D97706; color: white; }}
    .grid-container {{ display: grid; grid-template-columns: repeat(2, 1fr); gap: 6mm; }}
    .sticker {{
        border: 2px dashed #0D5C75; background: white; border-radius: 8px;
        padding: 8px 10px; page-break-inside: avoid; break-inside: avoid;
        display: flex; flex-direction: column; justify-content: space-between; min-height: 50mm;
    }}
    .sticker-header {{
        border-bottom: 1.5px solid #0D5C75; padding-bottom: 4px; margin-bottom: 6px;
        display: flex; justify-content: space-between; align-items: center;
    }}
    .school-name {{ font-weight: 800; font-size: 11px; color: #0D5C75; letter-spacing: 0.3px; }}
    .sticker-code {{
        background: #0D5C75; color: white; font-weight: 800; font-size: 10.5px;
        padding: 2px 7px; border-radius: 4px;
    }}
    .sticker-body {{ display: flex; gap: 10px; align-items: center; flex: 1; }}
    .qr-col {{ width: 92px; flex-shrink: 0; text-align: center; }}
    .qr-img {{ width: 90px; height: 90px; display: block; border: 1px solid #E2E8F0; border-radius: 4px; }}
    .info-col {{ flex: 1; min-width: 0; }}
    .plate-number {{
        font-size: 13px; font-weight: 900; color: #92400E; background: #FEF3C7;
        display: inline-block; padding: 1px 7px; border-radius: 4px; margin-bottom: 4px;
    }}
    .info-line {{ font-size: 10.5px; color: #1E293B; line-height: 1.38; word-break: break-word; }}
    .sticker-footer {{
        border-top: 1px dotted #CBD5E1; margin-top: 6px; padding-top: 3px;
        font-size: 9px; color: #64748B; text-align: center;
    }}
    @media print {{
        body {{ background: white; padding: 0; }}
        .no-print {{ display: none !important; }}
    }}
</style>
</head>
<body>
    <div class="no-print">
        <div>
            <h2 style="margin:0; font-size:17px;">🖨️ MẪU IN TEM MÃ QR XE HỌC SINH — {tieu_de_pham_vi}</h2>
            <div style="font-size:12.5px; opacity:0.9; margin-top:3px;">
                Tổng số: <b>{len(df_in)} tem QR</b> · Khổ giấy A4 (2 tem/hàng, in trên giấy decal dán xe) · Xuất lúc {ngay_in}
            </div>
        </div>
        <button class="btn-print" onclick="window.print()">🖨️ IN NGAY / LƯU PDF (CTRL+P)</button>
    </div>
    <div class="grid-container">
        {all_stickers}
    </div>
</body>
</html>"""


def tao_file_excel_mau_xe():
    """Tạo file Excel (.xlsx) biểu mẫu chuẩn định dạng đẹp để nhập danh sách xe"""
    df_mau = pd.DataFrame([
        {
            "Họ và tên": "Nguyễn Văn An",
            "Lớp": "10A1",
            "SĐT Học sinh": "0971123456",
            "Loại xe": "Xe đạp điện",
            "Biển số xe": "24MD1-123.45",
            "Màu xe": "Đen",
            "Nơi gửi xe": "Trong trường",
            "Họ tên Phụ huynh": "Nguyễn Văn Bình",
            "SĐT Phụ huynh": "0988654321",
            "Địa chỉ": "Tân An, Bảo Hà, Lào Cai",
            "Ghi chú": ""
        },
        {
            "Họ và tên": "Hoàng Thị Hoa",
            "Lớp": "10A1",
            "SĐT Học sinh": "0356987654",
            "Loại xe": "Xe máy điện",
            "Biển số xe": "Chưa đăng ký",
            "Màu xe": "Xanh than",
            "Nơi gửi xe": "Trong trường",
            "Họ tên Phụ huynh": "Hoàng Văn Minh",
            "SĐT Phụ huynh": "0912345678",
            "Địa chỉ": "Khe Bàn, Bảo Hà, Lào Cai",
            "Ghi chú": "Xe mới mua"
        }
    ])
    return xuat_df_ra_excel_bytes(df_mau, sheet_name="Mau_Nhap_Xe")


def xuat_df_ra_excel_bytes(df, sheet_name="Danh_Sach_Xe"):
    """Xuất DataFrame ra file Excel (.xlsx) có định dạng tiêu đề chuẩn đẹp"""
    buf = io.BytesIO()
    if HAS_OPENPYXL:
        with pd.ExcelWriter(buf, engine="openpyxl") as writer:
            df.to_excel(writer, index=False, sheet_name=sheet_name[:31])
            ws = writer.sheets[sheet_name[:31]]
            header_fill = PatternFill(start_color="0D5C75", end_color="0D5C75", fill_type="solid")
            header_font = Font(name="Arial", size=11, bold=True, color="FFFFFF")
            thin_side = Side(style="thin", color="CBD5E1")
            border = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)

            for col_idx, col_name in enumerate(df.columns, 1):
                cell = ws.cell(row=1, column=col_idx)
                cell.fill = header_fill
                cell.font = header_font
                cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
                cell.border = border
                max_len = max([len(str(col_name))] + [len(str(v)) for v in df[col_name].astype(str).head(50)])
                ws.column_dimensions[openpyxl.utils.get_column_letter(col_idx)].width = min(max(max_len + 4, 12), 36)

            for r_idx in range(2, len(df) + 2):
                for c_idx in range(1, len(df.columns) + 1):
                    c = ws.cell(row=r_idx, column=c_idx)
                    c.font = Font(name="Arial", size=10)
                    c.border = border
                    c.alignment = Alignment(vertical="center")
        buf.seek(0)
        return buf.getvalue()
    return df.to_csv(index=False, encoding="utf-8-sig").encode("utf-8-sig")


def sinh_ma_xe_tiep_theo(df_xe):
    """Tìm số thứ tự Mã xe lớn nhất hiện có và trả về số tiếp theo (int)"""
    max_num = 0
    if df_xe is not None and not df_xe.empty and "Mã xe" in df_xe.columns:
        for v in df_xe["Mã xe"].astype(str):
            m = re.search(r"(\d+)", v)
            if m:
                max_num = max(max_num, int(m.group(1)))
    return max_num + 1


def luu_dong_bo_xe(df_xe, BASE_DIR, dir_nam=None):
    """Lưu đồng bộ quan_ly_phuong_tien.csv tới thư mục gốc, năm học và cloud"""
    for c in COT_CHUAN_XE:
        if c not in df_xe.columns:
            df_xe[c] = "" if c != "Số lần vi phạm" else 0
    df_out = df_xe[COT_CHUAN_XE].copy()
    targets = [os.path.join(BASE_DIR, "quan_ly_phuong_tien.csv")]
    if dir_nam and os.path.exists(dir_nam) and os.path.abspath(dir_nam) != os.path.abspath(BASE_DIR):
        targets.append(os.path.join(dir_nam, "quan_ly_phuong_tien.csv"))
    cloud_dir = r"D:\phan_mem_ban_tru_cloud"
    if os.path.exists(cloud_dir) and os.path.abspath(cloud_dir) != os.path.abspath(BASE_DIR):
        targets.append(os.path.join(cloud_dir, "quan_ly_phuong_tien.csv"))
    for p in targets:
        try:
            df_out.to_csv(p, index=False, encoding="utf-8-sig")
        except Exception:
            pass


def loc_xe_theo_lop(df_xe, lop_list):
    """Lọc xe theo 1 hoặc nhiều lớp (hỗ trợ cả trường hợp xe đi chung nhiều lớp)"""
    if df_xe is None or df_xe.empty or not lop_list:
        return pd.DataFrame(columns=COT_CHUAN_XE)
    targets = [str(l).strip().upper() for l in lop_list if str(l).strip()]
    if not targets:
        return df_xe.copy()

    def _match_lop(val):
        raw = str(val or "").upper()
        tokens = [t.strip() for t in re.split(r"[\n/,;-]+", raw) if t.strip()]
        return any(t in targets for t in tokens) or (raw.strip() in targets)

    return df_xe[df_xe["Lớp"].apply(_match_lop)].copy()


def _tim_col_map(df_inp):
    """Tự động nhận diện cột tiêu đề tiếng Việt linh hoạt từ file Excel các lớp gửi lên"""
    cmap = {}
    for c in df_inp.columns:
        cl = str(c).strip().lower()
        if any(k in cl for k in ["sđt ph", "sdt ph", "số điện thoại ph", "đt phụ huynh", "đt ph", "sđt phụ huynh", "sđt bố", "sđt mẹ"]):
            cmap["sdt_ph"] = c
        elif any(k in cl for k in ["sđt gvcn", "sdt gvcn", "đt gvcn"]):
            cmap["sdt_gvcn"] = c
        elif any(k in cl for k in ["sđt hs", "sdt hs", "sđt học sinh", "đt hs", "số điện thoại"]):
            cmap.setdefault("sdt_hs", c)
        elif any(k in cl for k in ["họ tên phụ huynh", "tên phụ huynh", "tên cha", "tên mẹ", "phụ huynh", "người giám hộ"]):
            cmap["ten_ph"] = c
        elif "gvcn" in cl or "giáo viên chủ nhiệm" in cl:
            cmap["gvcn"] = c
        elif any(k in cl for k in ["họ và tên", "họ tên", "tên hs", "tên học sinh", "học sinh"]) and "phụ huynh" not in cl and "gvcn" not in cl:
            cmap["ten"] = c
        elif cl == "lớp" or "lớp" in cl or "chi đoàn" in cl:
            cmap["lop"] = c
        elif any(k in cl for k in ["loại phương tiện", "loại xe", "loại"]):
            cmap["loai_xe"] = c
        elif any(k in cl for k in ["hãng xe", "hãng sx", "model", "nhãn hiệu"]):
            cmap["hang_xe"] = c
        elif "màu" in cl:
            cmap["mau_xe"] = c
        elif any(k in cl for k in ["biển số", "biển"]):
            cmap["bien_so"] = c
        elif any(k in cl for k in ["nơi để", "nơi gửi", "gửi xe", "vị trí để"]):
            cmap["noi_gui"] = c
        elif "địa chỉ" in cl or "thường trú" in cl or "nơi ở" in cl or "thôn" in cl:
            cmap["dia_chi"] = c
        elif "ghi chú" in cl:
            cmap["ghi_chu"] = c
    return cmap


def doc_va_chuan_hoa_excel_xe(raw_sheets_dict, BASE_DIR, default_lop_fallback=""):
    """
    Đọc dictionary {sheet_name: DataFrame} và chuẩn hóa thành DataFrame xe chuẩn 16 cột,
    tự động làm giàu dữ liệu Phụ huynh / SĐT / Địa chỉ / GVCN từ cơ sở dữ liệu toàn trường.
    """
    dict_enrich_hs = {}
    f_hs_master = os.path.join(BASE_DIR, "danh_sach_hoc_sinh_toan_truong.csv")
    if os.path.exists(f_hs_master):
        try:
            df_hsm = pd.read_csv(f_hs_master, encoding="utf-8-sig", dtype=str).fillna("")
            for _, r_h in df_hsm.iterrows():
                t_k = str(r_h.get("Họ và tên", "")).strip().lower()
                l_k = str(r_h.get("Lớp", "")).strip().upper()
                th_k = str(r_h.get("Thôn", "")).strip()
                xa_k = str(r_h.get("Xã", "")).strip() or "Bảo Hà"
                dc_k = f"{th_k}, {xa_k}".strip(", ")
                t_ph = str(r_h.get("Tên cha", "")).strip() or str(r_h.get("Tên mẹ", "")).strip() or "Phụ huynh"
                s_ph = str(r_h.get("SĐT Bố", "")).strip() or str(r_h.get("SĐT Mẹ", "")).strip()
                s_hs = str(r_h.get("SĐT Học sinh", "")).strip()
                dict_enrich_hs[(t_k, l_k)] = {"dia_chi": dc_k, "ten_ph": t_ph, "sdt_ph": s_ph, "sdt_hs": s_hs}
        except Exception:
            pass

    dict_enrich_gv = {}
    f_gv_master = os.path.join(BASE_DIR, "danh_ba_cbgv_nv.csv")
    if os.path.exists(f_gv_master):
        try:
            df_gvm = pd.read_csv(f_gv_master, encoding="utf-8-sig", dtype=str).fillna("")
            for _, r_g in df_gvm.iterrows():
                l_g = str(r_g.get("Giáo viên chủ nhiệm lớp", "")).strip().upper()
                if l_g and l_g != "NAN":
                    dict_enrich_gv[l_g] = {
                        "gvcn": str(r_g.get("Họ và tên", "")).strip(),
                        "sdt_gvcn": str(r_g.get("Số điện thoại", "")).strip()
                    }
        except Exception:
            pass

    parsed_records = []
    for s_name, df_sh in raw_sheets_dict.items():
        if df_sh is None or df_sh.empty:
            continue
        df_sh = df_sh.copy()
        s_clean = str(s_name).strip().upper()
        default_class = s_clean if any(s_clean.startswith(k) for k in ["10A", "11A", "12A"]) else default_lop_fallback

        col_map = _tim_col_map(df_sh)
        if "ten" not in col_map:
            for r_idx in range(min(12, len(df_sh))):
                row_vals = [str(x).strip().lower() for x in df_sh.iloc[r_idx].values if pd.notna(x)]
                if any(any(k in v for k in ["họ và tên", "họ tên", "tên hs", "tên học sinh"]) for v in row_vals):
                    df_sh.columns = [str(x).strip() for x in df_sh.iloc[r_idx].values]
                    df_sh = df_sh.iloc[r_idx + 1:].reset_index(drop=True)
                    col_map = _tim_col_map(df_sh)
                    break

        if "ten" not in col_map:
            continue

        for _, r_val in df_sh.iterrows():
            ten_raw = str(r_val.get(col_map["ten"], "")).strip()
            if not ten_raw or ten_raw.lower() in ["nan", "none", "stt", "họ và tên", "họ tên"]:
                continue
            if ten_raw.isdigit():
                continue

            lop_val = default_class
            if "lop" in col_map:
                l_c = str(r_val.get(col_map["lop"], "")).strip().upper()
                if l_c and l_c not in ["NAN", "NONE"]:
                    lop_val = l_c
            if not lop_val:
                lop_val = default_lop_fallback or "10A1"

            lx = str(r_val.get(col_map.get("loai_xe", ""), "")).strip()
            hx = str(r_val.get(col_map.get("hang_xe", ""), "")).strip()
            if hx and hx.lower() not in ["nan", "none"] and hx.lower() not in lx.lower():
                loai_xe_val = f"{lx} ({hx})".strip() if lx and lx.lower() not in ["nan", "none"] else hx
            else:
                loai_xe_val = lx if (lx and lx.lower() not in ["nan", "none"]) else "Xe đạp điện"

            bs = str(r_val.get(col_map.get("bien_so", ""), "")).strip()
            if not bs or bs.lower() in ["nan", "none", "không có", "ko có", "chưa có", "k có biển", "k biển"]:
                bs = "Chưa đăng ký"

            mx = str(r_val.get(col_map.get("mau_xe", ""), "")).strip()
            if not mx or mx.lower() in ["nan", "none"]:
                mx = "Đen"

            ng = str(r_val.get(col_map.get("noi_gui", ""), "")).strip()
            if not ng or ng.lower() in ["nan", "none"]:
                ng = "Trong trường"

            s_ph = dinh_dang_sdt(r_val.get(col_map.get("sdt_ph", ""), ""))
            s_hs = dinh_dang_sdt(r_val.get(col_map.get("sdt_hs", ""), ""))
            s_gv = dinh_dang_sdt(r_val.get(col_map.get("sdt_gvcn", ""), ""))

            t_ph = str(r_val.get(col_map.get("ten_ph", ""), "")).strip()
            t_gv = str(r_val.get(col_map.get("gvcn", ""), "")).strip()
            d_ch = str(r_val.get(col_map.get("dia_chi", ""), "")).strip()
            g_ch = str(r_val.get(col_map.get("ghi_chu", ""), "")).strip()
            if g_ch.lower() in ["nan", "none"]:
                g_ch = ""

            ten_norm = ten_raw.split("\n")[0].split("-")[0].strip().lower()
            en_hs = dict_enrich_hs.get((ten_norm, lop_val), {})
            if not t_ph or t_ph.lower() in ["nan", "none"]:
                t_ph = en_hs.get("ten_ph", "Phụ huynh")
            if not s_ph:
                s_ph = dinh_dang_sdt(en_hs.get("sdt_ph", ""))
            if not s_hs:
                s_hs = dinh_dang_sdt(en_hs.get("sdt_hs", ""))
            if not d_ch or d_ch.lower() in ["nan", "none"]:
                d_ch = en_hs.get("dia_chi", "Bảo Hà - Lào Cai")

            en_gv = dict_enrich_gv.get(lop_val, {})
            if not t_gv or t_gv.lower() in ["nan", "none"]:
                t_gv = en_gv.get("gvcn", f"Thầy/Cô GVCN {lop_val}")
            if not s_gv:
                s_gv = dinh_dang_sdt(en_gv.get("sdt_gvcn", ""))

            parsed_records.append({
                "Họ và tên": " / ".join([n.strip() for n in ten_raw.splitlines() if n.strip()]),
                "Lớp": lop_val,
                "SĐT Học sinh": s_hs,
                "Loại xe": loai_xe_val,
                "Biển số xe": bs,
                "Màu xe": mx,
                "Nơi gửi xe": ng,
                "GVCN": t_gv,
                "SĐT GVCN": s_gv,
                "Họ tên Phụ huynh": t_ph,
                "SĐT Phụ huynh": s_ph,
                "Địa chỉ": d_ch,
                "Tình trạng": "Đủ điều kiện lưu hành",
                "Số lần vi phạm": 0,
                "Ghi chú": g_ch
            })

    return pd.DataFrame(parsed_records)


def lay_thong_tin_gvcn_lop(BASE_DIR, lop_str):
    """Tra cứu tên & SĐT GVCN theo lớp"""
    f_gv_master = os.path.join(BASE_DIR, "danh_ba_cbgv_nv.csv")
    lop_up = str(lop_str or "").strip().upper()
    if os.path.exists(f_gv_master):
        try:
            df_gvm = pd.read_csv(f_gv_master, encoding="utf-8-sig", dtype=str).fillna("")
            m = df_gvm[df_gvm["Giáo viên chủ nhiệm lớp"].astype(str).str.strip().str.upper() == lop_up]
            if not m.empty:
                return str(m.iloc[0].get("Họ và tên", f"Thầy/Cô GVCN {lop_up}")).strip(), dinh_dang_sdt(m.iloc[0].get("Số điện thoại", ""))
        except Exception:
            pass
    return f"Thầy/Cô GVCN {lop_up}", ""
