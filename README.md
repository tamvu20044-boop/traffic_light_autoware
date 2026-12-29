# Autoware Traffic Light Recognition

Nhận diện đèn giao thông trên rosbag CARLA Town01 bằng ROS 2 Jazzy, Docker và GPU NVIDIA. Pipeline dùng bản đồ để tìm vùng ảnh, YOLOX để định vị đèn và hai classifier cho xe và người đi bộ trước khi gộp kết quả.

## Chạy trên máy đã cấu hình

Cần workspace ROS 2 đã build trong `install/`, mô hình trong `models/` và dữ liệu trong `rosbags/tlr_town01_20261228/`. Các thư mục này nằm ngoài Git.

Nếu chưa có `install_debug/`, chạy một lần từ thư mục gốc dự án.

```bash
./docker/run_docker.sh
sudo docker exec traffic_light_dev bash scripts/build.sh
```

| Lệnh | Chức năng |
|---|---|
| `./tlr.sh demo` | Chạy bản sửa ở 3×, lặp rosbag và mở RViz2 |
| `./tlr.sh start 3 --once` | Chạy bản sửa một lượt |
| `./tlr.sh baseline 3 --once` | Chạy thư viện gốc trong Docker một lượt |
| `./tlr.sh viz` | Mở RViz2 |
| `./tlr.sh stop` | Dừng hệ thống trước khi đổi chế độ |

Kiểm tra thư viện thực tế trong `logs/latest/libraries.log`. Mở Dashboard bằng `sudo -v && python3 scripts/tlr_dashboard.py`.

[Xem nguyên nhân lỗi và kết quả kiểm thử](docs/ROOT_CAUSE_ANALYSIS.md)
