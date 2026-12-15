"""Đọc nội dung video từ link (TikTok, YouTube, Facebook...) hoặc file trong máy.

Kết quả nằm ở ket-qua/<id>/:
  noi-dung.md     caption, số liệu, lời thoại kèm mốc giờ
  khung-hinh-*.jpg  ảnh ghép các cảnh trong video, có ghi mốc giờ
"""
import argparse
import html
import math
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import yt_dlp

GOC = Path(__file__).resolve().parent
COT, HANG = 4, 3


def giay_sang_moc(giay):
    giay = int(giay)
    gio, du = divmod(giay, 3600)
    moc = f"{du // 60:02d}:{du % 60:02d}"
    return f"{gio}:{moc}" if gio else moc


def moc_sang_giay(moc):
    tong = 0.0
    for phan in moc.replace(",", ".").split(":"):
        tong = tong * 60 + float(phan)
    return tong


def doc_phu_de(text):
    """Đổi phụ đề VTT/SRT thành [(giây bắt đầu, câu)], bỏ các dòng lặp."""
    ket_qua, truoc = [], None
    for khoi in re.split(r"\n\s*\n", text.replace("\r\n", "\n")):
        dong = khoi.split("\n")
        vi_tri = next((i for i, d in enumerate(dong) if "-->" in d), None)
        if vi_tri is None:
            continue
        bat_dau = moc_sang_giay(dong[vi_tri].split("-->")[0].strip())
        for cau in dong[vi_tri + 1:]:
            cau = " ".join(html.unescape(re.sub(r"<[^>]+>", "", cau)).split())
            if cau and cau != truoc:
                ket_qua.append((bat_dau, cau))
                truoc = cau
    return ket_qua


def chon_phu_de(info):
    """Ưu tiên phụ đề tiếng Việt, rồi tới tiếng gốc. Không lấy bản dịch máy."""
    goc = (info.get("language") or "").split("-")[0]
    for nguon in ("subtitles", "automatic_captions"):
        cac_tieng = info.get(nguon) or {}
        uu_tien = [t for t in cac_tieng if t.lower().startswith("vi")]
        uu_tien += [t for t in cac_tieng if t.endswith("-orig")]
        uu_tien += [t for t in cac_tieng if goc and t.split("-")[0] == goc]
        if nguon == "automatic_captions" and goc and goc != "vi":
            uu_tien = [t for t in uu_tien if not t.lower().startswith("vi")]
        if nguon == "subtitles":
            uu_tien += list(cac_tieng)
        for tieng in uu_tien:
            for ban in cac_tieng[tieng]:
                if ban.get("ext") in ("vtt", "srt") and (ban.get("data") or ban.get("url")):
                    return tieng, ban
    return None, None


def nghe_bang_whisper(duong_dan, model):
    print(f"Đang nghe bằng Whisper ({model}), lần đầu phải tải model nên hơi lâu...")
    import imageio_ffmpeg
    import numpy as np
    from faster_whisper import WhisperModel

    # Tự giải mã bằng ffmpeg, vì bộ giải mã đi kèm faster-whisper hay lệch phiên bản
    pcm = subprocess.run(
        [imageio_ffmpeg.get_ffmpeg_exe(), "-v", "error", "-i", str(duong_dan), "-vn",
         "-ac", "1", "-ar", "16000", "-f", "f32le", "-"],
        stdin=subprocess.DEVNULL, capture_output=True).stdout
    if not pcm:
        raise ValueError("file không có phần tiếng")
    tieng_noi = np.frombuffer(pcm, dtype=np.float32)
    may_nghe = WhisperModel(model, device="cpu", compute_type="int8")
    cac_doan, thong_tin = may_nghe.transcribe(tieng_noi, vad_filter=True)
    return thong_tin.language, [(d.start, d.text.strip()) for d in cac_doan if d.text.strip()]


