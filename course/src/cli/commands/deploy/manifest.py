"""商城清单渲染与对象目录：K8s YAML 是唯一真源，集合与卷映射从这里派生。"""
from __future__ import annotations

import copy
import hashlib
import json
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING

from lib.config import load, sha256_file

from . import OWNER, require

if TYPE_CHECKING:
    from . import Environment


def documents(text: str) -> list[Mapping]:
    """解析 kubectl 输出的单 JSON 或多 JSON 对象流。"""
    decoder = json.JSONDecoder()
    result: list[Mapping] = []
    while text.strip():
        text = text.lstrip()
        obj, end = decoder.raw_decode(text)
        result.extend(obj["items"] if obj.get("kind") == "List" else [obj])
        text = text[end:]
    return result


def render_raw(env: "Environment") -> list[Mapping]:
    """Kustomize 渲染原始清单；不注入镜像、副本或最终摘要。"""
    require(sha256_file(env.base_manifest) == env.upstream["manifestSha256"],
            "Upstream manifest digest changed")
    yaml_text = env.run_logged(["kubectl", "kustomize", str(env.overlay)])
    output = env.cluster.run(
        ["create", "--dry-run=client", "--validate=false", "-f", "-", "-o", "json"],
        stdin=yaml_text,
    )
    items = documents(output)
    require(items, "Kustomize rendered an empty manifest")
    return items


class Catalog:
    """从渲染清单派生的商城对象目录；不修改原始 items。"""

    def __init__(self, items: Sequence[Mapping]) -> None:
        self.items = list(items)
        self.namespace = self._namespace()
        self.quota = self._quota()
        self.workloads = self._workloads()
        names = [item["name"] for item in self.workloads]
        require(len(names) == len(set(names)), "Duplicate workload names in rendered manifest")
        self.workload_names = set(names)
        self.deployment_count = sum(1 for item in self.workloads if item["kind"] == "deployment")
        self.statefulset_count = sum(1 for item in self.workloads if item["kind"] == "statefulset")
        self.business_services = [
            item["name"] for item in self.workloads
            if item["apiKind"] == "Deployment"
            and item["labels"].get("app.kubernetes.io/component") == "service"
        ]
        require(self.business_services, "No business Deployments found in rendered manifest")
        self.baseline_replicas = {item["name"]: item["replicas"] for item in self.workloads}
        self.restore_volumes = self._restore_volumes()
        self.container_images = self._container_images()

    def _namespace(self) -> str:
        namespaces = {item["metadata"].get("namespace") for item in self.items
                      if item["metadata"].get("namespace")}
        require(len(namespaces) == 1,
                f"Rendered manifest must use exactly one namespace, got {sorted(namespaces)}")
        namespace = next(iter(namespaces))
        namespaces_objects = [item for item in self.items if item.get("kind") == "Namespace"]
        if namespaces_objects:
            require(namespaces_objects[0]["metadata"]["name"] == namespace,
                    "Namespace object name does not match rendered namespace")
        return str(namespace)

    def _quota(self) -> Mapping:
        quotas = [item for item in self.items if item.get("kind") == "ResourceQuota"]
        require(len(quotas) == 1,
                f"Rendered manifest must contain exactly one ResourceQuota, got {len(quotas)}")
        return quotas[0]

    def _workloads(self) -> list[dict]:
        workloads = []
        for item in self.items:
            if item.get("kind") not in ("Deployment", "StatefulSet"):
                continue
            spec = item.get("spec") or {}
            template = spec.get("template") or {}
            labels = ((template.get("metadata") or {}).get("labels") or {})
            containers = ((template.get("spec") or {}).get("containers") or [])
            require(containers, f"{item['metadata']['name']}: workload has no containers")
            workloads.append({
                "kind": item["kind"].lower(),
                "apiKind": item["kind"],
                "name": item["metadata"]["name"],
                "replicas": int(spec.get("replicas", 1)),
                "labels": labels,
            })
        require(workloads, "Rendered manifest has no Deployments or StatefulSets")
        return workloads

    def _restore_volumes(self) -> list[Mapping[str, str]]:
        result: list[Mapping[str, str]] = []
        for item in self.items:
            if item.get("kind") not in ("Deployment", "StatefulSet"):
                continue
            spec = item.get("spec") or {}
            pod = ((spec.get("template") or {}).get("spec") or {})
            claims = [
                volume["persistentVolumeClaim"]["claimName"]
                for volume in pod.get("volumes", [])
                if "persistentVolumeClaim" in volume
            ]
            require(len(claims) <= 1,
                    f"{item['metadata']['name']}: expected at most one PVC volume, got {len(claims)}")
            for claim in claims:
                result.append({
                    "claim": claim,
                    "kind": item["kind"].lower(),
                    "workload": item["metadata"]["name"],
                })
        return result

    def _container_images(self) -> list[Mapping[str, str]]:
        result: list[Mapping[str, str]] = []
        names: set[str] = set()
        for item in self.items:
            if item.get("kind") not in ("Deployment", "StatefulSet"):
                continue
            spec = item.get("spec") or {}
            pod = ((spec.get("template") or {}).get("spec") or {})
            for container in pod.get("containers", []):
                name = str(container["name"])
                image = str(container.get("image", ""))
                require(image, f"{item['metadata']['name']}/{name}: container image is required")
                require(name not in names, f"Duplicate container image name: {name}")
                names.add(name)
                result.append({
                    "name": name,
                    "image": image,
                    "workload": item["metadata"]["name"],
                })
        require(result, "Rendered manifest has no container images")
        return result

    def require_targets(self, targets: Sequence[str]) -> None:
        missing = sorted(set(targets) - set(self.business_services))
        require(not missing, "Scaling targets are not business services: " + ", ".join(missing))


def render(env: "Environment") -> list[Mapping]:
    """在原始清单上注入镜像、目标副本、归属标签与配置摘要。"""
    catalog = env.catalog()
    catalog.require_targets(env.targets)
    fixed = env.params("fixed").get("replicas")
    require(isinstance(fixed, dict), "fixed: replicas must be an object")
    require(set(fixed) == set(env.targets),
            "fixed: replicas must list exactly the registered targets")
    items = copy.deepcopy(catalog.items)
    settings = {(item["kind"], item["metadata"]["name"]): item.get("data", {})
                for item in items if item["kind"] in ("ConfigMap", "Secret")}
    lock = load(env.image_lock_path)
    image_map = {image["name"]: image["localRef"] for image in lock["images"]}
    workloads = []
    for item in items:
        item["metadata"].setdefault("labels", {}).update(OWNER)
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
            item["spec"]["template"]["metadata"].setdefault("annotations", {})[
                "course.retail/config-sha256"] = digest
        name = item["metadata"]["name"]
        if name in env.targets:
            item["spec"]["replicas"] = int(fixed[name])
        workloads.append(name)
        for container in item["spec"]["template"]["spec"]["containers"]:
            container_name = str(container["name"])
            require(container_name in image_map,
                    f"{name}: no images.lock entry for container {container_name}")
            container["image"] = image_map[container_name]
            container["imagePullPolicy"] = "Never"
            resources = container.get("resources", {})
            require(resources.get("requests", {}).get("cpu") and resources.get("requests", {}).get("memory"),
                    f"{name}: CPU and memory requests are required")
    require(set(workloads) == catalog.workload_names, "Rendered workload set changed")
    require(not any(item["metadata"]["name"] in ("catalog-mysql", "orders-rabbitmq", "catalog-db")
                    for item in items), "Removed dependencies reappeared")
    env.save("rendered", items)
    return items
