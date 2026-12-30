# Container 2, the Task Executive ROS Translator (launch/janeway_ros.launch.py),
# on ROS 2 Humble.
#   docker build -t janeway-ros .
# With S3E, the image-based sensor (adds PyTorch, several GB; needs an NVIDIA GPU to be fast):
#   docker build -t janeway-ros-s3e --build-arg INSTALL_S3E=true .
FROM ros:humble-ros-base

# websockets from pip: Ubuntu 22.04's (9.1) fails on its Python 3.10.
RUN apt-get update && apt-get install -y --no-install-recommends \
        python3-pip python3-aiohttp python3-numpy python3-pil \
    && rm -rf /var/lib/apt/lists/* \
    && pip3 install --no-cache-dir websockets==13.1

# S3E and its Hugging Face backend, with the versions the lab environment runs
# (CUDA 12.8 builds). numpy<2: ROS Humble's Python modules are built against numpy 1.
ARG INSTALL_S3E=false
RUN if [ "$INSTALL_S3E" = true ]; then \
        pip3 install --no-cache-dir --extra-index-url https://download.pytorch.org/whl/cu128 \
            s3e==0.6.1 "numpy<2" torch==2.11.0+cu128 torchvision==0.26.0+cu128 \
            transformers==5.19.0 accelerate==1.15.0 pillow==12.3.0; \
    fi

WORKDIR /ws
COPY lab_skills_msgs src/lab_skills_msgs
COPY ros_bridge src/ros_bridge
COPY s3e_ros src/s3e_ros
COPY robot_adapter src/robot_adapter
RUN . /opt/ros/humble/setup.sh && colcon build && rm -rf build log \
    && echo "source /ws/install/setup.bash" >> /root/.bashrc
COPY launch launch

CMD ["bash", "-c", "source /ws/install/setup.bash && exec ros2 launch /ws/launch/janeway_ros.launch.py"]
