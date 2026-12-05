"""声明式部署入口：首次安装、已有环境恢复或切换模式。"""
from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from pathlib import Path

from lib.config import load, sha256_file
from lib.kubernetes import effective_requests, quantity

from . import (OWNER, REPO_ROOT, Environment, command_run, manifest_sha256,
               mode_name, require)
from . import images, probes, status
from .modes import (assert_only_owner, live_mode, metrics_available,
                    moderegistry, reservation_replicas, stop_controllers)

BACKENDS = ("carts-dynamodb", "checkout-redis", "orders-postgresql")


def _documents(text: str) -> list[Mapping]:
    decoder = json.JSONDecoder()
    result: list[Mapping] = []
    while text.strip():
        text = text.lstrip()
        obj, end = decoder.raw_decode(text)
        result.extend(obj["items"] if obj.get("kind") == "List" else [obj])
        text = text[end:]
    return result


def render(env: Environment) -> list[Mapping]:
    """渲染商城清单并注入镜像、副本、配额与配置摘要。"""
    manifest = env.deploy_dir / "base/kubernetes.yaml"
    require(sha256_file(manifest) == env.upstream["manifestSha256"], "Upstream manifest digest changed")
    yaml_text = env.run_logged(["kubectl", "kustomize", str(REPO_ROOT / str(env.config["overlay"]))])
    output = env.cluster.run(["create", "--dry-run=client", "--validate=false", "-f", "-", "-o", "json"],
                             stdin=yaml_text)
    items = _documents(output)
    settings = {(item["kind"], item["metadata"]["name"]): item.get("data", {})
                for item in items if item["kind"] in ("ConfigMap", "Secret")}
    image_map = {image["upstream"]: image["localRef"] for image in load(env.image_lock_path)["images"]}
    fixed = env.params("fixed")["replicas"]
    workloads = []
    for item in items:
        item["metadata"].setdefault("labels", {}).update(OWNER)
        if item["kind"] == "ResourceQuota" and env.config.get("businessQuota"):
            item["spec"]["hard"] = env.config["businessQuota"]
        if item["kind"] not in ("Deployment", "StatefulSet"):
            continue
        dependencies = []
        for container in item["spec"]["template"]["spec"]["containers"]:
            for ref in container.get("envFrom", []):
                for field, kind in (("configMapRef", "ConfigMap"), ("secretRef", "Secret")):
                    if field in ref:
                        key = (kind, ref[field]["name"])
                        dependencies.append([list(key), settings.get(key, {})])
        if dependencies:
            digest = hashlib.sha256(json.dumps(dependencies, sort_keys=True).encode()).hexdigest()
            item["spec"]["template"]["metadata"].setdefault("annotations", {})["course.retail/config-sha256"] = digest
        item["spec"]["replicas"] = int(fixed.get(item["metadata"]["name"], 1))
        workloads.append(item["metadata"]["name"])
        for container in item["spec"]["template"]["spec"]["containers"]:
            container["image"] = image_map[container["image"]]
            container["imagePullPolicy"] = "Never"
            resources = container.get("resources", {})
            require(resources.get("requests", {}).get("cpu") and resources.get("requests", {}).get("memory"),
                    f"{item['metadata']['name']}: CPU and memory requests are required")
    expected = set(env.business_services) | set(BACKENDS)
    require(set(workloads) == expected, "Rendered workload set changed")
    require(not any(item["metadata"]["name"] in ("catalog-mysql", "orders-rabbitmq", "catalog-db")
                    for item in items), "Removed dependencies reappeared")
    env.save("rendered", items)
    return items