def ghep_khung_hinh(video, thoi_luong, thu_muc, toi_da):
    """Cắt đều các cảnh trong video rồi ghép thành từng tấm có ghi mốc giờ."""
    import imageio_ffmpeg
    from PIL import Image, ImageDraw, ImageFont

    so_canh = max(1, min(toi_da, math.ceil(thoi_luong / 2)))
    buoc = thoi_luong / so_canh
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    font = ImageFont.load_default(size=24)
    canh = []
    with tempfile.TemporaryDirectory() as tam:
        for i in range(so_canh):
            moc = buoc * (i + 0.5)
            anh = Path(tam) / f"{i}.jpg"
            subprocess.run(
                [ffmpeg, "-v", "error", "-ss", f"{moc:.2f}", "-i", str(video), "-frames:v", "1",
                 "-vf", "scale=360:640:force_original_aspect_ratio=decrease", "-y", str(anh)],
                stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if anh.exists():
                with Image.open(anh) as mo:
                    canh.append((moc, mo.convert("RGB")))
    ten_file = []
    moi_tam = COT * HANG
    for so, dau in enumerate(range(0, len(canh), moi_tam), 1):
        nhom = canh[dau:dau + moi_tam]
        rong = max(a.width for _, a in nhom)
        cao = max(a.height for _, a in nhom)
        tam_anh = Image.new("RGB", (rong * COT, cao * math.ceil(len(nhom) / COT)))
        ve = ImageDraw.Draw(tam_anh)
        for i, (moc, anh) in enumerate(nhom):
            x, y = i % COT * rong, i // COT * cao
            tam_anh.paste(anh, (x, y))
            ve.rectangle((x, y, x + 84, y + 34), fill="black")
            ve.text((x + 8, y + 3), giay_sang_moc(moc), fill="white", font=font)
        ten = f"khung-hinh-{so}.jpg"
        tam_anh.save(thu_muc / ten, quality=85)
        ten_file.append(ten)
    return ten_file


def lay_tu_link(link, tam, can_hinh, ep_whisper):
    tuy_chon = {
        "quiet": True, "no_warnings": True, "noprogress": True, "noplaylist": True,
        "retries": 5, "extractor_retries": 3,
        "writesubtitles": True, "writeautomaticsub": True,
        "format": "b[vcodec^=h264][height<=1280]/b[vcodec^=avc][height<=1280]/b[height<=1280]/b/ba",
        "outtmpl": str(tam / "video.%(ext)s"),
    }
    if sys.platform != "win32":
        # Máy ảo của Gemini đi qua proxy riêng, phải dùng chứng chỉ của hệ thống thay cho certifi
        tuy_chon["compat_opts"] = {"no-certifi"}
    with yt_dlp.YoutubeDL(tuy_chon) as ydl:
        # process=False: vẫn đọc được caption/phụ đề cả khi không tải được hình
        info = ydl.extract_info(link, download=False, process=False)
        if info.get("_type") in ("url", "url_transparent"):
            info = ydl.extract_info(info["url"], download=False, process=False)
        if info.get("_type") == "playlist":
            raise ValueError("Link này là trang/kênh, hãy gửi link của từng video")

        tieng, ban = (None, None) if ep_whisper else chon_phu_de(info)
        loi_thoai = []
        if ban:
            try:
                noi_dung = ban.get("data")
                if not noi_dung:
                    yeu_cau = yt_dlp.networking.Request(
                        ban["url"], headers={"Referer": link, **(ban.get("http_headers") or {})})
                    noi_dung = ydl.urlopen(yeu_cau).read().decode("utf-8", "replace")
                loi_thoai = doc_phu_de(noi_dung)
            except Exception as loi:
                print(f"Không tải được phụ đề có sẵn ({loi}), sẽ tự nghe.")

        co_hinh = any(f.get("vcodec") != "none" for f in info.get("formats") or [])
        file_tai = None
        if (can_hinh and co_hinh) or not loi_thoai:
            try:
                ydl.process_ie_result(dict(info), download=True)
                file_tai = next(tam.glob("video.*"), None)
            except yt_dlp.utils.DownloadError as loi:
                print(f"Không tải được video: {loi}")
    return info, tieng, loi_thoai, file_tai


def thoi_luong_file(duong_dan):
    import imageio_ffmpeg

    ra = subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-i", str(duong_dan)],
                        stdin=subprocess.DEVNULL, capture_output=True).stderr.decode("utf-8", "replace")
    khop = re.search(r"Duration: ([\d:.]+)", ra)
    return (moc_sang_giay(khop[1]) if khop else 0), bool(re.search(r"Stream.*Video:(?!.*attached pic)", ra))


def viet_markdown(nguon, info, tieng, cach_nghe, loi_thoai, anh, loi_nghe):
    d = [f"# Nội dung video: {nguon}", ""]
    for nhan, khoa in (("Kênh", "channel"), ("Tài khoản", "uploader"), ("Ngày đăng", "upload_date"),
                       ("Lượt xem", "view_count"), ("Lượt thích", "like_count"),
                       ("Số bình luận", "comment_count")):
        if info.get(khoa) is not None:
            gia_tri = info[khoa]
            if khoa == "upload_date" and len(str(gia_tri)) == 8:
                gia_tri = f"{gia_tri[6:]}/{gia_tri[4:6]}/{gia_tri[:4]}"
            d.append(f"- {nhan}: {gia_tri}")
    if info.get("duration"):
        d.append(f"- Thời lượng: {giay_sang_moc(info['duration'])}")
    d += ["", "## Caption", "", (info.get("description") or info.get("title") or "(không có)").strip(), ""]
    d += ["## Lời thoại", ""]
    if loi_thoai:
        d += [f"Nguồn: {cach_nghe} ({tieng or 'không rõ tiếng'}). Máy nghe nên có thể sai, nhất là tên riêng, "
              "tên sản phẩm. Chỗ nào vô nghĩa thì hỏi lại người dùng, đừng tự đoán.", ""]
        d += [f"[{giay_sang_moc(moc)}] {cau}" for moc, cau in loi_thoai]
    elif loi_nghe:
        d.append(f"CHƯA ĐỌC ĐƯỢC LỜI THOẠI ({loi_nghe}). Đừng tự đoán nội dung.")
    else:
        d.append("(Không có lời thoại, có thể video chỉ có nhạc)")
    d += ["", "## Hình ảnh", ""]
    if anh:
        d.append("Xem các cảnh kèm mốc giờ trong: " + ", ".join(anh))
    else:
        d.append("KHÔNG CÓ HÌNH, chỉ có lời thoại. Đừng tự bịa cảnh quay, màu sắc, quần áo hay sản phẩm xuất hiện trên hình.")
    return "\n".join(d) + "\n"


