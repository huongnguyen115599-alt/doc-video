# doc-video

Gửi link video, nhận lại nội dung chi tiết để đưa cho Gemini (hoặc AI khác) đọc:

- Caption, tên kênh, lượt xem, lượt thích
- Toàn bộ lời thoại kèm mốc giờ
- Ảnh ghép các cảnh trong video, có ghi mốc giờ

Đã thử với TikTok. YouTube, Facebook và các trang khác mà yt-dlp hỗ trợ có thể dùng được nhưng chưa thử.

## Cách 1: chạy trên máy (chắc ăn nhất)

Cần Windows và Python 3.10 trở lên.

1. Trên GitHub bấm **Code > Download ZIP**, giải nén vào chỗ có đường dẫn ngắn, ví dụ `C:\doc-video`. Đường dẫn quá dài sẽ làm Windows báo lỗi khi cài.
2. Bấm đúp `doc-video.bat`. Lần đầu tự cài, mất vài phút.
3. Dán link, Enter.
4. Nội dung đã được copy sẵn: qua Gemini bấm Ctrl+V, rồi kéo thêm các ảnh `khung-hinh-*.jpg` trong thư mục vừa mở ra.

## Cách 2: cho Gemini tự chạy

1. Mở Gemini, chọn **Task** (không phải Chat).
2. Bấm **+ > Upload files**, chọn 2 file `doc_video.py` và `GEMINI.md`.
3. Nhắn: `Làm theo GEMINI.md, dùng Computer chạy doc_video.py để đọc video này: (link)`

Đã thử ngày 15/12/2026, Gemini đọc được caption và lời thoại TikTok. Phần hình thì TikTok không trả về cho máy chủ của Google, cần hình thì dùng cách 1 rồi gửi ảnh cho Gemini. Muốn dùng **Import code** bằng link repo thì repo phải công khai hoặc Gemini phải được nối với GitHub.

## Khi không lấy được hình

Có clip TikTok chỉ cho xem hình trong app. Khi đó tool vẫn lấy lời thoại và ghi rõ là không có hình. Cần hình thì quay màn hình rồi dán đường dẫn file đó vào thay cho link.

Bài đăng dạng ảnh trượt chưa hỗ trợ lấy ảnh. Video riêng tư thì không đọc được.

## Lệnh nâng cao

```
pip install -r requirements.txt
python doc_video.py LINK1 LINK2 "C:\video\clip.mp4"
```

| Tùy chọn | Tác dụng |
|---|---|
| `--in` | In nội dung ra màn hình |
| `--copy` | Copy nội dung và mở thư mục kết quả (Windows) |
| `--khong-hinh` | Chỉ lấy chữ, nhanh hơn |
| `--so-canh 60` | Cắt nhiều cảnh hơn (mặc định 36) |
| `--whisper` | Tự nghe lại thay vì dùng phụ đề có sẵn |
| `--model medium` | Whisper nghe kỹ hơn nhưng chậm hơn |

Tool tự hỏng sau một thời gian thường là do TikTok đổi trang. Cập nhật bằng `.venv\Scripts\python.exe -m pip install -U yt-dlp`.
