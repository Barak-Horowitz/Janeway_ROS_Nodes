"""The robot adapter: translates PDDL actions to robot commands through the
format in lab_skills_msgs, and confirms them to the dispatcher.

Runs with Janeway's ``AGENT_MODE=forward``, where the local agent forwards each
command as a ``command`` telemetry message instead of confirming it.  Exactly
one confirmer must run: never with the default agent or ``robot_sim_node``.

Subscribes:
  /eaas/plan               (latched) state_plan: which events are action starts and ends.
  /eaas/events             telemetry: acts on ``command`` messages only.
Publishes:
  /eaas/execution_reports  ``{event, execution_time, is_controllable: true}``
                           (the bridge POSTs it to the dispatcher).
  /robot_adapter/results   each goal's result, for debugging.
Action client:
  /lab_skills/execute      lab_skills_msgs/action/ExecuteAction

An action's start sends the goal ``(<activity name> <item>)``, the item being
the command's ``item_arg`` argument (config/robot_adapter.yaml), and is
confirmed when the robot accepts the goal.  A controllable end is confirmed
when that action's goal has succeeded.  Any other command (``start``, ``end``,
``end-goal``) is confirmed at once.  Uncontrollable ends are never commanded:
the sensor reports them.  A rejected or failed goal is only logged.
All times are wall-clock epoch seconds (``time.time()``), the dispatcher's clock.
"""

import json
import time

import rclpy
from action_msgs.msg import GoalStatus
from lab_skills_msgs.action import ExecuteAction
from rclpy.action import ActionClient
from rclpy.node import Node
from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy
from std_msgs.msg import String

from s3e_ros.config import required
from s3e_ros.plan_model import parse_state_plan

ACTION_SERVER = "/lab_skills/execute"

# Must match the bridge's latched plan publisher (transient-local).
PLAN_QOS = QoSProfile(depth=1, durability=DurabilityPolicy.TRANSIENT_LOCAL,
                      reliability=ReliabilityPolicy.RELIABLE)


class RobotAdapterNode(Node):
    def __init__(self):
        super().__init__("robot_adapter", automatically_declare_parameters_from_overrides=True)
        self._item_arg = str(required(self, "item_arg"))

        self._actions_by_start_event = None   # None until the first plan
        self._actions_by_end_event = {}
        self._unsent_goals = []                # [(start event, goal)] while no action server
        self._succeeded = set()                # start events whose goal succeeded
        self._waiting_ends = {}                # {start event: controllable end event}
        self._server_ready = None

        self._report_publisher = self.create_publisher(String, "/eaas/execution_reports", 10)
        self._result_publisher = self.create_publisher(String, "/robot_adapter/results", 10)
        self._client = ActionClient(self, ExecuteAction, ACTION_SERVER)
        self.create_subscription(String, "/eaas/plan", self._on_plan, PLAN_QOS)
        self.create_subscription(String, "/eaas/events", self._on_event, 10)
        self.create_timer(1.0, self._send_goals)
        self.get_logger().info(f"Robot adapter ready: item argument '{self._item_arg}'")

    def _on_plan(self, msg: String):
        plan = parse_state_plan(json.loads(msg.data).get("data") or {})
        if plan.resume and self._actions_by_start_event is not None:
            # Replan: keep the old plan's actions too, for actions in progress.
            self._actions_by_start_event.update(plan.actions_by_start_event)
            self._actions_by_end_event.update(plan.actions_by_end_event)
        else:
            self._actions_by_start_event = dict(plan.actions_by_start_event)
            self._actions_by_end_event = dict(plan.actions_by_end_event)
            self._unsent_goals.clear()
            self._succeeded.clear()
            self._waiting_ends.clear()
        self.get_logger().info(
            f"Plan {'resumed' if plan.resume else 'fresh'}: "
            f"{len(plan.actions_by_start_event)} actions")

    def _on_event(self, msg: String):
        try:
            payload = json.loads(msg.data)
        except json.JSONDecodeError:
            return
        if payload.get("type") != "command":
            return
        data = payload.get("data") or {}
        event = data.get("event")
        if not event:
            return
        if self._actions_by_start_event is None:
            self.get_logger().error(f"{event}: commanded before any plan arrived; not confirmed")
            return

        if event in self._actions_by_start_event:
            self._start_action(event, data)
        elif event in self._actions_by_end_event:
            action = self._actions_by_end_event[event]
            if action.uncontrollable:
                self.get_logger().error(f"{event}: an uncontrollable end was commanded; ignored")
            elif action.start_event in self._succeeded:
                self._confirm(event)
            else:
                self._waiting_ends[action.start_event] = event
        else:
            self._confirm(event)

    def _start_action(self, event: str, data: dict):
        args = {arg.get("name"): arg.get("value") for arg in data.get("activity_args") or []}
        name = data.get("activity_name")
        if not name or self._item_arg not in args:
            self.get_logger().error(
                f"{event}: needs an activity name and a '{self._item_arg}' argument, "
                f"got {name!r} {args}; not sent")
            return
        goal = ExecuteAction.Goal()
        goal.action = f"({name.lower()} {args[self._item_arg]})"
        self._unsent_goals.append((event, goal))
        self._send_goals()

    def _send_goals(self):
        ready = self._client.server_is_ready()
        if ready != self._server_ready:
            self._server_ready = ready
            if ready:
                self.get_logger().info(f"Action server {ACTION_SERVER} is up")
            else:
                self.get_logger().warning(f"No action server {ACTION_SERVER}; waiting for it")
        if not ready:
            return
        while self._unsent_goals:
            event, goal = self._unsent_goals.pop(0)
            self.get_logger().info(f"{event}: sending {goal.action}")
            future = self._client.send_goal_async(
                goal, feedback_callback=lambda feedback, event=event: self.get_logger().info(
                    f"{event}: {feedback.feedback.phase}"))
            future.add_done_callback(
                lambda future, event=event, action=goal.action:
                    self._on_goal_response(event, action, future))

    def _on_goal_response(self, event: str, action: str, future):
        handle = future.result()
        if not handle.accepted:
            self.get_logger().error(f"{event}: the robot rejected {action}; not confirmed")
            return
        self._confirm(event)
        handle.get_result_async().add_done_callback(
            lambda future: self._on_result(event, action, future))

    def _on_result(self, event: str, action: str, future):
        response = future.result()
        result = response.result
        succeeded = response.status == GoalStatus.STATUS_SUCCEEDED and result.success
        _publish(self._result_publisher, {
            "event": event, "action": action, "status": response.status,
            "success": result.success, "message": result.message, "held": result.held,
        })
        if not succeeded:
            self.get_logger().error(
                f"{event}: {action} failed (status {response.status}): {result.message}")
            return
        self.get_logger().info(f"{event}: {action} succeeded: {result.message}")
        self._succeeded.add(event)
        end_event = self._waiting_ends.pop(event, None)
        if end_event:
            self._confirm(end_event)

    def _confirm(self, event: str):
        _publish(self._report_publisher,
                 {"event": event, "execution_time": time.time(), "is_controllable": True})
        self.get_logger().info(f"Confirmed {event}")


def _publish(publisher, payload):
    msg = String()
    msg.data = json.dumps(payload)
    publisher.publish(msg)


def main(args=None):
    rclpy.init(args=args)
    node = RobotAdapterNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == "__main__":
    main()
