# Lỗi phóng to ROI trên GPU trước YOLOX

Đèn 43769 vẫn nằm trong Rough ROI nhưng kết quả ở 5 khung hình liên tiếp dao động giữa UNKNOWN và RED. Sau khi sửa, cả 5 đều trả về RED.

## Nguyên nhân và kiểm chứng

Thư viện tiền xử lý YOLOX trong Docker phóng to ảnh sai do trọng số nội suy song tuyến tính. Bản local dùng [bản sửa Autoware #13785](https://github.com/autowarefoundation/autoware_universe/commit/d5f6a54d9ab3f331f03f1f0d6c3504623ae6e8f3).

- Expected ROI và Rough ROI trùng khớp ở cả 1.353 mẫu giữa hai lần chạy.
- Chỉ thay thư viện tiền xử lý GPU trong Docker đã nâng tỷ lệ Fine ROI khác rỗng lên 79,96%.
- Hoàn tác riêng thay đổi trong `preprocess.cu` trên bản thử nghiệm tái hiện lỗi. Ảnh đầu ra trùng từng byte với Docker trên 5 mẫu.

## Kết quả Town01 ở 3×

| Chỉ số | Docker gốc | Bản local đã sửa |
|---|---:|---:|
| Fine ROI khác rỗng | 212/1.348 (15,73%) | 1.078/1.348 (79,97%) |
| UNKNOWN | 1.166/1.348 (86,50%) | 345/1.348 (25,59%) |
| Kiểm thử GPU đạt | 1/3 | 3/3 |

Cả hai lần ghi nhận 1.170 ảnh và 1.165 thông điệp đầu ra. Một ảnh có thể chứa nhiều đèn. Cần nhãn chuẩn để đánh giá độ chính xác. Trong 345 kết quả UNKNOWN còn lại, 270 có Fine ROI rỗng và 75 có Fine ROI khác rỗng.

Khi container đang chạy, kiểm thử lại bằng `sudo docker exec traffic_light_dev bash tests/test_gpu_preprocess.sh`.
