"""停止商城：先停控制方，再把全部业务与后端副本缩到 0，保留数据与集群。"""
from __future__ import annotations

from . import Environment, command_run, require, utc
from . import status
from .modes import stop_controllers


def stop_platform(env: Environment) -> dict:
    env.check_lease()
    before = status.snapshot(env)
    stop_controllers(env)
    workloads = list(env.business_services) + [volume["workload"] for volume in env.restore_volumes]
    for name in workloads:
        kind = "statefulset" if name == "orders-postgresql" else "deployment"
        env.cluster.scale(kind, name, 0, namespace=env.namespace)
    for name in workloads:
        kind = "statefulset" if name == "orders-postgresql" else "deployment"
        env.cluster.wait_workload(kind, name, namespace=env.namespace, replicas=0)
    reservation = int(env.params("fixed")["reservationReplicas"])
    env.cluster.scale("deployment", env.reservation, reservation, namespace=env.control_ns)
    env.cluster.wait_workload("deployment", env.reservation, namespace=env.control_ns, replicas=reservation)
    pvc = env.cluster.get("pvc", namespace=env.namespace)["items"]
    require({claim["metadata"]["name"] for claim in pvc} == {volume["claim"] for volume in env.restore_volumes},
            "Unexpected PVC set while stopping")
    require(all(claim["status"]["phase"] == "Bound" for claim in pvc), "PVCs are not bound after stop")
    nodes = env.cluster.nodes()
    nodes_ready = {node["metadata"]["name"]: any(
        condition["type"] == "Ready" and condition["status"] == "True"
        for condition in node["status"]["conditions"]) for node in nodes}
    require(all(nodes_ready.values()), "Not all nodes are Ready")
    active = [pod for pod in env.cluster.get("pods", namespace=env.namespace)["items"]
              if not pod["metadata"].get("deletionTimestamp")
              and pod["status"]["phase"] not in ("Succeeded", "Failed")]
    require(not active, "Business Pods are still active")
    require(env.cluster.get_optional("namespace", env.namespace), "Business namespace was removed")
    require(env.cluster.get_optional("namespace", env.control_ns), "Control namespace was removed")
    result = {
        "passed": True,
        "action": "stop-retail-workloads",
        "namespace": env.namespace,
        "modeBefore": before.get("mode"),
        "stoppedWorkloads": {name: {
            "desired": (env.cluster.get_optional(kind_of(name), name, env.namespace) or {}).get("spec", {}).get("replicas", 0),
            "ready": (env.cluster.get_optional(kind_of(name), name, env.namespace) or {}).get("status", {}).get("readyReplicas", 0),
        } for name in workloads},
        "activePods": len(active),
        "pvc": {claim["metadata"]["name"]: {
            "uid": claim["metadata"]["uid"],
            "volume": claim["spec"]["volumeName"],
            "phase": claim["status"]["phase"],
        } for claim in pvc},
        "nodesReady": nodes_ready,
        "namespaceRetained": True,
        "clusterRetained": True,
        "controlReservation": {"replicas": reservation},
        "state": env.state(),
        "note": "Workloads scaled to 0 with the platform API (lease held, ownership checked). "
                "Namespace, Services, ConfigMaps, PVC/PV and the cluster are untouched. "
                "Resume with: python -B -m cli deploy fixed",
        "checkedAt": utc().isoformat(),
    }
    env.state("stopped", mode="fixed", error=None, lastStopAt=result["checkedAt"])
    env.save("result", result)
    return result


def kind_of(name: str) -> str:
    return "statefulset" if name == "orders-postgresql" else "deployment"


def run() -> dict:
    return command_run("stop", lambda env: _run(env))


def _run(env: Environment) -> dict:
    with env.mutation():
        return stop_platform(env)
