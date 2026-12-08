"""ros2 launch proximesh_ros ugv_uwb.launch.py config_file:=/path/ugv_uwb.json [tag_port:=...] [glyph_port:=...]"""
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    args = {
        # Stable names: ls /dev/serial/by-id/ (the tag is a Nordic/SEGGER device, the Glyph an Espressif one).
        "tag_port": "/dev/ttyACM0",
        "glyph_port": "",  # empty = solve and publish only, nothing sent to the mesh
        "config_file": "",
        "map_frame": "proximesh_map",
        "status_hz": "2.0",
    }
    return LaunchDescription(
        [DeclareLaunchArgument(k, default_value=v) for k, v in args.items()]
        + [Node(package="proximesh_ros", executable="ugv_uwb_node", name="proximesh_ugv_uwb", output="screen",
                parameters=[{k: LaunchConfiguration(k) for k in args}])])
