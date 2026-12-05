"""autoscaler 模式：T03 单副本控制器 + SA/RBAC；未交付时必须在停旧控制方前失败。"""
from __future__ import annotations

import json
import re
from collections.abc import Mapping

from lib.config import load
from lib.kubernetes import quantity

from .. import Environment, OWNER, require
from . import assert_only_owner, reservation_replicas


def _config(env: Environment) -> Mapping[str, object]:
    config = env.platform.get("controller") if isinstance(env.platform, Mapping) else None
    require(isinstance(config, Mapping) and config.get("manifest"),
            "B2 dependency unavailable: T03 controller has not been delivered")
    return config


def check(env: Environment) -> Mapping[str, object]:
    """校验 T03 控制器清单、镜像、预算与单一写入方；通过前不得停止旧控制方。"""
    config = _config(env)
    path = env.deploy_dir / str(config["manifest"])
    require(path.is_file(), f"B2 manifest missing: {path}")
    obj = load(path)  # type: ignore[arg-type]
    require(obj.get("kind") == "Deployment" and obj["metadata"]["name"] == env.controller
            and obj["metadata"].get("namespace") == env.control_ns, "B2 identity mismatch")
    spec = obj["spec"]
    require(spec.get("replicas") == 1 and spec.get("strategy", {}).get("type") == "Recreate",
            "B2 must be a single Recreate process")
    containers = spec["template"]["spec"].get("containers", [])
    require(len(containers) == 1 and not spec["template"]["spec"].get("initContainers"),
            "B2 must contain one process container")
    container = containers[0]
    require(spec["template"]["spec"].get("serviceAccountName") == env.controller,
            "B2 must use its restricted ServiceAccount")
    require(container.get("command") == ["python", "-B", "-m", "autoscaler.main"]
            and container.get("args", [])[:1] == ["start"], "B2 must use its public start entrypoint")
    require("--config" in container.get("args", []), "B2 requires an explicit config")
    require(container.get("image") and ":latest" not in container["image"], "B2 requires a versioned image")
    resources = container.get("resources", {})
    for key, value in env.platform["controlRequests"].items():  # type: ignore[union-attr]
        require(quantity(resources.get("requests", {}).get(key, "0")) == quantity(value),
                "B2 must replace the same reserved requests")
    require(quantity(resources.get("limits", {}).get("memory", "0")) == quantity(env.platform["controlRequests"]["memory"]),  # type: ignore[index]
            "B2 requires its reserved memory limit")
    require(config.get("shutdownContract") == "SIGTERM-quiesce-before-exit", "B2 shutdown contract unacknowledged")
    require(re.fullmatch(r"sha256:[0-9a-f]{64}", str(config.get("imageId", ""))),
            "B2 requires a locked image config ID")
    for node in env.cluster_config["nodes"]:
        if node["role"] != "worker":
            continue
        image = json.loads(env.docker_run("exec", node["name"], "crictl", "inspecti", container["image"]))
        require(image["status"]["id"] == config["imageId"], "B2 image missing or changed on a worker")
    env.cluster.apply([obj], dry_run=True)
    return {"passed": True, "mode": "autoscaler", "controller": env.controller,
            "manifest": str(path.relative_to(env.deploy_dir)), "imageId": config["imageId"]}


def start(env: Environment) -> Mapping[str, object]:
    env.check_lease()
    controller = check(env)
    path = env.deploy_dir / str(_config(env)["manifest"])
    obj = load(path)  # type: ignore[arg-type]
    obj.setdefault("metadata", {}).setdefault("labels", {}).update(OWNER)
    env.cluster.scale("deployment", env.reservation, reservation_replicas(env, "autoscaler"), namespace=env.control_ns)
    env.cluster.wait_workload("deployment", env.reservation, namespace=env.control_ns)
    env.cluster.apply([obj], dry_run=False)
    env.cluster.wait_workload("deployment", env.controller, namespace=env.control_ns)
    return {**assert_only_owner(env, "autoscaler"), **controller}


def stop(env: Environment) -> Mapping[str, object]:
    env.check_lease()
    controller = env.cluster.get_optional("deployment", env.controller, env.control_ns)
    if controller:
        env.cluster.scale("deployment", env.controller, 0, namespace=env.control_ns)
        env.cluster.wait_workload("deployment", env.controller, namespace=env.control_ns, replicas=0)
    require(not env.cluster.workload_pods("deployment", env.controller, namespace=env.control_ns),
            "B2 shutdown not confirmed")
    return {"mode": "fixed", "controllerStopped": bool(controller)}


def status(env: Environment) -> Mapping[str, object]:
    controller = env.cluster.get_optional("deployment", env.controller, env.control_ns)
    pods = env.cluster.workload_pods("deployment", env.controller, namespace=env.control_ns) if controller else []
    return {"mode": "autoscaler", "params": env.params("autoscaler"),
            "controller": {
                "desired": controller["spec"].get("replicas") if controller else 0,
                "actual": controller.get("status", {}).get("replicas") if controller else 0,
                "ready": controller.get("status", {}).get("readyReplicas") if controller else 0,
                "pods": [pod["metadata"]["uid"] for pod in pods],
            }}
