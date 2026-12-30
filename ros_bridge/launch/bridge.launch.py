"""Launch the EaaS ROS bridge node with configurable parameters."""

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription([
        DeclareLaunchArgument(
            "telemetry_ws_url",
            default_value="ws://localhost:8002/ws",
            description="WebSocket URL of the EaaS telemetry service",
        ),
        DeclareLaunchArgument(
            "dispatcher_url",
            default_value="http://localhost:9000",
            description="HTTP base URL of the EaaS dispatcher",
        ),
        DeclareLaunchArgument(
            "event_topic",
            default_value="/eaas/events",
            description="ROS topic for outbound dispatch events",
        ),
        DeclareLaunchArgument(
            "report_topic",
            default_value="/eaas/execution_reports",
            description="ROS topic for inbound execution reports",
        ),
        DeclareLaunchArgument(
            "monitor_url",
            default_value="http://localhost:9003",
            description="HTTP base URL of the EaaS causal link monitor",
        ),
        DeclareLaunchArgument(
            "state_update_topic",
            default_value="/eaas/state_updates",
            description="ROS topic for inbound state updates",
        ),
        DeclareLaunchArgument(
            "plan_topic",
            default_value="/eaas/plan",
            description="Latched ROS topic for state_plan messages",
        ),
        DeclareLaunchArgument(
            "violations_url",
            default_value="http://localhost:8000/violations",
            description="URL of Janeway's violations stream (server-sent events)",
        ),
        DeclareLaunchArgument(
            "violations_topic",
            default_value="/eaas/violations",
            description="ROS topic for violations, replans and mission status",
        ),
        Node(
            package="ros_bridge",
            executable="bridge_node",
            name="eaas_bridge",
            parameters=[{
                "telemetry_ws_url": LaunchConfiguration("telemetry_ws_url"),
                "dispatcher_url": LaunchConfiguration("dispatcher_url"),
                "monitor_url": LaunchConfiguration("monitor_url"),
                "event_topic": LaunchConfiguration("event_topic"),
                "report_topic": LaunchConfiguration("report_topic"),
                "state_update_topic": LaunchConfiguration("state_update_topic"),
                "plan_topic": LaunchConfiguration("plan_topic"),
                "violations_url": LaunchConfiguration("violations_url"),
                "violations_topic": LaunchConfiguration("violations_topic"),
            }],
            output="screen",
        ),
    ])
