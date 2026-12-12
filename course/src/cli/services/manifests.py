"""从商城渲染清单派生资源目录与摘要；不依赖部署流程。"""
from __future__ import annotations
import hashlib
import json
import re
from collections.abc import Mapping, Sequence
from lib.config import canonical_json, sha256_file
from . import ServiceError, require
from .state import is_business_deployment


def overlay_namespace(settings) -> str:
    """业务 namespace 的轻量派生：读 retail overlay kustomization.yaml 的 namespace 字段。

    与渲染结果同源（Catalog 要求渲染输出恰好一个 namespace），供只读命令免去整树渲染。
    """
    kustomization = settings.overlay / "kustomization.yaml"
    try:
        text = kustomization.read_text(encoding="utf-8")
    except OSError as error:
        raise ServiceError(
            f"Cannot read overlay kustomization: {kustomization}: {error}") from error
    match = re.search(r"^namespace:\s*(\S+)\s*$", text, flags=re.M)
    require(match, f"Overlay kustomization has no namespace field: {kustomization}")
    return match.group(1)


def render_raw(settings, cluster):
    require(sha256_file(settings.base_manifest) == settings.upstream["manifestSha256"],
            "Upstream manifest digest changed")
    items = cluster.render_kustomize(settings.overlay)
    require(items, "Kustomize rendered an empty manifest")
    return items


def _normalize_manifest(items: Sequence[Mapping]) -> list[Mapping]:
    """去掉服务端/客户端默认字段，保留探针、preStop、宽限期等生命周期配置。"""
    normalized = []
    for item in items:
        value = json.loads(json.dumps(item, ensure_ascii=False))
        value.pop("status", None)
        metadata = value.get("metadata") or {}
        for key in ("creationTimestamp", "resourceVersion", "uid", "generation",
                    "managedFields", "selfLink"):
            metadata.pop(key, None)
        annotations = metadata.get("annotations") or {}
        annotations.pop("kubectl.kubernetes.io/last-applied-configuration", None)
        if not annotations and "annotations" in metadata:
            metadata.pop("annotations")
        normalized.append(value)
    normalized.sort(key=lambda item: (
        str(item.get("kind", "")),
        str((item.get("metadata") or {}).get("namespace", "")),
        str((item.get("metadata") or {}).get("name", "")),
    ))
    return normalized


def manifest_sha256(items: Sequence[Mapping]) -> str:
    """渲染清单摘要；覆盖渲染后的全部字段。"""
    return hashlib.sha256(canonical_json(_normalize_manifest(items)).encode("utf-8")).hexdigest()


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
            if is_business_deployment({"kind": item["apiKind"], "spec": {"template": {"metadata": {"labels": item["labels"]}}}})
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