def doc(nguon, args):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tam_str:
        tam = Path(tam_str)
        if re.match(r"https?://", nguon):
            ten_nguon = nguon
            info, tieng, loi_thoai, file_tai = lay_tu_link(
                nguon, tam, not args.khong_hinh, args.whisper)
            ma = str(info.get("id") or "video")
        else:
            file_tai = Path(nguon.strip('"'))
            if not file_tai.is_file():
                raise ValueError("Không phải link, cũng không tìm thấy file này")
            ten_nguon, ma = file_tai.name, file_tai.stem
            info, tieng, loi_thoai = {}, None, []
        thu_muc = Path(args.ra) / re.sub(r"[^\w.-]", "_", ma)
        thu_muc.mkdir(parents=True, exist_ok=True)
        for cu in thu_muc.glob("khung-hinh-*.jpg"):
            cu.unlink()

        cach_nghe = "phụ đề có sẵn của nền tảng"
        loi_nghe = None if loi_thoai or file_tai else "không tải được video"
        if not loi_thoai and file_tai:
            cach_nghe = "Whisper tự nghe"
            try:
                tieng, loi_thoai = nghe_bang_whisper(file_tai, args.model)
            except Exception as loi:
                loi_nghe = loi
                print(f"Không nghe được phần tiếng: {loi}")

        anh = []
        if file_tai and not args.khong_hinh:
            thoi_luong, la_video = thoi_luong_file(file_tai)
            if thoi_luong and not info.get("duration"):
                info["duration"] = thoi_luong
            if la_video and thoi_luong:
                anh = ghep_khung_hinh(file_tai, thoi_luong, thu_muc, args.so_canh)

        van_ban = viet_markdown(ten_nguon, info, tieng, cach_nghe, loi_thoai, anh, loi_nghe)
        (thu_muc / "noi-dung.md").write_text(van_ban, encoding="utf-8")
        print(f"\nXong: {thu_muc / 'noi-dung.md'}")
        print(f"  Lời thoại: {len(loi_thoai)} dòng | Ảnh ghép: {len(anh)} tấm")
        if not anh and not args.khong_hinh:
            print("  Không lấy được hình (nền tảng chặn, hoặc đây là bài ảnh). Cần hình thì quay màn hình\n"
                  "  rồi chạy lại với file đó.")
        return thu_muc, van_ban


def main():
    for luong in (sys.stdout, sys.stderr):
        luong.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(description="Đọc nội dung video từ link hoặc file")
    p.add_argument("nguon", nargs="+", help="một hoặc nhiều link / đường dẫn file video")
    p.add_argument("--ra", default=str(GOC / "ket-qua"), help="thư mục kết quả")
    p.add_argument("--whisper", action="store_true", help="tự nghe lại, không dùng phụ đề có sẵn")
    p.add_argument("--model", default="small", help="model Whisper: tiny, base, small, medium...")
    p.add_argument("--so-canh", type=int, default=36, help="số cảnh tối đa cắt ra (mặc định 36)")
    p.add_argument("--khong-hinh", action="store_true", help="chỉ lấy chữ cho nhanh")
    p.add_argument("--in", dest="in_ra", action="store_true", help="in luôn nội dung ra màn hình")
    p.add_argument("--copy", action="store_true", help="copy nội dung và mở thư mục kết quả (Windows)")
    args = p.parse_args()

    xong, loi_het = [], 0
    for nguon in args.nguon:
        print(f"\nĐang đọc: {nguon}")
        try:
            xong.append(doc(nguon, args))
        except Exception as loi:
            loi_het += 1
            print(f"LỖI: {loi}")
    tat_ca = "\n\n---\n\n".join(v for _, v in xong)
    if args.in_ra:
        print("\n" + tat_ca)
    if args.copy and xong and sys.platform == "win32":
        import os

        subprocess.run("clip", input=tat_ca.encode("utf-16-le"), check=True)
        print("\nĐã copy nội dung, qua Gemini bấm Ctrl+V là được.")
        os.startfile(xong[0][0] if len(xong) == 1 else args.ra)
    return 1 if loi_het else 0


if __name__ == "__main__":
    sys.exit(main())
