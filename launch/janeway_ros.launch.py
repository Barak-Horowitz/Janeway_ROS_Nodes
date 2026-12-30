"""Container 2, the Task Executive ROS Translator: the bridge, the robot adapter,
the sensor (s3e_node) and the belief page (belief_view, :8090).

Janeway's host comes from the env var JANEWAY_HOST (default eaas, its compose
service name).  s3e_node and belief_view use their sections of the file in s3e_ros's
config/ named by the env var S3E_CONFIG: sim.yaml (default, the simulated estimator)
or s3e.yaml (S3E on the camera images).  The robot adapter uses robot_adapter's
config/robot_adapter.yaml.

    ros2 launch launch/janeway_ros.launch.py
"""

import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node


def generate_launch_description():
    host = os.environ.get("JANEWAY_HOST", "eaas")
    s3e_config = os.path.join(get_package_share_directory("s3e_ros"), "config",
                              os.environ.get("S3E_CONFIG", "sim.yaml"))
    adapter_config = os.path.join(
        get_package_share_directory("robot_adapter"), "config", "robot_adapter.yaml")
    bridge_launch = os.path.join(
        get_package_share_directory("ros_bridge"), "launch", "bridge.launch.py")
    return LaunchDescription([
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(bridge_launch),
            launch_arguments={
                "telemetry_ws_url": f"ws://{host}:8002/ws",
                "dispatcher_url": f"http://{host}:9000",
                "monitor_url": f"http://{host}:9003",
                "violations_url": f"http://{host}:8000/violations",
            }.items(),
        ),
        Node(
            package="robot_adapter",
            executable="robot_adapter_node",
            name="robot_adapter",
            parameters=[adapter_config],
            output="screen",
        ),
        Node(
            package="s3e_ros",
            executable="s3e_node",
            name="s3e_node",
            parameters=[s3e_config],
            output="screen",
        ),
        Node(
            package="s3e_ros",
            executable="belief_view_node",
            name="belief_view",
            parameters=[s3e_config],
            output="screen",
        ),
    ])
