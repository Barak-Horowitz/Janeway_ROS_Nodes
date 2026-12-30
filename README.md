# Janeway_ROS_Nodes

The ROS 2 side of Janeway: container 2, the Task Executive ROS Translator, of
[JANEWAY_ENVIRONMENT_STACK](https://github.com/Barak-Horowitz/JANEWAY_ENVIRONMENT_STACK).
Janeway (container 1) has no ROS; these nodes connect it to the robot and to the sensor,
on ROS 2 Humble. What each node sends and expects is in the stack's `CONTRACTS.md`, section 2.

## Packages

| Package | Nodes | What they do |
|---|---|---|
| `ros_bridge` | `bridge_node` | Janeway's telemetry WebSocket → `/eaas/events`, and each `state_plan` also → the latched `/eaas/plan`. `/eaas/execution_reports` → dispatcher `POST /executions`; `/eaas/state_updates` → monitor `POST /observe-state-update`. Janeway's violations stream → `/eaas/violations` |
| `robot_adapter` | `robot_adapter_node` | Translates PDDL actions to robot commands through the format in `lab_skills_msgs`, and confirms them to the dispatcher |
| `s3e_ros` | `s3e_node`, `belief_view_node` | The sensor: a belief every frame, state updates and uncontrollable ends. The belief view: belief vs truth on `:8090` |
| | `world_sim_node`, `robot_sim_node` | For the development loop without an environment: a simulated truth and a simulated robot |
| `lab_skills_msgs` | — | The robot action every environment provides (`/lab_skills/execute`). An environment copies this package unchanged |

`launch/janeway_ros.launch.py` starts the container's four nodes: the bridge, the robot
adapter, `s3e_node` and `belief_view`.

## The estimators

`s3e_node` estimates the state every `period` seconds with one of two estimators
(`s3e_ros/s3e_ros/estimators/`), picked by the config file:

| `S3E_CONFIG` | Estimator | Observes |
|---|---|---|
| `sim.yaml` (default) | `SimEstimator`: noise around the true state | `/sim/truth` |
| `s3e.yaml` | `S3EEstimator`: [S3E](https://github.com/CLAIR-LAB-TECHNION/s3e) asks a vision-language model one yes/no question per predicate | the cameras in `image_topics` |

**The questions S3E asks** are in `s3e_ros/config/query_templates/`, one file per
environment. For a new environment, add a file with one question per predicate of its PDDL
domain, and name it in `query_templates_file` in `s3e.yaml`.

S3E needs the image built with `--build-arg INSTALL_S3E=true` and an NVIDIA GPU. The model
(Qwen3.5-2B by default, 4.6 GB) is downloaded on the first start. The node starts estimating
once it is loaded and every camera has sent an image.

## Running it

**In the stack** (the normal way): `scripts/up.sh <env>` in JANEWAY_ENVIRONMENT_STACK builds
and starts this container next to Janeway and the environment. Add `--s3e` to use S3E.

**The container alone:**
```bash
docker build -t janeway-ros .
docker run --rm -e JANEWAY_HOST=<Janeway's host> -e ROS_DOMAIN_ID=<id> -p 8090:8090 janeway-ros
```
Over ROS 2 it reaches only peers on its Docker network with the same `ROS_DOMAIN_ID`; the
stack's `compose.yml` sets that up.

**On a ROS 2 install, without Docker** (development): build the four packages in a colcon
workspace, with the Python packages `websockets` (10 or later), `aiohttp`, `numpy` and
`Pillow` (and `s3e[hf]` for `s3e.yaml`):
```bash
mkdir -p <ws>/src && cd <ws>/src
ln -s <this repo>/{ros_bridge,s3e_ros,robot_adapter,lab_skills_msgs} .
cd .. && colcon build --symlink-install && source install/setup.bash
JANEWAY_HOST=localhost ros2 launch <this repo>/launch/janeway_ros.launch.py
```
Janeway's container must then publish ports 8000, 8002, 9000 and 9003.

**The simulated loop without an environment:** `ros2 launch ros_bridge bridge.launch.py`
and `ros2 launch s3e_ros sim.launch.py robot_sim:=true`. `world_sim` plays the world from
the plan, `robot_sim` confirms the commands. Janeway runs with `AGENT_MODE=forward` and
`ENABLE_ORACLE=0`.

## Settings

| Environment variable | Default | Effect |
|---|---|---|
| `JANEWAY_HOST` | `eaas` | Janeway's host: the bridge uses `ws://<host>:8002/ws`, `http://<host>:9000`, `http://<host>:9003` and `http://<host>:8000/violations` |
| `S3E_CONFIG` | `sim.yaml` | The file in `s3e_ros/config/` for `s3e_node` and `belief_view`: see The estimators |
| `HF_TOKEN` | unset | Optional: a Hugging Face token for downloading S3E's model |
| `ROS_DOMAIN_ID` | `0` | Must match the environment's |
| `FASTRTPS_DEFAULT_PROFILES_FILE` | unset | The stack sets it to its UDP-only Fast DDS profile |

| Config file | For |
|---|---|
| `s3e_ros/config/sim.yaml` | `s3e_node` and `belief_view`: the simulated estimator, frame period, noise, log folder, page port. Every parameter is read from it |
| `s3e_ros/config/s3e.yaml` | The same nodes with S3E: the model, the cameras, the frame period, the questions' file |
| `s3e_ros/config/query_templates/<env>.yaml` | The questions S3E asks, per environment |
| `robot_adapter/config/robot_adapter.yaml` | `item_arg`: the command argument that names the item |

The image installs these files when it is built: rebuild it after editing them.

**`bridge_node` parameters** (set by `janeway_ros.launch.py`, or `ros_bridge/launch/bridge.launch.py`):

| Parameter | Default | Description |
|---|---|---|
| `telemetry_ws_url` | `ws://localhost:8002/ws` | Janeway's telemetry WebSocket |
| `dispatcher_url` | `http://localhost:9000` | Janeway's dispatcher |
| `monitor_url` | `http://localhost:9003` | Janeway's causal link monitor |
| `violations_url` | `http://localhost:8000/violations` | Janeway's violations stream |
| `event_topic` | `/eaas/events` | Outbound telemetry messages |
| `violations_topic` | `/eaas/violations` | Outbound violations, replans and mission status |
| `report_topic` | `/eaas/execution_reports` | Inbound execution reports |
| `state_update_topic` | `/eaas/state_updates` | Inbound state updates |
| `plan_topic` | `/eaas/plan` | Latched (transient-local) `state_plan` messages |
| `reconnect_delay` | `3.0` | Seconds before reconnecting after the WebSocket drops |

## Checks

Inside the running container (`docker compose -f compose.yml exec janeway_ros bash` from the
stack's top directory):
```bash
ros2 action list                       # /lab_skills/execute, from the environment
ros2 topic echo /sim/truth             # the environment's truth (simulation, once a plan is sent)
ros2 topic echo --qos-durability transient_local --qos-reliability reliable --once /eaas/plan
```