def preflight(env: Environment, items: Sequence[Mapping]) -> dict:
    """部署前核对节点、归属、无 HPA、配额与单节点可放置性。"""
    nodes = env.validate_cluster()
    if env.cluster.get_optional("namespace", env.namespace):
        env.ensure_namespace(env.namespace)
        require(not env.cluster.get("hpa", namespace=env.namespace)["items"],
                "Active HPA: stop via the mode owner first")
    remaining = {}
    for node in nodes:
        if "node-role.kubernetes.io/control-plane" in node["metadata"].get("labels", {}):
            continue
        remaining[node["metadata"]["name"]] = [quantity(node["status"]["allocatable"][key]) for key in ("cpu", "memory")]
    for pod in env.cluster.get("pods", all_namespaces=True)["items"]:
        if pod["metadata"]["namespace"] == env.namespace or pod["status"]["phase"] in ("Succeeded", "Failed"):
            continue
        node_name = pod["spec"].get("nodeName")
        if node_name in remaining:
            requests = effective_requests(pod)
            for index, key in enumerate(("cpu", "memory")):
                remaining[node_name][index] -= requests[key]
    requested = []
    for item in items:
        if item["kind"] in ("Deployment", "StatefulSet"):
            containers = item["spec"]["template"]["spec"]["containers"]
            totals = [sum(quantity(container["resources"]["requests"][key]) for container in containers)
                      for key in ("cpu", "memory")]
            requested.append((item["metadata"]["name"], totals))
    total = [sum(value[index] for _, value in requested) for index in (0, 1)]
    quota = next(item for item in items if item["kind"] == "ResourceQuota")["spec"]["hard"]
    require(total[0] <= quantity(quota["requests.cpu"]) <= sum(value[0] for value in remaining.values()),
            "Shared CPU budget cannot fit")
    require(total[1] <= quantity(quota["requests.memory"]) <= sum(value[1] for value in remaining.values()),
            "Shared memory budget cannot fit")
    placement = {}
    for name, request in sorted(requested, key=lambda row: row[1][1], reverse=True):
        fits = [node for node, free in remaining.items() if all(free[index] >= request[index] for index in (0, 1))]
        require(fits, f"No worker can fit {name}")
        node = max(fits, key=lambda candidate: remaining[candidate][1])
        placement[name] = node
        remaining[node] = [remaining[node][index] - request[index] for index in (0, 1)]
    return env.save("preflight", {
        "passed": True,
        "baselineCpuMilli": int(total[0] * 1000),
        "baselineMemoryMi": int(total[1] / 1024**2),
        "quota": quota,
        "illustrativePlacement": placement,
        "note": "Placement is a feasibility check, not a scheduler reservation; "
                "existing PVC node affinity is checked by actual rollout.",
    })  # type: ignore[return-value]


def setup_platform(env: Environment, *, reservation: int = 1) -> dict:
    """确保 Metrics Server、控制预留、控制配额与 T03 所需的 SA/RBAC 存在。"""
    images.prepare_metrics(env)
    metric = env.platform["metrics"]  # type: ignore[index]
    path = env.deploy_dir / str(metric["manifest"])
    require(sha256_file(path) == metric["manifestSha256"], "Metrics manifest digest changed")
    ref = str(metric["image"])
    info = json.loads(env.docker_run("image", "inspect", ref))[0]
    local = "retail-course/metrics-server:v0.8.0-" + info["Id"].split(":")[1][:12]
    control_plane = [node["name"] for node in env.cluster_config["nodes"] if node["role"] == "control-plane"]
    objects = _documents(env.cluster.run([
        "create", "--dry-run=client", "--validate=false", "-f", str(path), "-o", "json",
    ]))
    for obj in objects:
        existing = env.cluster.get_optional(obj["kind"].lower(), obj["metadata"]["name"], obj["metadata"].get("namespace"))
        if existing:
            require(existing["metadata"].get("labels", {}).get("course.retail/managed-by") == "environment",
                    "Existing metrics component not owned by T01")
        if obj["kind"] == "Deployment":
            pod = obj["spec"]["template"]["spec"]
            pod["nodeSelector"] = {"kubernetes.io/hostname": control_plane[0]}
            pod["tolerations"] = [{"key": "node-role.kubernetes.io/control-plane",
                                   "operator": "Exists", "effect": "NoSchedule"}]
            container = pod["containers"][0]
            container["image"], container["imagePullPolicy"] = local, "Never"
            container["resources"]["requests"] = metric["requests"]
            container["args"] = [arg for arg in container["args"] if not arg.startswith("--metric-resolution=")]
            container["args"] += [f"--metric-resolution={metric['resolutionSeconds']}s"]
            if metric["insecureKubeletTls"]:
                container["args"].append("--kubelet-insecure-tls")
        obj["metadata"].setdefault("labels", {}).update(OWNER)
    env.save("metrics-rendered", {"apiVersion": "v1", "kind": "List", "items": objects})
    env.cluster.apply(objects, dry_run=False)
    env.cluster.wait_workload("deployment", "metrics-server", namespace="kube-system")

    reserve = env.platform["controlRequests"]  # type: ignore[index]
    name = env.reservation
    labels = {**OWNER, "app.kubernetes.io/name": name}
    control_objects = [
        {"apiVersion": "v1", "kind": "ResourceQuota",
         "metadata": {"name": "control-budget", "namespace": env.control_ns, "labels": OWNER},
         "spec": {"hard": {"requests.cpu": reserve["cpu"], "requests.memory": reserve["memory"]}}},
        {"apiVersion": "apps/v1", "kind": "Deployment",
         "metadata": {"name": name, "namespace": env.control_ns, "labels": labels},
         "spec": {"replicas": reservation, "strategy": {"type": "Recreate"},
                  "selector": {"matchLabels": {"app.kubernetes.io/name": name}},
                  "template": {"metadata": {"labels": labels}, "spec": {
                      "automountServiceAccountToken": False,
                      "affinity": {"nodeAffinity": {"requiredDuringSchedulingIgnoredDuringExecution": {
                          "nodeSelectorTerms": [{"matchExpressions": [
                              {"key": "node-role.kubernetes.io/control-plane", "operator": "DoesNotExist"}]}]}}},
                      "containers": [{"name": "reserve", "image": env.cluster_config["images"]["helper"],
                                      "imagePullPolicy": "Never", "command": ["sleep", "2147483647"],
                                      "resources": {"requests": reserve, "limits": {"memory": reserve["memory"]}}}]}}}},
    ]
    env.cluster.apply(control_objects, dry_run=False)
    env.cluster.wait_workload("deployment", name, namespace=env.control_ns)
    setup_b2_contract(env)
    env.cluster.wait_for("Metrics API ready", lambda: metrics_available(env), timeout=150)
    return env.save("platform", {"reservation": name, "requests": reserve, "metrics": {"localRef": local}})  # type: ignore[return-value]


