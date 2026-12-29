"""Launch single-camera Autoware traffic light recognition."""

import os

from ament_index_python.packages import get_package_share_directory

from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument,
    GroupAction,
    IncludeLaunchDescription,
)
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import PushRosNamespace, SetParameter
from launch_xml.launch_description_sources import XMLLaunchDescriptionSource


def generate_launch_description():

    camera_name = LaunchConfiguration("camera_name")
    data_path = LaunchConfiguration("data_path")
    use_sim_time = LaunchConfiguration("use_sim_time")

    recognition_ns = "/perception/traffic_light_recognition"

    perception_share = get_package_share_directory(
        "autoware_perception_launch"
    )

    config_share = get_package_share_directory(
        "autoware_perception_config"
    )

    merger_share = get_package_share_directory(
        "autoware_traffic_light_category_merger"
    )

    fine_launch_path = os.path.join(
        perception_share,
        "launch",
        "traffic_light_recognition",
        "traffic_light_detector_fine.launch.xml",
    )

    map_param_path = os.path.join(
        config_share,
        "config",
        "traffic_light_recognition",
        "traffic_light_map_based_detector",
        "base_traffic_light_map_based_detector.param.yaml",
    )

    fine_pipeline = IncludeLaunchDescription(
        XMLLaunchDescriptionSource(fine_launch_path),
        launch_arguments={
            "camera_namespace": camera_name,
            "data_path": data_path,
            "enable_image_decompressor": "true",
            "input/vector_map": "/map/vector_map",
            "input/route": "/planning/mission_planning/route",
            "map_based_detector_param_path": map_param_path,
            "car_classifier_type": "1",
            "pedestrian_classifier_type": "1",
        }.items(),
    )

    merger_launch_dir = os.path.join(merger_share, "launch")

    merger_files = [
        filename for filename in os.listdir(merger_launch_dir)
        if filename.endswith(".launch.xml")
    ]

    if len(merger_files) != 1:
        raise RuntimeError(
            f"Expected one Category Merger launch file: {merger_files}"
        )

    merger_launch_path = os.path.join(
        merger_launch_dir, merger_files[0]
    )

    category_merger = IncludeLaunchDescription(
        XMLLaunchDescriptionSource(merger_launch_path),
        launch_arguments={
            "input/car_signals":
                "classification/car/traffic_signals",
            "input/pedestrian_signals":
                "classification/pedestrian/traffic_signals",
            "output/traffic_signals":
                "classification/traffic_signals",
        }.items(),
    )

    return LaunchDescription([

        DeclareLaunchArgument(
            "camera_name",
            default_value="traffic_light",
            description="Camera namespace in the rosbag",
        ),

        DeclareLaunchArgument(
            "data_path",
            default_value="/workspace/traffic_light_autoware/models",
            description="Autoware AI model directory",
        ),

        DeclareLaunchArgument(
            "use_sim_time",
            default_value="true",
            description="Use the recorded CARLA clock",
        ),

        GroupAction([
            PushRosNamespace(recognition_ns),
            SetParameter(
                name="use_sim_time",
                value=use_sim_time,
            ),
            fine_pipeline,
        ]),

        GroupAction([
            PushRosNamespace(recognition_ns),
            PushRosNamespace(camera_name),
            SetParameter(
                name="use_sim_time",
                value=use_sim_time,
            ),
            category_merger,
        ]),

    ])
