"""部署命令共用的环境上下文：配置、路径、证据、集群与 Docker 访问。"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from lib.config import (canonical_json, load, params_sha256, require_keys,
                        require_mapping, sha256_bytes, sha256_file)
from lib.kubernetes import Cluster, KubernetesError, quantity
from lib.storage import write_json_atomic

REPO_ROOT = Path(__file__).resolve().parents[4]
COURSE_ROOT = Path(__file__).resolve().parents[3]
SRC_ROOT = Path(__file__).resolve().parents[2]
OWNER = {"course.retail/managed-by": "environment"}
MODE_ALIASES = {
    "fixed": "fixed",
    "hpa": "hpa",
    "autoscaler": "autoscaler",
    "B0": "fixed",
    "B1": "hpa",
    "B2": "autoscaler",
}
MODES = ("fixed", "hpa", "autoscaler")


class DeploymentError(RuntimeError):
    """平台操作失败；由 CLI 转成结构化错误。"""


def utc() -> datetime:
    return datetime.now(timezone.utc)


def require(condition: object, message: str) -> None:
    if not condition:
        raise DeploymentError(message)


def command_run(command: str, function):
    """构造 Environment 并执行；最终结果与失败都写规范 result.json。"""
    env = Environment(command)
    try:
        result = function(env)
        if isinstance(result, dict):
            if "evidence" not in result:
                result["evidence"] = env.evidence_rel()
            if "version" not in result:
                try:
                    info = env.version_info()
                except Exception:
                    pass
                else:
                    result.setdefault("version", info["version"])
                    result.setdefault("digest", info["digest"])
            env.save_result(result)
        return result
    except Exception as error:
        try:
            error.evidence = env.evidence_rel()  # type: ignore[attr-defined]
            env.save_result({"passed": False, "error": str(error), "evidence": env.evidence_rel()})
        except Exception:
            pass
        raise


def mode_name(value: str) -> str:
    try:
        return MODE_ALIASES[value]
    except KeyError as error:
        raise DeploymentError(f"Unknown mode: {value}") from error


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
    return sha256_bytes(canonical_json(_normalize_manifest(items)).encode("utf-8"))


class Environment:
    """一次命令运行的外部依赖、派生事实与证据目录。"""

    def __init__(self, command: str, config_path: Path | None = None) -> None:
        self.command = command
        self.config_path = (config_path or REPO_ROOT / "course/deploy/index.json").resolve()
        self.deploy_dir = self.config_path.parent
        self.config = load(self.config_path)
        require_keys(self.config, (
            "clusterConfig", "localConfig", "retail", "lab", "control",
        ), where=str(self.config_path))

        self.cluster_config_path = self.resolve(self.config["clusterConfig"])
        self.cluster_config = load(self.cluster_config_path)
        require_keys(self.cluster_config, (
            "docker", "cluster", "kind", "images", "nodes", "budget", "workspace", "timeouts",
        ), where=str(self.cluster_config_path))

        self.local_path = self.resolve(self.config["localConfig"])
        self.local = load(self.local_path)
        require_keys(self.local, ("evidenceDir",), where=str(self.local_path))
        require(isinstance(self.local["evidenceDir"], str), "local.evidenceDir must be a string")

        retail = require_mapping(self.config["retail"], where=str(self.config_path) + ": retail")
        require_keys(retail, ("base", "overlay", "upstreamLock", "imagesLock"),
                     where=str(self.config_path) + ": retail")
        self.base_manifest = self.resolve(retail["base"])
        self.overlay = self.resolve(retail["overlay"])
        self.image_lock_path = self.resolve(retail["imagesLock"])
        self.upstream = load(self.resolve(retail["upstreamLock"]))
        require_keys(self.upstream, ("tag", "manifestSha256"),
                     where=str(self.resolve(retail["upstreamLock"])))

        lab = require_mapping(self.config["lab"], where=str(self.config_path) + ": lab")
        require_keys(lab, ("controlPlane", "metrics"), where=str(self.config_path) + ": lab")
        self.control_plane_path = self.resolve(lab["controlPlane"])
        self._control_plane = load(self.control_plane_path)
        require_keys(self._control_plane, (
            "controlNamespace", "controlQuotaName", "reservationDeployment",
            "controllerDeployment", "stateConfigMap", "leaseName", "leaseSeconds",
            "renewSeconds", "controlRequests", "controller",
        ), where=str(self.control_plane_path))
        self.metrics_path = self.resolve(lab["metrics"])
        self._metrics = load(self.metrics_path)
        require_keys(self._metrics, (
            "version", "manifest", "manifestUrl", "manifestSha256", "image",
            "requests", "resolutionSeconds", "insecureKubeletTls",
        ), where=str(self.metrics_path))

        control = require_mapping(self.config["control"], where=str(self.config_path) + ": control")
        require_keys(control, ("targets", "params"), where=str(self.config_path) + ": control")
        self.targets_path = self.resolve(control["targets"])
        targets_config = load(self.targets_path)
        require_keys(targets_config, ("services",), where=str(self.targets_path))
        services = targets_config["services"]
        require(isinstance(services, list) and services
                and all(isinstance(item, str) and item for item in services),
                "control/targets.json: services must be a non-empty string list")
        require(len(set(services)) == len(services),
                "control/targets.json: duplicate services")
        self._targets = list(services)
        self._control_params = require_mapping(control["params"],
                                               where=str(self.config_path) + ": control.params")
        require_keys(self._control_params, ("fixed", "hpa", "autoscaler"),
                     where=str(self.config_path) + ": control.params")

        stamp = utc().strftime("%Y%m%dT%H%M%S%fZ")
        slug = command.replace(" ", "-")
        self.evidence = self.resolve(self.local["evidenceDir"]) / f"{stamp}-{slug}"
        self.evidence.mkdir(parents=True)
        self.context = "kind-" + str(self.cluster_config["cluster"]["name"])
        self.kubeconfig_path = COURSE_ROOT / str(self.cluster_config["workspace"]["stateDir"]) / "private/kubeconfig"
        self.kind_binary = COURSE_ROOT / str(self.cluster_config["kind"]["binary"])
        self.docker = ["docker", "--context", str(self.cluster_config["docker"]["context"])]
        self.env = dict(os.environ, DOCKER_CONTEXT=str(self.cluster_config["docker"]["context"]))
        self.seq = 0
        self._log_lock = threading.Lock()
        self._lease = None
        self._catalog = None
        self.cluster = Cluster(
            kubeconfig=self.kubeconfig_path,
            context=self.context,
            request_timeout_seconds=30,
            operation_timeout_seconds=float(self.cluster_config["timeouts"].get("readySeconds", 90)),
            trace=self._trace,
        )

    # ------------------------------------------------------------------ 基本属性
    def resolve(self, path: object) -> Path:
        """解析相对 index.json 的路径。"""
        return (self.deploy_dir / str(path)).resolve()

    @property
    def namespace(self) -> str:
        return self.catalog().namespace

    @property
    def control_plane(self) -> Mapping[str, object]:
        return self._control_plane

    @property
    def metrics_config(self) -> Mapping[str, object]:
        return self._metrics

    @property
    def control_ns(self) -> str:
        return str(self._control_plane["controlNamespace"])

    @property
    def reservation(self) -> str:
        return str(self._control_plane["reservationDeployment"])

    @property
    def controller(self) -> str:
        return str(self._control_plane["controllerDeployment"])

    @property
    def targets(self) -> list[str]:
        return list(self._targets)

    def params(self, mode: str) -> Mapping[str, object]:
        name = mode_name(mode)
        path = self.resolve(self._control_params[name])
        return load(path)

    def catalog(self):
        """渲染后的商城对象目录；缓存一次，供命令派生集合与卷映射。"""
        if self._catalog is None:
            from . import manifest
            self._catalog = manifest.Catalog(manifest.render_raw(self))
        return self._catalog

    @property
    def business_services(self) -> list[str]:
        return self.catalog().business_services

    @property
    def workloads(self) -> list[Mapping[str, object]]:
        return self.catalog().workloads

    @property
    def restore_volumes(self) -> list[Mapping[str, str]]:
        return self.catalog().restore_volumes

    @property
    def container_images(self) -> list[Mapping[str, str]]:
        return self.catalog().container_images

    @property
    def quota(self) -> Mapping:
        return self.catalog().quota

    @property
    def baseline_replicas(self) -> Mapping[str, int]:
        return self.catalog().baseline_replicas

    def evidence_rel(self) -> str:
        return str(self.evidence.relative_to(REPO_ROOT))

    def log(self, message: str) -> None:
        print(message, file=sys.stderr, flush=True)

    # ------------------------------------------------------------------ 日志与证据
    def _trace(self, args: Sequence[str], stdout: str, stderr: str, code: int) -> None:
        label = Path(args[0]).stem if args else "command"
        with self._log_lock:
            self.seq += 1
            sequence = self.seq
        text = [f"$ {' '.join(str(a) for a in args)}", stdout, stderr, f"[exit {code}]"]
        (self.evidence / f"{sequence:03d}-{label}.log").write_text("\n".join(text), encoding="utf-8")

    def run_logged(self, args: Sequence[str], *, stdin: str | None = None,
                   timeout: float = 120, env: Mapping[str, str] | None = None) -> str:
        """执行 docker/kind 等宿主命令并写入证据日志。"""
        label = Path(str(args[0])).stem if args else "command"
        with self._log_lock:
            self.seq += 1
            sequence = self.seq
        log = self.evidence / f"{sequence:03d}-{label}.log"
        try:
            result = subprocess.run(
                [str(a) for a in args], input=stdin, capture_output=True, text=True,
                encoding="utf-8", timeout=timeout, env=dict(env or self.env),
            )
        except subprocess.TimeoutExpired as error:
            log.write_text(f"$ {' '.join(str(a) for a in args)}\n[timeout after {timeout}s]\n", encoding="utf-8")
            raise DeploymentError(f"Command timed out; see {log.relative_to(REPO_ROOT)}") from error
        log.write_text("\n".join([
            f"$ {' '.join(str(a) for a in args)}", result.stdout, result.stderr, f"[exit {result.returncode}]",
        ]), encoding="utf-8")
        if result.returncode:
            raise DeploymentError(
                f"Command failed ({result.returncode}); {log.relative_to(REPO_ROOT)}\n{(result.stderr or result.stdout)[-1500:]}"
            )
        return result.stdout

    def docker_run(self, *args: str, timeout: float = 120, stdin: str | None = None) -> str:
        return self.run_logged([*self.docker, *args], timeout=timeout, stdin=stdin)

    def save(self, name: str, value: object) -> object:
        path = self.evidence / f"{name}.json"
        if path.exists():
            path = self.evidence / f"{name}-{time.monotonic_ns()}.json"
        write_json_atomic(path, value)
        return value

    def save_result(self, value: object) -> object:
        """规范结果文件：覆盖写 result.json，避免与快照混淆。"""
        write_json_atomic(self.evidence / "result.json", value)
        return value

    def write_text(self, name: str, text: str) -> Path:
        path = self.evidence / name
        path.write_text(text, encoding="utf-8")
        return path

    # ------------------------------------------------------------------ 配置、版本与清单
    def version_info(self, extra_images: Sequence[Mapping[str, object]] = ()) -> Mapping[str, object]:
        """应用版本与镜像摘要；images.lock.json 缺失时不得伪造。"""
        lock = load(self.image_lock_path)
        images = list(lock["images"])  # type: ignore[arg-type]
        payload = [[image["name"], image["pullRef"], image["imageId"]] for image in images]
        payload += [[image.get("name", "controller"), image.get("pullRef", ""), image.get("imageId", "")]
                    for image in extra_images]
        return {
            "version": str(self.upstream["tag"]),
            "digest": "sha256:" + sha256_bytes(canonical_json(sorted(payload)).encode("utf-8")),
            "images": images,
        }

    def manifest_sha256(self, items: Sequence[Mapping]) -> str:
        return manifest_sha256(items)

    def params_sha256(self, mode: str) -> str:
        return params_sha256(self.params(mode))

    # ------------------------------------------------------------------ 集群校验
    def ensure_namespace(self, name: str) -> None:
        existing = self.cluster.get_optional("namespace", name)
        if existing:
            require(all(existing["metadata"].get("labels", {}).get(k) == v for k, v in OWNER.items()),
                    f"Namespace ownership mismatch: {name}")
            return
        obj = {"apiVersion": "v1", "kind": "Namespace",
               "metadata": {"name": name, "labels": OWNER}}
        try:
            self.cluster.create(obj)
        except KubernetesError:
            existing = self.cluster.get_optional("namespace", name)
            require(existing and all(existing["metadata"].get("labels", {}).get(k) == v for k, v in OWNER.items()),
                    f"Cannot establish namespace ownership: {name}")

    def validate_cluster(self) -> list[dict]:
        nodes = self.cluster.nodes()
        require({node["metadata"]["name"] for node in nodes} == {node["name"] for node in self.cluster_config["nodes"]},
                "Cluster node identity changed")
        for node in nodes:
            spec = next(item for item in self.cluster_config["nodes"] if item["name"] == node["metadata"]["name"])
            budget = self.cluster_config["budget"]
            expected_cpu = Decimal(str(spec["cpus"])) - quantity(budget["systemReserved"]["cpu"]) - quantity(budget["kubeReserved"]["cpu"])
            expected_memory = (spec["memoryMiB"] * 1024**2
                               - quantity(budget["systemReserved"]["memory"])
                               - quantity(budget["kubeReserved"]["memory"])
                               - quantity(budget["evictionHard"]["memory.available"]))
            allocatable = node["status"]["allocatable"]
            require(quantity(allocatable["cpu"]) == expected_cpu and quantity(allocatable["memory"]) == expected_memory,
                    "Allocatable correction lost")
            require(any(condition["type"] == "Ready" and condition["status"] == "True"
                        for condition in node["status"]["conditions"]), "Node not Ready")
        return nodes

    # ------------------------------------------------------------------ 端口转发与 Kind
    @contextmanager
    def forward(self, resource: str = "service/ui", remote: int = 80) -> Iterator[str]:
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = int(sock.getsockname()[1])
        log_path = self.evidence / f"forward-{port}.log"
        with log_path.open("w", encoding="utf-8") as log:
            process = subprocess.Popen(
                self.cluster.base_args() + ["-n", self.namespace, "port-forward",
                                            "--address=127.0.0.1", resource, f"{port}:{remote}"],
                stdout=log, stderr=subprocess.STDOUT, env=self.env,
            )
            try:
                for _ in range(150):
                    if process.poll() is not None:
                        raise DeploymentError(f"Port-forward exited; see {log_path.relative_to(REPO_ROOT)}")
                    try:
                        with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                            break
                    except OSError:
                        time.sleep(0.2)
                else:
                    raise DeploymentError(f"Port-forward readiness timed out; see {log_path.relative_to(REPO_ROOT)}")
                yield f"http://127.0.0.1:{port}"
            finally:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()

    def kind_load(self, images: Sequence[str], nodes: Sequence[str] | None = None) -> None:
        require(self.kind_binary.is_file(), f"kind binary missing: {self.kind_binary}")
        require(sha256_file(self.kind_binary) == self.cluster_config["kind"]["sha256"],
                "kind binary digest changed")
        workers = list(nodes or [node["name"] for node in self.cluster_config["nodes"] if node["role"] == "worker"])
        self.log(f"Importing {len(images)} images into {','.join(workers)}")
        self.run_logged([
            str(self.kind_binary), "load", "docker-image",
            "--name", str(self.cluster_config["cluster"]["name"]),
            "--nodes", ",".join(workers), *images,
        ], timeout=float(self.cluster_config["timeouts"].get("imageLoadSeconds", 180)))

    # ------------------------------------------------------------------ 操作锁与状态
    @contextmanager
    def mutation(self) -> Iterator[None]:
        from .guard import OperationLock
        if self._lease is not None:
            self.check_lease()
            yield
            return
        lock = OperationLock(self)
        lock.acquire()
        self._lease = lock
        try:
            yield
            self.check_lease()
        finally:
            self._lease = None
            lock.release()

    def check_lease(self) -> None:
        if self._lease is not None:
            self._lease.check()

    def state(self, phase: str | None = None, **details: object) -> dict:
        from .guard import read_state, write_state
        if phase is None:
            return read_state(self)
        return write_state(self, phase, **details)