def setup_b2_contract(env: Environment) -> dict:
    subject = {"kind": "ServiceAccount", "name": env.controller, "namespace": env.control_ns}
    targets = env.targets
    objects = [
        {"apiVersion": "v1", "kind": "ServiceAccount",
         "metadata": {"name": env.controller, "namespace": env.control_ns, "labels": OWNER}},
        {"apiVersion": "rbac.authorization.k8s.io/v1", "kind": "ClusterRole",
         "metadata": {"name": "retail-capacity-observer", "labels": OWNER},
         "rules": [
             {"apiGroups": [""], "resources": ["nodes", "pods"], "verbs": ["get", "list", "watch"]},
             {"apiGroups": ["apps"], "resources": ["deployments", "replicasets", "statefulsets"], "verbs": ["get", "list", "watch"]},
             {"apiGroups": ["metrics.k8s.io"], "resources": ["pods", "nodes"], "verbs": ["get", "list"]},
         ]},
        {"apiVersion": "rbac.authorization.k8s.io/v1", "kind": "ClusterRoleBinding",
         "metadata": {"name": "retail-capacity-observer", "labels": OWNER},
         "subjects": [subject],
         "roleRef": {"apiGroup": "rbac.authorization.k8s.io", "kind": "ClusterRole", "name": "retail-capacity-observer"}},
        {"apiVersion": "rbac.authorization.k8s.io/v1", "kind": "Role",
         "metadata": {"name": "retail-capacity-writer", "namespace": env.namespace, "labels": OWNER},
         "rules": [
             {"apiGroups": ["apps"], "resources": ["deployments/scale"], "resourceNames": targets,
              "verbs": ["get", "patch", "update"]},
             {"apiGroups": [""], "resources": ["events", "resourcequotas"], "verbs": ["get", "list", "watch"]},
         ]},
        {"apiVersion": "rbac.authorization.k8s.io/v1", "kind": "RoleBinding",
         "metadata": {"name": "retail-capacity-writer", "namespace": env.namespace, "labels": OWNER},
         "subjects": [subject],
         "roleRef": {"apiGroup": "rbac.authorization.k8s.io", "kind": "Role", "name": "retail-capacity-writer"}},
    ]
    for obj in objects:
        existing = env.cluster.get_optional(obj["kind"].lower(), obj["metadata"]["name"], obj["metadata"].get("namespace"))
        require(not existing or existing["metadata"].get("labels", {}).get("course.retail/managed-by") == "environment",
               "Foreign controller RBAC object")
    env.cluster.apply(objects, dry_run=False)
    return env.save("b2-contract", {
        "namespace": env.control_ns, "deployment": env.controller, "serviceAccount": env.controller,
        "businessNamespace": env.namespace, "targets": targets,
        "requests": env.platform["controlRequests"], "strategy": "Recreate", "replicas": 1,
        "entrypoint": ["python", "-B", "-m", "autoscaler.main", "start", "--config", "<container-config-path>"],
        "shutdownContract": "SIGTERM-quiesce-before-exit",
        "status": "RBAC/contract ready; real controller image, implementation and integration pending T03",
    })  # type: ignore[return-value]


