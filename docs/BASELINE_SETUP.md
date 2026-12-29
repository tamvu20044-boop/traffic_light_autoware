# Traffic Light Recognition — Baseline Setup

## Kết quả đã đạt được

- Dựng thành công pipeline Autoware Traffic Light Recognition.
- Kiểm thử với rosbag Town01 ở tốc độ 1x và 3x.
- Tự động khởi tạo Docker, ROS 2, Map và Route.
- Hiển thị kết quả nhận diện trên RViz2.
- Xây dựng Rosbag Controller và Dashboard quản lý hệ thống.

## Hướng dẫn chạy

Khởi chạy toàn bộ hệ thống:
cd ~/Automotive/traffic_light_autoware
./tlr.sh demo
Mở Dashboard:
cd ~/Automotive/traffic_light_autoware
sudo -v
python3 scripts/tlr_dashboard.py
Dừng hệ thống:
cd ~/Automotive/traffic_light_autoware
./tlr.sh stop

## ROS Node Graph

![ROS Node Graph](images/ros_node_graph.svg)

