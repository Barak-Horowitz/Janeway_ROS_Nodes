"""Reading node parameters from the YAML config (``config/sim.yaml``, ``config/s3e.yaml``).

The nodes are created with ``automatically_declare_parameters_from_overrides``,
so every parameter in the node's YAML section is declared; there are no
defaults in code.  A missing required parameter is an error that names it.
"""

import os

import yaml
from ament_index_python.packages import get_package_share_directory
from rclpy.node import Node


def required(node: Node, name: str):
    """The value of a parameter that must be in the config."""
    if not node.has_parameter(name):
        raise RuntimeError(
            f"{node.get_name()}: parameter '{name}' is missing from the config file "
            f"(see s3e_ros/config/)"
        )
    return node.get_parameter(name).value


def optional_map(node: Node, prefix: str) -> dict:
    """A YAML map under ``prefix`` as ``{key: value}``; empty if absent.

    E.g. ``mu_overrides: {robot1.holding: 2.0}`` gives ``{"robot1.holding": 2.0}``.
    """
    return {key: parameter.value
            for key, parameter in node.get_parameters_by_prefix(prefix).items()}


def load_query_templates(file_name: str) -> dict:
    """An environment's ``{predicate: question}`` map for S3E.

    ``file_name`` is a file in the package's ``config/query_templates/``, or an
    absolute path.
    """
    # os.path.join returns file_name itself when it is absolute.
    path = os.path.join(
        get_package_share_directory("s3e_ros"), "config", "query_templates", file_name)
    with open(path, encoding="utf-8") as file:
        templates = yaml.safe_load(file)
    if not isinstance(templates, dict) or not all(
            isinstance(name, str) and isinstance(question, str)
            for name, question in templates.items()):
        raise ValueError(f"{path} must map each predicate to its question")
    return templates