def install_baseline(env: Environment, items: Sequence[Mapping]) -> dict:
    """先后端后业务地应用清单；DynamoDB 表只在缺失时创建。"""
    business = [item for item in items if item["kind"] == "Deployment"
                and item["metadata"]["name"] in env.business_services]
    infrastructure = [item for item in items if item not in business]
    env.log("Applying backends before business services")
    env.cluster.apply(infrastructure, dry_run=True)
    env.cluster.apply(infrastructure, dry_run=False)
    for volume in env.restore_volumes:
        env.cluster.wait_workload(volume["kind"], volume["workload"], namespace=env.namespace)
    probes.ensure_dynamodb_table(env)
    env.cluster.apply(business, dry_run=True)
    env.cluster.apply(business, dry_run=False)
    for name in env.business_services:
        env.cluster.wait_workload("deployment", name, namespace=env.namespace)
    return verify(env)


def verify(env: Environment) -> dict:
    pods = env.cluster.get("pods", namespace=env.namespace)["items"]
    pvc = env.cluster.get("pvc", namespace=env.namespace)["items"]
    deployments = env.cluster.get("deployment", namespace=env.namespace)["items"]
    stateful = env.cluster.get("statefulset", namespace=env.namespace)["items"]
    hpas = env.cluster.get("hpa", namespace=env.namespace)["items"]
    env.save("pods", pods)
    env.save("pvc", pvc)
    env.save("workloads", deployments + stateful)
    require(len(deployments) == 7 and len(stateful) == 1, "Unexpected workload set")
    require(len(pvc) == 3 and all(claim["status"]["phase"] == "Bound" for claim in pvc), "PVCs are not bound")
    active = [pod for pod in pods if not pod["metadata"].get("deletionTimestamp")
              and pod["status"]["phase"] not in ("Succeeded", "Failed")]
    require(len(active) >= 8 and all(
        any(condition["type"] == "Ready" and condition["status"] == "True"
            for condition in pod["status"].get("conditions", [])) for pod in active), "Pods are not all Ready")
    mode = live_mode(env)
    require(mode in ("fixed", "hpa", "autoscaler"), "Platform has incomplete or conflicting controller state")
    desired_total = 0
    fixed = env.params("fixed")["replicas"]
    hpa_params = env.params("hpa")
    for workload in deployments + stateful:
        name = workload["metadata"]["name"]
        desired = workload["spec"].get("replicas", 1)
        desired_total += desired
        if name in env.targets and mode != "fixed":
            require(hpa_params["minReplicas"] <= desired <= hpa_params["maxReplicas"],
                    "Target replicas outside shared bounds")
        elif name in env.business_services or name in BACKENDS:
            expected = int(fixed.get(name, 1))
            require(desired == expected, "Fixed replica allocation changed: " + name)
        status_obj = workload.get("status", {})
        require(status_obj.get("observedGeneration", 0) >= workload["metadata"]["generation"]
                and status_obj.get("replicas", 0) == desired
                and status_obj.get("readyReplicas", 0) == desired, "Workload has not converged: " + name)
    require(len(active) == desired_total, "Unexpected active Pods")
    if mode == "hpa":
        import cli.deploy.modes.hpa as hpa_mode
        expected_hpas = {item["metadata"]["name"]: item["spec"] for item in hpa_mode.objects(env)}
        for item in hpas:
            require(item["metadata"].get("labels", {}).get("course.retail/managed-by") == "environment",
                    "Unowned HPA")
            expected = expected_hpas.get(item["metadata"]["name"])
            require(expected is not None and all(item["spec"].get(key) == expected[key]
                                                 for key in ("scaleTargetRef", "minReplicas", "maxReplicas", "metrics", "behavior")),
                    "HPA configuration drift")
    return env.save("verify-result", {
        "passed": True, "namespace": env.namespace, "readyPods": len(active),
        "boundPVCs": len(pvc), "hpaCount": len(hpas), "businessServices": env.business_services,
        "mode": mode,
        "metricsApiInstalled": bool(env.cluster.apiservice("v1beta1.metrics.k8s.io")),
    })  # type: ignore[return-value]


