# Report tuần 2 

## 1. Tiến độ

- Đọc và nghiên cứu pipeline, thuật toán của Traffic light recognition
- Dựng pipeline Autoware trên Docker và RViz2.
- Tự động hóa khởi chạy và xây dựng Dashboard.
- Xác định và kiểm chứng lỗi GPU Bilinear Resize.
- Nghiên cứu tiêu chí đánh giá Expected ROI, Rough ROI và Fine ROI.

## 2. Môi trường và dữ liệu thực nghiệm

| Thành phần | Cấu hình |
|---|---|
| Môi trường | Ubuntu, Docker Autoware Universe, ROS 2 Jazzy, CUDA và TensorRT |
| Dữ liệu | CARLA rosbag đã sửa tọa độ|
| Phạm vi | 1.170 ảnh đầu vào, 4 ID đèn dành cho xe |
| Mô hình | YOLOX-S phát hiện đèn, MobileNetV2 phân loại trạng thái |

## 3. Xây dựng hệ thống

### 3.1. Pipeline và ROS Graph

Map-based Detector dự đoán vị trí đèn (Expected ROI) và tạo vùng tìm kiếm (Rough ROI). YOLOX định vị đèn trong vùng này để tạo Fine ROI. Hai nhánh Classifier xử lý đèn cho xe và người đi bộ. Category Merger tổng hợp kết quả để hiển thị trên RViz2.

[ROS Graph](images/ros_active_graph.svg)

### 3.2. Tự động hóa khởi chạy

Dùng `./tlr.sh demo` để chạy bản sửa kèm RViz2 hoặc `./tlr.sh baseline 3 --loop` để chạy bản Docker gốc. Mỗi phiên ghi lại đường dẫn thư viện thực tế trong `logs/latest/libraries.log`.

### 3.3. Dashboard và Rosbag Controller

Dashboard hỗ trợ khởi chạy, dừng, tạm dừng, tua và thay đổi tốc độ phát. 

## 4. Lỗi phiên bản Autoware được triển khai trong Docker chưa tích hợp bản vá GPU Bilinear Resize.

### 4.1. Hiện tượng và nguyên nhân (video_demo_1)

- Đèn giao thông nằm trong Rough ROI nhưng Fine Detector nhận diện không ổn định.
- Expected ROI và Rough ROI trùng khớp giữa hai phiên bản.
- Qua thực nghiệm và Unit Test, xác định nguyên nhân do lỗi tính trọng số nội suy Bilinear trong quá trình resize ảnh trên GPU trước khi đưa vào YOLOX.

### 4.2. Giải pháp

Build lại YOLOX và Fine Detector từ mã nguồn có [bản sửa Autoware #13785](https://github.com/autowarefoundation/autoware_universe/pull/13785), tích hợp thông qua ROS 2 overlay, giữ nguyên mô hình AI và rosbag.

### 4.3. Kết quả thực nghiệm

| Chỉ số | Trước sửa | Sau sửa |
|---|---:|---:|
| Fine ROI khác rỗng | 15,73% | 79,97% |
| UNKNOWN Rate | 86,50% | 25,59% |

Ví dụ nhận diện đèn đỏ ID 43769 qua 5 frame liên tiếp (video_demo_2)

| Phiên bản | Frame 1 | Frame 2 | Frame 3 | Frame 4 | Frame 5 |
|---|---|---|---|---|---|
| Trước sửa | UNKNOWN | RED | UNKNOWN | RED | UNKNOWN |
| Sau sửa | RED | RED | RED | RED | RED |
## 5. Tiêu chí đánh giá 

### 5.1. Có Ground Truth về bouding box và trạng thái đèn.

| Đối tượng | Chỉ số và cách tính |
|---|---|
| Expected ROI | Center Error – khoảng cách giữa tâm dự kiến và tâm bounding box ground truth, tính bằng pixel. |
| Rough ROI | Coverage – diện tích giao rough roi với ground truth chia cho diện tích ground truth. Đèn cần quan sát nhưng thiếu rough roi được tính 0%. |
| Fine ROI | IoU – diện tích giao chia cho diện tích hợp giữa ground truth và fine roi. Ví dụ với IoU ≥ 0,5 để tính F1- Score, mAP@50. |
| Màu đèn | Accuracy, F1-Score, Confusion Matrix – đối chiếu màu thật với màu dự đoán|
| Toàn pipeline | End-to-End Recognition Rate – tỷ lệ đèn chuẩn cần quan sát vừa được định vị đúng vừa có màu đúng. Mẫu bỏ sót vẫn tính trong mẫu số .|

### 5.2. Không có Ground Truth

| Chỉ số | Cách đọc |
|---|---|
| Expected–Fine Center Offset | Đánh giá độ lệch giữa tâm Expected ROI và tâm Fine ROI (đơn vị pixel). $D = \sqrt{(x_{fine}-x_{exp})^2+(y_{fine}-y_{exp})^2}$ |
| Area Expansion Ratio | Diện tích Rough ROI chia cho diện tích Expected ROI khác 0. Dùng để theo dõi mức mở rộng vùng tìm kiếm. |
| Non-empty Rate | Tỷ lệ Fine ROI có diện tích lớn hơn 0 trên tổng số Fine ROI nhận được. |
| UNKNOWN Rate | Tỷ lệ kết quả không xác định được trạng thái đèn trên tổng số kết quả đầu ra. |
| Flicker Rate | Tỷ lệ kết quả nhận diện bị chập chờn giữa các frame liên tiếp của cùng một đèn, ví dụ RED → UNKNOWN hoặc UNKNOWN → RED mục đích là để đánh giá độ ổn định của hệ thống nhận diện theo thời gian.|
| Dropout Duration | Đo thời gian Fine ROI rỗng liên tục theo timestamp ảnh khi ID đèn đó vẫn có Expected ROI.|

### 5.3. Đánh giá hiệu năng chung

- FPS: Tần số xử lý khung hình.
- Execution Time: Thời gian thực thi Fine Detector.
- Latency: Độ trễ từ khi logger nhận ảnh đến khi nhận kết quả.
- Output/Input Ratio: Tỷ lệ số message đầu ra trên số ảnh đầu vào.

## Plan tuần tới:
- Nhận rosbag, chạy lại flow với rosbag đó và so sánh đối chiếu cái gốc với cái đã sửa tọa độ hiện tại để đánh giá, làm rõ được các lỗi đang gặp ở autoware.
- Đề xuất và thử nghiệm giải pháp cải thiện khả năng nhận diện mà không cần chỉnh sửa tọa độ thủ công.
- So sánh kết quả trước và sau cải thiện (nếu có)

