# Container 2, the Task Executive ROS Translator (launch/janeway_ros.launch.py),
# on ROS 2 Humble.
#   docker build -t janeway-ros .
FROM ros:humble-ros-base

# websockets from pip: Ubuntu 22.04's (9.1) fails on its Python 3.10.
RUN apt-get update && apt-get install -y --no-install-recommends \
        python3-pip python3-aiohttp python3-numpy \
    && rm -rf /var/lib/apt/lists/* \
    && pip3 install --no-cache-dir websockets==13.1

WORKDIR /ws
COPY lab_skills_msgs src/lab_skills_msgs
COPY ros_bridge src/ros_bridge
COPY s3e_ros src/s3e_ros
COPY robot_adapter src/robot_adapter
RUN . /opt/ros/humble/setup.sh && colcon build && rm -rf build log \
    && echo "source /ws/install/setup.bash" >> /root/.bashrc
COPY launch launch

CMD ["bash", "-c", "source /ws/install/setup.bash && exec ros2 launch /ws/launch/janeway_ros.launch.py"]