def _mode_objects(env: Environment, mode: str) -> list[Mapping]:
    if mode == "hpa":
        import cli.deploy.modes.hpa as hpa_mode
        return list(hpa_mode.objects(env))
    if mode == "autoscaler":
        config = env.platform.get("controller")
        if isinstance(config, Mapping) and config.get("manifest"):
            return [load(env.deploy_dir / str(config["manifest"]))]  # type: ignore[list-item]
    return []


def switch(env: Environment, target: str) -> dict:
    """停旧控制方、应用固定基线并启动目标模式；调用方必须已持有 Lease。"""
    target = mode_name(target)
    before = status.snapshot(env)
    require(before.get("mode") not in ("restoring", "restore-failed"), "Restore must complete before enabling controllers")
    module = moderegistry()[target]
    module.check(env)
    render_items = render(env)
    env.save("mode-before", before)
    env.state("switching", requestedMode=target, error=None)
    try:
        stop_controllers(env)
        preflight(env, render_items)
        install_baseline(env, render_items)
        module.start(env)
        env.state("ready", mode=target, error=None)
        after = status.snapshot(env)
        assert_only_owner(env, target)
        return env.save("mode-after", {"passed": True, **after})  # type: ignore[return-value]
    except Exception as error:
        env.state("switch-failed", error=str(error))
        raise


def run(*, mode: str = "fixed", smoke: bool = False) -> dict:
    return command_run("deploy", lambda env: _run(env, mode=mode, smoke=smoke))


def _run(env: Environment, *, mode: str, smoke: bool) -> dict:
    target = mode_name(mode)
    with env.mutation():
        env.validate_cluster()
        saved = env.state()
        require(saved.get("phase") not in ("restoring", "restore-failed"),
                "Restore must complete before deploying")
        current = live_mode(env)
        images.prepare(env)
        target_reservation = reservation_replicas(env, target)
        if current == "missing":
            env.ensure_namespace(env.namespace)
            setup_platform(env, reservation=target_reservation)
            items = render(env)
            preflight(env, items)
            install_baseline(env, items)
            moderegistry()["fixed"].start(env)
            if target != "fixed":
                switch(env, target)
        else:
            setup_platform(env, reservation=target_reservation)
            if target != current:
                switch(env, target)
            elif target == "fixed":
                items = render(env)
                preflight(env, items)
                install_baseline(env, items)
                moderegistry()["fixed"].start(env)
            else:
                moderegistry()[target].check(env)
                assert_only_owner(env, target)
        verification = verify(env)
        require(live_mode(env) == target, f"Requested controller ownership not established: {live_mode(env)}")
        fixed_items = render(env)
        mode_items = _mode_objects(env, target)
        manifest_hash = manifest_sha256(list(fixed_items) + list(mode_items))
        version = env.version_info()
        params_hash = env.params_sha256(target)
        env.save("rendered-manifest", {"sha256": manifest_hash, "items": list(fixed_items) + list(mode_items)})
        budget = status.budget_snapshot(env)
        shopping = None
        if smoke:
            require(target in ("fixed", "hpa"), "--smoke requires fixed or hpa mode")
            require(live_mode(env) == target, "Shopping smoke requires a stable mode")
            shopping = probes.smoke(env)
        payload = {
            "mode": target,
            "version": version["version"],
            "digest": version["digest"],
            "images": version["images"],
            "paramsSha256": params_hash,
            "manifestSha256": manifest_hash,
            "evidence": env.evidence_rel(),
            "verification": verification,
            "budget": budget,
            "smoke": shopping,
        }
        env.state("ready", mode=target, error=None, version=payload["version"],
                  digest=payload["digest"], paramsSha256=params_hash, manifestSha256=manifest_hash)
        env.save("result", {"passed": True, **payload})
        return payload
