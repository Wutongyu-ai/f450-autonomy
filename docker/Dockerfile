FROM ros:humble-ros-base-jammy
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
ENV DEBIAN_FRONTEND=noninteractive USER=root LANG=C.UTF-8
COPY config/python-constraints.txt /tmp/f450-python-constraints.txt
ENV PIP_CONSTRAINT=/tmp/f450-python-constraints.txt PIP_DEFAULT_TIMEOUT=30 PIP_RETRIES=1
RUN apt-get update && apt-get install -y --no-install-recommends \
    git ca-certificates curl sudo build-essential cmake ninja-build \
    python3-pip python3-colcon-common-extensions python3-rosdep \
    ros-humble-geometry-msgs ros-humble-launch-ros ros-humble-rosbag2 \
    libgl1-mesa-dri libegl1-mesa mesa-utils procps
WORKDIR /opt
RUN git init PX4-Autopilot && cd PX4-Autopilot && \
    git remote add origin https://github.com/PX4/PX4-Autopilot.git && \
    git fetch --depth 1 origin 54f0455ffcd755534539a7cf33a09a20bf71d29d && \
    git checkout --detach FETCH_HEAD && git submodule update --init --recursive --depth 1 -- \
    src/drivers/gps/devices src/lib/events/libevents src/lib/heatshrink/heatshrink \
    src/modules/mavlink/mavlink src/modules/uxrce_dds_client/Micro-XRCE-DDS-Client Tools/simulation/gz && \
    bash Tools/setup/ubuntu.sh --no-nuttx && \
    make -j2 px4_sitl_default && \
    cmake --build build/px4_sitl_default --target px4_gz_plugins -j2
RUN git init Micro-XRCE-DDS-Agent && cd Micro-XRCE-DDS-Agent && \
    git remote add origin https://github.com/eProsima/Micro-XRCE-DDS-Agent.git && \
    git fetch --depth 1 origin 73622810d984349b80bbac0ef55fc0b694d62222 && \
    git checkout --detach FETCH_HEAD && \
    cmake -S . -B build -DCMAKE_BUILD_TYPE=Release && \
    cmake --build build -j2 && cmake --install build && ldconfig
COPY . /project
WORKDIR /project
RUN python3 tools/check_schemas.py /opt/PX4-Autopilot src/px4_msgs && \
    source /opt/ros/humble/setup.bash && colcon build --base-paths src && \
    python3 tools/test.py && \
    mkdir -p /opt/build-manifest && \
    dpkg-query -W > /opt/build-manifest/dpkg.txt && \
    python3 -m pip freeze > /opt/build-manifest/pip.txt && \
    git -C /opt/PX4-Autopilot submodule status --recursive > /opt/build-manifest/px4-submodules.txt
ENV F450_SIMULATION_ONLY=1 ROS_DOMAIN_ID=45 ROS_LOCALHOST_ONLY=1 \
    HEADLESS=1 LIBGL_ALWAYS_SOFTWARE=1 F450_RUN_DIR=/results
ENTRYPOINT ["bash", "/project/scripts/run_sitl.sh"]
