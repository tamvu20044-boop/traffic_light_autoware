"""Shared rosbag selection. Only preflight inside Docker requires PyYAML."""
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
BAGS = ROOT / "rosbags"
DEFAULT = "tlr_town01_20261228"
SESSION = ROOT / "logs/latest/bag.name"


def names():
    return sorted(p.parent.name for p in BAGS.glob("*/metadata.yaml")
                  if p.is_file() and not p.parent.is_symlink()
                  and p.parent.name.isprintable())


def resolve(value):
    key = {"corrected": DEFAULT, "original": "tlr_town01_original"}.get(value, value)
    if value in names():
        key = value
    if key not in names():
        raise ValueError(f"Không tìm thấy rosbag {key!r}. Xem ./tlr.sh bags")
    return key


def session():
    key = SESSION.read_text().rstrip("\n")
    if key not in names():
        raise ValueError("Không tìm thấy rosbag của phiên hiện tại")
    return key


def check(key):
    import yaml
    folder = BAGS / resolve(key)
    info = yaml.safe_load((folder / "metadata.yaml").read_text())["rosbag2_bagfile_information"]
    if info["storage_identifier"] not in ("sqlite3", "mcap"):
        raise ValueError("Chỉ hỗ trợ SQLite3 hoặc MCAP")
    files = info["relative_file_paths"]
    if not files or not all((folder / f).is_file() for f in files):
        raise ValueError("Thiếu file dữ liệu rosbag")
    required = {"/clock", "/tf", "/tf_static", "/map/vector_map",
                "/planning/mission_planning/route",
                "/sensing/camera/traffic_light/camera_info",
                "/sensing/camera/traffic_light/image_raw/compressed"}
    for t in info["topics_with_message_count"]:
        if t["message_count"] > 0:
            required.discard(t["topic_metadata"]["name"])
    if required:
        raise ValueError("Thiếu topic hoặc topic rỗng: " + ", ".join(sorted(required)))


if __name__ == "__main__":
    try:
        if sys.argv[1] == "list":
            print("\n".join(names()) or "Không có rosbag trong rosbags/")
        elif sys.argv[1] == "check":
            check(sys.argv[2])
        else:
            print(resolve(sys.argv[2] if len(sys.argv) > 2 else DEFAULT))
    except (OSError, ValueError, KeyError) as error:
        sys.exit(f"[ERROR] {error}")
