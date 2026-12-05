"""T01 平台、集群 Lease、模式切换与受控数据恢复。"""
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import hmac
import json
import re
import subprocess
from threading import Event, Thread
import time
from urllib.request import build_opener, ProxyHandler, Request
from urllib.error import HTTPError
from uuid import uuid4

from lib.kubernetes import effective_requests, quantity, read_resources, scale_deployment

OWNER = {"course.retail/managed-by": "environment"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def utc():
    return datetime.now(timezone.utc)


def documents(text):
    decoder = json.JSONDecoder()
    result = []
    while text.strip():
        text = text.lstrip()
        obj, end = decoder.raw_decode(text)
        result.extend(obj["items"] if obj.get("kind") == "List" else [obj])
        text = text[end:]
    return result


class PlatformMixin:
    def smoke(self):
        with self.mutation():
            require(self.status()["mode"] in ("B0", "B1"), "Shopping smoke requires a stable mode")
            return self._smoke()

    def verify_source(self):
        with self.mutation():
            require(self.status()["mode"] == "B0", "Source exercise requires B0")
            return self._verify_source()

    def acceptance(self, checks=None):
        from .acceptance import run_acceptance
        with self.mutation():
            return run_acceptance(self, checks)

    @property
    def platform(self):
        return self.config["platform"]

    @property
    def control_ns(self):
        return self.platform["controlNamespace"]

    def optional(self, kind, name, namespace=None):
        args = ["get", kind, name, "--ignore-not-found", "-o", "json"]
        if namespace:
            args += ["-n", namespace]
        text = self.run(self.kube + args)
        return json.loads(text) if text.strip() else None

    def wait_for(self, message, predicate, timeout=None):
        end = time.monotonic() + (timeout or self.platform["operationTimeoutSeconds"])
        last = None
        while time.monotonic() < end:
            self.check_lease()
            try:
                last = predicate()
                if last:
                    return last
            except RuntimeError as error:
                last = str(error)
            time.sleep(2)
        raise RuntimeError(f"Timed out: {message}; last={last}")

    def ensure_namespace(self, name):
        existing = self.optional("namespace", name)
        if existing:
            require(all(existing["metadata"].get("labels", {}).get(k) == v for k, v in OWNER.items()),
                    f"Namespace ownership mismatch: {name}")
            return
        obj = {"apiVersion":"v1", "kind":"Namespace", "metadata":{"name":name, "labels":OWNER}}
        try:
            self.run(self.kube + ["create", "-f", "-"], stdin=json.dumps(obj))
        except RuntimeError:
            existing = self.optional("namespace", name)
            require(existing and all(existing["metadata"].get("labels", {}).get(k) == v for k, v in OWNER.items()),
                    f"Cannot establish namespace ownership: {name}")

    def validate_cluster(self):
        require(self.config["context"] == "kind-" + self.cluster["cluster"]["name"], "Unexpected context")
        nodes = self.get("get", "nodes")["items"]
        require({n["metadata"]["name"] for n in nodes} == {n["name"] for n in self.cluster["nodes"]}, "Cluster node identity changed")
        for node in nodes:
            spec = next(n for n in self.cluster["nodes"] if n["name"] == node["metadata"]["name"])
            budget = self.cluster["budget"]
            expected_cpu = Decimal(str(spec["cpus"])) - quantity(budget["systemReserved"]["cpu"]) - quantity(budget["kubeReserved"]["cpu"])
            expected_memory = spec["memoryMiB"] * 1024**2 - quantity(budget["systemReserved"]["memory"]) - quantity(budget["kubeReserved"]["memory"]) - quantity(budget["evictionHard"]["memory.available"])
            require(quantity(node["status"]["allocatable"]["cpu"]) == expected_cpu and quantity(node["status"]["allocatable"]["memory"]) == expected_memory, "Allocatable correction lost")
            require(any(c["type"] == "Ready" and c["status"] == "True" for c in node["status"]["conditions"]), "Node not Ready")
        return nodes

    @contextmanager
    def mutation(self):
        if getattr(self, "_lease_holder", None):
            self.check_lease()
            yield
            return
        self.validate_cluster()
        business = self.optional("namespace", self.config["namespace"])
        if business:
            self.ensure_namespace(self.config["namespace"])
        self.ensure_namespace(self.control_ns)
        name = self.platform["leaseName"]
        existing = self.optional("lease", name, self.control_ns)
        if existing:
            require(all(existing["metadata"].get("labels", {}).get(k) == v for k, v in OWNER.items()), "Foreign Lease")
            spec = existing["spec"]
            stamp = spec.get("renewTime") or spec.get("acquireTime")
            expiry = datetime.fromisoformat(stamp.replace("Z", "+00:00")) + timedelta(seconds=spec.get("leaseDurationSeconds", 60)) if stamp else utc()
            require(not spec.get("holderIdentity") or expiry <= utc(), "Another environment operation holds the cluster Lease")
        holder = str(uuid4())
        lease = {"apiVersion":"coordination.k8s.io/v1", "kind":"Lease",
                 "metadata":{"name":name,"namespace":self.control_ns,"labels":OWNER},
                 "spec":{"holderIdentity":holder,"leaseDurationSeconds":self.platform["leaseSeconds"],
                         "acquireTime":utc().isoformat(),"renewTime":utc().isoformat()}}
        if existing:
            lease["metadata"]["resourceVersion"] = existing["metadata"]["resourceVersion"]
        self.run(self.kube + ["replace" if existing else "create", "-f", "-"], stdin=json.dumps(lease))
        self._lease_holder = holder
        self._lease_error = None
        self._lease_success = time.monotonic()
        stop = Event()
        def renew():
            while not stop.wait(self.platform["renewSeconds"]):
                try:
                    current = self.optional("lease", name, self.control_ns)
                    require(current and current["spec"].get("holderIdentity") == holder, "Lease taken by another operation")
                    current["spec"]["renewTime"] = utc().isoformat()
                    self.run(self.kube + ["replace", "-f", "-"], stdin=json.dumps(current))
                    self._lease_success = time.monotonic()
                except Exception as error:
                    if "another operation" in str(error) or time.monotonic() - self._lease_success >= self.platform["leaseSeconds"]:
                        self._lease_error = str(error)
                        return
        thread = Thread(target=renew, daemon=True)
        thread.start()
        try:
            self.check_lease()
            yield
            self.check_lease()
        finally:
            stop.set()
            thread.join(timeout=35)
            try:
                current = self.optional("lease", name, self.control_ns)
                if current and current["spec"].get("holderIdentity") == holder:
                    current["spec"]["holderIdentity"] = ""
                    current["spec"]["renewTime"] = utc().isoformat()
                    self.run(self.kube + ["replace", "-f", "-"], stdin=json.dumps(current))
            except Exception as error:
                print(f"Lease release could not complete: {error}", flush=True)
            self._lease_holder = None

    def check_lease(self):
        if getattr(self, "_lease_holder", None):
            require(not self._lease_error and time.monotonic() - self._lease_success < self.platform["leaseSeconds"],
                    "Cluster Lease lost; stopping writes")

    def apply_objects(self, items, *, dry_run=True):
        self.check_lease()
        for obj in items:
            obj["metadata"].setdefault("labels", {}).update(OWNER)
        data = json.dumps({"apiVersion":"v1", "kind":"List", "items":items})
        if dry_run:
            self.run(self.kube + ["apply", "--dry-run=server", "-f", "-"], stdin=data)
        return self.run(self.kube + ["apply", "-f", "-"], stdin=data)

    def state(self, phase=None, **details):
        existing = self.optional("configmap", self.platform["stateConfigMap"], self.control_ns)
        current = json.loads(existing.get("data", {}).get("state", "{}")) if existing else {}
        if phase is None:
            return current
        self.check_lease()
        value = {**current, **details, "phase":phase, "updatedAt":utc().isoformat()}
        obj = {"apiVersion":"v1", "kind":"ConfigMap", "metadata":{"name":self.platform["stateConfigMap"],"namespace":self.control_ns}, "data":{"state":json.dumps(value)}}
        self.apply_objects([obj], dry_run=False)
        return value

    def workload_pods(self, kind, name, namespace=None):
        ns = namespace or self.config["namespace"]
        workload = self.optional(kind, name, ns)
        if not workload:
            return []
        selector = ",".join(f"{k}={v}" for k, v in workload["spec"]["selector"]["matchLabels"].items())
        return self.get("get", "pods", "-n", ns, "-l", selector)["items"]

    def wait_workload(self, kind, name, replicas=None, namespace=None):
        ns = namespace or self.config["namespace"]
        def ready():
            obj = self.optional(kind, name, ns)
            if not obj:
                return False
            expected = obj["spec"].get("replicas", 1) if replicas is None else replicas
            status = obj.get("status", {})
            pods = self.workload_pods(kind, name, ns)
            if expected == 0:
                return not pods and status.get("replicas", 0) == 0
            active = [p for p in pods if not p["metadata"].get("deletionTimestamp")]
            return (status.get("observedGeneration", 0) >= obj["metadata"]["generation"]
                    and status.get("readyReplicas", 0) == expected and status.get("replicas", 0) == expected
                    and len(active) == expected and len(pods) == expected
                    and all(any(c["type"] == "Ready" and c["status"] == "True" for c in p["status"].get("conditions", [])) for p in active))
        self.wait_for(f"{kind}/{name} replicas={replicas}", ready)

    def scale(self, kind, name, replicas, namespace=None, wait=True):
        self.check_lease()
        ns = namespace or self.config["namespace"]
        obj = self.optional(kind, name, ns)
        require(obj is not None, f"Missing {kind}/{name}")
        owned = obj["metadata"].get("labels", {})
        require(owned.get("course.retail/managed-by") == "environment" or
                (ns == self.config["namespace"] and owned.get("app.kubernetes.io/owner") == "retail-store-sample"), "Foreign workload")
        if kind == "deployment":
            result = scale_deployment(kubeconfig=self.kubeconfig_path, context=self.config["context"], namespace=ns,
                                      deployment=name, replicas=replicas, timeout_seconds=30)
            self.save(f"scale-{self.seq}-{name}", result)
        else:
            self.run(self.kube + ["scale", kind, name, "-n", ns, f"--replicas={replicas}", f"--current-replicas={obj['spec'].get('replicas', 1)}"])
        if wait:
            self.wait_workload(kind, name, replicas, ns)

    def setup_platform(self):
        metric = self.platform["metrics"]
        path = self.deploy_dir / metric["manifest"]
        require(hashlib.sha256(path.read_bytes()).hexdigest() == metric["manifestSha256"], "Metrics manifest digest changed")
        ref = metric["image"]
        found = subprocess.run(self.docker + ["image", "inspect", ref], capture_output=True, env=self.env).returncode == 0
        if not found:
            self.run(self.docker + ["pull", ref], timeout=600)
        info = json.loads(self.run(self.docker + ["image", "inspect", ref]))[0]
        require(info["Os"] == "linux" and info["Architecture"] == "amd64", "Metrics image platform mismatch")
        local = "retail-course/metrics-server:v0.8.0-" + info["Id"].split(":")[1][:12]
        self.run(self.docker + ["tag", ref, local])
        cp = [n["name"] for n in self.cluster["nodes"] if n["role"] == "control-plane"]
        self.kind_load([local], nodes=cp)
        self.save("platform-image", {"pullRef":ref,"localRef":local,"imageId":info["Id"]})
        items = documents(self.run(self.kube + ["create", "--dry-run=client", "--validate=false", "-f", str(path), "-o", "json"]))
        for obj in items:
            existing = self.optional(obj["kind"], obj["metadata"]["name"], obj["metadata"].get("namespace"))
            if existing:
                require(existing["metadata"].get("labels", {}).get("course.retail/managed-by") == "environment", "Existing metrics component not owned by T01")
            if obj["kind"] == "Deployment":
                pod = obj["spec"]["template"]["spec"]
                pod["nodeSelector"] = {"kubernetes.io/hostname":cp[0]}
                pod["tolerations"] = [{"key":"node-role.kubernetes.io/control-plane","operator":"Exists","effect":"NoSchedule"}]
                c = pod["containers"][0]
                c["image"], c["imagePullPolicy"] = local, "Never"
                c["resources"]["requests"] = metric["requests"]
                c["args"] = [a for a in c["args"] if not a.startswith("--metric-resolution=")]
                c["args"] += [f"--metric-resolution={metric['resolutionSeconds']}s"]
                if metric["insecureKubeletTls"]:
                    c["args"].append("--kubelet-insecure-tls")
        self.save("metrics-rendered", {"apiVersion":"v1","kind":"List","items":items})
        self.apply_objects(items)
        self.wait_workload("deployment", "metrics-server", namespace="kube-system")
        reserve = self.platform["controlRequests"]
        name = self.platform["reservationDeployment"]
        labels = {**OWNER, "app.kubernetes.io/name":name}
        self.apply_objects([
            {"apiVersion":"v1","kind":"ResourceQuota","metadata":{"name":"control-budget","namespace":self.control_ns},"spec":{"hard":{"requests.cpu":reserve["cpu"],"requests.memory":reserve["memory"]}}},
            {"apiVersion":"apps/v1","kind":"Deployment","metadata":{"name":name,"namespace":self.control_ns},"spec":{"replicas":1,"strategy":{"type":"Recreate"},"selector":{"matchLabels":{"app.kubernetes.io/name":name}},"template":{"metadata":{"labels":labels},"spec":{"automountServiceAccountToken":False,"affinity":{"nodeAffinity":{"requiredDuringSchedulingIgnoredDuringExecution":{"nodeSelectorTerms":[{"matchExpressions":[{"key":"node-role.kubernetes.io/control-plane","operator":"DoesNotExist"}]}]}}},"containers":[{"name":"reserve","image":self.cluster["images"]["helper"],"imagePullPolicy":"Never","command":["sleep","2147483647"],"resources":{"requests":reserve,"limits":{"memory":reserve["memory"]}}}]}}}}
        ])
        self.wait_workload("deployment", name, 1, self.control_ns)
        self.setup_b2_contract()
        self.wait_for("Metrics API ready", self.metrics_available, timeout=150)

    def setup_b2_contract(self):
        name = self.platform["controllerDeployment"]
        targets = self.config["candidateScalingServices"]
        subject = {"kind":"ServiceAccount","name":name,"namespace":self.control_ns}
        items = [
            {"apiVersion":"v1","kind":"ServiceAccount","metadata":{"name":name,"namespace":self.control_ns}},
            {"apiVersion":"rbac.authorization.k8s.io/v1","kind":"ClusterRole","metadata":{"name":"retail-capacity-observer"},"rules":[
                {"apiGroups":[""],"resources":["nodes","pods"],"verbs":["get","list","watch"]},
                {"apiGroups":["apps"],"resources":["deployments","replicasets","statefulsets"],"verbs":["get","list","watch"]},
                {"apiGroups":["metrics.k8s.io"],"resources":["pods","nodes"],"verbs":["get","list"]}]},
            {"apiVersion":"rbac.authorization.k8s.io/v1","kind":"ClusterRoleBinding","metadata":{"name":"retail-capacity-observer"},"subjects":[subject],"roleRef":{"apiGroup":"rbac.authorization.k8s.io","kind":"ClusterRole","name":"retail-capacity-observer"}},
            {"apiVersion":"rbac.authorization.k8s.io/v1","kind":"Role","metadata":{"name":"retail-capacity-writer","namespace":self.config["namespace"]},"rules":[{"apiGroups":["apps"],"resources":["deployments/scale"],"resourceNames":targets,"verbs":["get","patch","update"]},{"apiGroups":[""],"resources":["events","resourcequotas"],"verbs":["get","list","watch"]}]},
            {"apiVersion":"rbac.authorization.k8s.io/v1","kind":"RoleBinding","metadata":{"name":"retail-capacity-writer","namespace":self.config["namespace"]},"subjects":[subject],"roleRef":{"apiGroup":"rbac.authorization.k8s.io","kind":"Role","name":"retail-capacity-writer"}}
        ]
        for obj in items:
            existing = self.optional(obj["kind"],obj["metadata"]["name"],obj["metadata"].get("namespace"))
            require(not existing or existing["metadata"].get("labels",{}).get("course.retail/managed-by") == "environment", "Foreign controller RBAC object")
        self.apply_objects(items)
        return self.save("b2-contract",{"namespace":self.control_ns,"deployment":name,"serviceAccount":name,"businessNamespace":self.config["namespace"],"targets":targets,"requests":self.platform["controlRequests"],"strategy":"Recreate","replicas":1,"entrypoint":["python","-B","-m","autoscaler.main","start","--config","<container-config-path>"],"shutdownContract":"SIGTERM-quiesce-before-exit","status":"RBAC/contract ready; real controller image, implementation and integration pending T03"})

    def metrics_available(self):
        service = self.optional("apiservice", "v1beta1.metrics.k8s.io")
        if not service or not any(c["type"] == "Available" and c["status"] == "True" for c in service.get("status", {}).get("conditions", [])):
            return False
        metrics = json.loads(self.run(self.kube + ["get", "--raw", f"/apis/metrics.k8s.io/v1beta1/namespaces/{self.config['namespace']}/pods"]))
        names = {p["metadata"]["name"] for p in metrics.get("items", [])}
        return all(p["metadata"]["name"] in names for service in self.config["candidateScalingServices"] for p in self.workload_pods("deployment", service) if not p["metadata"].get("deletionTimestamp"))

    def b2_preflight(self):
        config = self.platform.get("controller")
        require(config and config.get("manifest"), "B2 dependency unavailable: T03 controller has not been delivered")
        path = self.deploy_dir / config["manifest"]
        require(path.is_file(), "B2 manifest missing")
        obj = json.loads(path.read_text(encoding="utf-8"))
        require(obj["kind"] == "Deployment" and obj["metadata"]["name"] == self.platform["controllerDeployment"] and obj["metadata"].get("namespace") == self.control_ns, "B2 identity mismatch")
        require(obj["spec"]["replicas"] == 1 and obj["spec"]["strategy"]["type"] == "Recreate", "B2 must be a single Recreate process")
        containers = obj["spec"]["template"]["spec"]["containers"]
        require(len(containers) == 1 and not obj["spec"]["template"]["spec"].get("initContainers"), "B2 must contain one process container")
        c = containers[0]
        require(obj["spec"]["template"]["spec"].get("serviceAccountName") == self.platform["controllerDeployment"], "B2 must use its restricted ServiceAccount")
        require(c.get("command") == ["python", "-B", "-m", "autoscaler.main"] and c.get("args", [])[:1] == ["start"], "B2 must use its public start entrypoint")
        require("--config" in c.get("args", []), "B2 requires an explicit config")
        require(c.get("image") and ":latest" not in c["image"], "B2 requires a versioned image")
        for key, value in self.platform["controlRequests"].items():
            require(quantity(c.get("resources", {}).get("requests", {}).get(key, "0")) == quantity(value), "B2 must replace the same reserved requests")
        require(quantity(c.get("resources",{}).get("limits",{}).get("memory","0")) == quantity(self.platform["controlRequests"]["memory"]), "B2 requires its reserved memory limit")
        require(config.get("shutdownContract") == "SIGTERM-quiesce-before-exit", "B2 shutdown contract unacknowledged")
        require(re.fullmatch(r"sha256:[0-9a-f]{64}",config.get("imageId","")), "B2 requires a locked image config ID")
        for node in self.cluster["nodes"]:
            if node["role"] == "worker":
                image = json.loads(self.run(self.docker+["exec",node["name"],"crictl","inspecti",c["image"]]))
                require(image["status"]["id"] == config["imageId"], "B2 image missing or changed on a worker")
        self.run(self.kube + ["apply", "--dry-run=server", "-f", str(path)])
        return obj

    def status(self):
        ns = self.config["namespace"]
        workloads = self.get("get", "deployments", "-n", ns)["items"]
        hpas = self.get("get", "hpa", "-n", ns)["items"]
        controller = self.optional("deployment", self.platform["controllerDeployment"], self.control_ns)
        b2pods = self.workload_pods("deployment", self.platform["controllerDeployment"], self.control_ns) if controller else []
        b2active = bool(b2pods) or bool(controller and controller["spec"].get("replicas", 0))
        targets = set(self.config["candidateScalingServices"])
        valid_hpa = len(hpas) == len(targets) and {h["spec"]["scaleTargetRef"]["name"] for h in hpas} == targets
        if b2active and hpas:
            mode = "CONFLICT"
        elif b2active:
            mode = "B2"
        elif hpas:
            mode = "B1" if valid_hpa else "CONFLICT"
        else:
            mode = "B0"
        saved = self.state() if self.optional("namespace", self.control_ns) else {}
        if saved.get("phase") in ("restoring", "restore-failed", "switch-failed"):
            mode = saved["phase"]
        return {"mode":mode,"recordedState":saved,"hpas":[{"name":h["metadata"]["name"],"target":h["spec"]["scaleTargetRef"]["name"],"desired":h.get("status",{}).get("desiredReplicas"),"current":h.get("status",{}).get("currentReplicas"),"conditions":h.get("status",{}).get("conditions",[])} for h in hpas],
                "b2LivePods":[p["metadata"]["uid"] for p in b2pods],"controlUsage":self.control_usage(),
                "replicas":{w["metadata"]["name"]:{"desired":w["spec"].get("replicas",1),"actual":w.get("status",{}).get("replicas",0),"ready":w.get("status",{}).get("readyReplicas",0)} for w in workloads}}

    def control_usage(self):
        samples = []
        errors = []
        for namespace in (self.control_ns,"kube-system"):
            try:
                data = json.loads(self.run(self.kube+["get","--raw",f"/apis/metrics.k8s.io/v1beta1/namespaces/{namespace}/pods"]))
                for pod in data.get("items",[]):
                    name = pod["metadata"]["name"]
                    if namespace == "kube-system" and not name.startswith(("metrics-server-","kube-controller-manager-")):
                        continue
                    samples.append({"namespace":namespace,"pod":name,"timestamp":pod["timestamp"],"window":pod["window"],
                                    "cpuMilli":str(sum(quantity(c["usage"]["cpu"])*1000 for c in pod["containers"])),
                                    "memoryMi":str(sum(quantity(c["usage"]["memory"])/1024**2 for c in pod["containers"]))})
            except RuntimeError as error:
                errors.append({"namespace":namespace,"error":str(error)})
        return {"samples":samples,"unavailable":errors,"note":"kube-controller-manager is shared; its CPU cannot be attributed solely to HPA. Missing samples are not zero usage."}

    def stop_controllers(self):
        ns = self.config["namespace"]
        targets = set(self.config["candidateScalingServices"])
        hpas = self.get("get", "hpa", "-n", ns)["items"]
        require(all(h["metadata"].get("labels", {}).get("course.retail/managed-by") == "environment" and h["spec"]["scaleTargetRef"]["name"] in targets for h in hpas), "Unowned or unexpected HPA")
        for hpa in hpas:
            self.run(self.kube + ["delete", "hpa", hpa["metadata"]["name"], "-n", ns, "--wait=true"])
        require(not self.get("get", "hpa", "-n", ns)["items"], "HPA deletion not confirmed")
        name = self.platform["controllerDeployment"]
        controller = self.optional("deployment", name, self.control_ns)
        if controller:
            self.scale("deployment", name, 0, self.control_ns)
        require(not self.workload_pods("deployment", name, self.control_ns), "B2 shutdown not confirmed")

    def hpa_objects(self):
        config = self.config["modes"]["B1"]
        return [{"apiVersion":"autoscaling/v2","kind":"HorizontalPodAutoscaler","metadata":{"name":name+"-cpu","namespace":self.config["namespace"]},"spec":{"scaleTargetRef":{"apiVersion":"apps/v1","kind":"Deployment","name":name},"minReplicas":config["minReplicas"],"maxReplicas":config["maxReplicas"],"metrics":[{"type":"Resource","resource":{"name":"cpu","target":{"type":"Utilization","averageUtilization":config["cpuUtilization"]}}}],"behavior":{"scaleUp":{"stabilizationWindowSeconds":0,"selectPolicy":"Max","policies":[{"type":"Pods","value":1,"periodSeconds":config["scaleUpPeriodSeconds"]}]},"scaleDown":{"stabilizationWindowSeconds":config["scaleDownWindowSeconds"],"selectPolicy":"Min","policies":[{"type":"Pods","value":1,"periodSeconds":config["scaleDownPeriodSeconds"]}]}}}} for name in self.config["candidateScalingServices"]]

    def switch_mode(self, mode):
        require(mode in ("B0", "B1", "B2"), "Unknown mode")
        with self.mutation():
            before = self.status()
            require(before["mode"] not in ("restoring", "restore-failed"), "Restore must complete before enabling controllers")
            controller = self.b2_preflight() if mode == "B2" else None
            if mode == "B1":
                require(self.metrics_available(), "Metrics unavailable; preserving current mode")
            self.save("mode-before", before)
            self.state("switching", requestedMode=mode, error=None)
            try:
                self.stop_controllers()
                reservation = self.platform["reservationDeployment"]
                if mode == "B2":
                    self.scale("deployment", reservation, 0, self.control_ns)
                    self.apply_objects([controller])
                    self.wait_workload("deployment", self.platform["controllerDeployment"], 1, self.control_ns)
                else:
                    self.scale("deployment", reservation, 1, self.control_ns)
                    for name, count in self.config["modes"]["B0"]["replicas"].items():
                        self.scale("deployment", name, count)
                    if mode == "B1":
                        self.apply_objects(self.hpa_objects())
                self.state("ready", mode=mode, error=None)
                after = self.status()
                require(after["mode"] == mode, "Requested controller ownership not established")
                return self.save("mode-after", {"passed":True, **after})
            except Exception as error:
                self.state("switch-failed", error=str(error))
                raise

    def deploy(self):
        with self.mutation():
            existing = self.optional("namespace", self.config["namespace"])
            if existing:
                current = self.status()
                require(current["mode"] == "B0" and current["recordedState"].get("phase", "ready") == "ready", "Deploy requires idle B0; use switch/restore first")
            self.ensure_namespace(self.config["namespace"])
            self.setup_platform()
            result = self._deploy_baseline()
            self.state("ready", mode="B0", error=None)
            self.budget()
            return result

    def budget(self):
        data = read_resources(kubeconfig=self.kubeconfig_path, context=self.config["context"], namespace=self.config["namespace"], deployments=self.config["businessServices"], timeout_seconds=30)
        self.save("resources", data)
        quota = self.get("get", "resourcequota", "retail-budget", "-n", self.config["namespace"])["spec"]["hard"]
        categories = {k:[] for k in ("system", "backends", "fixedBusiness", "targets", "control")}
        for p in data["pods"]:
            if p["status"]["phase"] in ("Succeeded", "Failed"):
                continue
            ns = p["metadata"]["namespace"]
            labels = p["metadata"].get("labels", {})
            name = labels.get("app.kubernetes.io/name")
            if ns == self.control_ns:
                category = "control"
            elif ns != self.config["namespace"]:
                category = "system"
            elif labels.get("app.kubernetes.io/component") != "service":
                category = "backends"
            elif name in self.config["candidateScalingServices"]:
                category = "targets"
            else:
                category = "fixedBusiness"
            req = effective_requests(p)
            categories[category].append({"name":p["metadata"]["name"],"uid":p["metadata"]["uid"],"node":p["spec"].get("nodeName"),"cpuMilli":str(req["cpu"]*1000),"memoryMi":str(req["memory"]/1024**2)})
        workers = [n for n in data["nodes"] if "node-role.kubernetes.io/control-plane" not in n["metadata"].get("labels", {})]
        available = {k:sum(quantity(n["status"]["allocatable"][k]) for n in workers) for k in ("cpu","memory")}
        other = {k:Decimal(0) for k in available}
        for p in data["pods"]:
            if p["metadata"]["namespace"] in (self.config["namespace"], self.control_ns) or p["status"]["phase"] in ("Succeeded","Failed") or p["spec"].get("nodeName") not in {n["metadata"]["name"] for n in workers}:
                continue
            req = effective_requests(p)
            other = {k:other[k]+req[k] for k in other}
        for k in available:
            require(quantity(quota["requests."+k])+quantity(self.platform["controlRequests"][k])+other[k] <= available[k], f"Shared {k} budget cannot fit")
        report = {"passed":True,"observedAt":utc().isoformat(),"businessQuota":quota,"controlReserved":self.platform["controlRequests"],"nodeResources":data["nodeResources"],"categories":categories,"parameters":self.config["modes"],"controlUsage":self.control_usage(),"note":"Control reservation is counted once; requests budget is not actual usage. Formal parameters await S0."}
        lines = ["# T01 resource budget snapshot", "", "Observed UTC: "+report["observedAt"], "", "Source: environment.json, cluster.json, live Node/Pod requests; not actual usage.", "", "| Node | Allocatable CPU m | Committed CPU m | Free CPU m | Allocatable Mi | Committed Mi | Free Mi |", "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
        for n in data["nodeResources"]:
            lines.append("| "+" | ".join([n["name"],n["allocatableCpuMilli"],n["committedCpuMilli"],n["freeCpuMilli"]]+[str(quantity(n[k])/1024**2) for k in ("allocatableMemoryBytes","committedMemoryBytes","freeMemoryBytes")])+" |")
        lines += ["", "| Category | Pod | Node | CPU m | Memory Mi |", "| --- | --- | --- | ---: | ---: |"]
        for category, pods in categories.items():
            for p in pods:
                lines.append(f"| {category} | {p['name']} | {p['node']} | {p['cpuMilli']} | {p['memoryMi']} |")
        (self.evidence/("budget-"+str(time.monotonic_ns())+".md")).write_text("\n".join(lines)+"\n",encoding="utf-8")
        return self.save("budget", report)

    def service_http(self, url, method="GET", body=None, headers=None, executor="deployment/checkout"):
        if executor.startswith("deployment/"):
            candidates = [p for p in self.workload_pods("deployment",executor.split("/",1)[1])
                          if not p["metadata"].get("deletionTimestamp") and any(c["type"] == "Ready" and c["status"] == "True" for c in p["status"].get("conditions",[]))]
            require(candidates, "No ready non-terminating HTTP executor")
            executor = "pod/"+candidates[0]["metadata"]["name"]
        script = "const http=require('http');const x=JSON.parse(process.argv[1]);const r=http.request(x.url,{method:x.method,headers:x.headers,agent:false},s=>{let b='';s.on('data',c=>b+=c);s.on('end',()=>console.log(JSON.stringify({status:s.statusCode,body:b})));});r.on('error',e=>{console.error(e.message);process.exit(1)});r.setTimeout(20000,()=>r.destroy(new Error('timeout')));if(x.body)r.write(x.body);r.end();"
        data = json.dumps(body) if body is not None else None
        head = {"Content-Type":"application/json", **(headers or {})}
        if data is not None:
            head["Content-Length"] = str(len(data.encode()))
        result = json.loads(self.run(self.kube + ["exec", "-n", self.config["namespace"], executor, "--", "node", "-e", script, json.dumps({"url":url,"method":method,"body":data,"headers":head})]))
        require(200 <= result["status"] < 300, f"HTTP {result['status']} from {url}: {result['body'][:200]}")
        try:
            return json.loads(result["body"])
        except json.JSONDecodeError:
            return result["body"]

    def catalog_fingerprint(self):
        products = self.service_http("http://catalog/catalog/products?size=10000")
        return hashlib.sha256(json.dumps(products, sort_keys=True).encode()).hexdigest()

    def dynamodb(self, action, body):
        with self.forward("service/carts-dynamodb", 8000) as base:
            now = utc()
            date, stamp = now.strftime("%Y%m%d"), now.strftime("%Y%m%dT%H%M%SZ")
            host = base.split("://")[1]
            payload = json.dumps(body).encode()
            headers = {"content-type":"application/x-amz-json-1.0","host":host,"x-amz-date":stamp,"x-amz-target":"DynamoDB_20120810."+action}
            signed = ";".join(sorted(headers))
            canonical = "POST\n/\n\n" + "".join(k+":"+headers[k]+"\n" for k in sorted(headers)) + "\n" + signed + "\n" + hashlib.sha256(payload).hexdigest()
            scope = date + "/us-east-1/dynamodb/aws4_request"
            value = "AWS4-HMAC-SHA256\n"+stamp+"\n"+scope+"\n"+hashlib.sha256(canonical.encode()).hexdigest()
            key = b"AWS4secret"
            for part in (date,"us-east-1","dynamodb","aws4_request"):
                key = hmac.new(key, part.encode(), hashlib.sha256).digest()
            headers["Authorization"] = "AWS4-HMAC-SHA256 Credential=key/"+scope+", SignedHeaders="+signed+", Signature="+hmac.new(key,value.encode(),hashlib.sha256).hexdigest()
            with build_opener(ProxyHandler({})).open(Request(base, data=payload, headers=headers), timeout=20) as response:
                return json.loads(response.read())

    def data_counts(self):
        count = 0
        body = {"TableName":self.dynamodb_table_name(),"Select":"COUNT","ConsistentRead":True}
        while True:
            result = self.dynamodb("Scan", body)
            count += result["Count"]
            if not result.get("LastEvaluatedKey"):
                break
            body["ExclusiveStartKey"] = result["LastEvaluatedKey"]
        redis = self.run(self.kube + ["exec","-n",self.config["namespace"],"deployment/checkout-redis","--","redis-cli","DBSIZE"])
        return {"orders":len(self.order_ids()),"cartItems":count,"checkoutKeys":int(redis.strip())}

    def dynamodb_table_name(self):
        config = self.get("get","configmap","carts","-n",self.config["namespace"])["data"]
        require(config["RETAIL_CART_PERSISTENCE_DYNAMODB_CREATE_TABLE"] == "false", "Carts startup would delete shared data; managed table creation must be disabled")
        return config["RETAIL_CART_PERSISTENCE_DYNAMODB_TABLE_NAME"]

    def ensure_dynamodb_table(self):
        name = self.dynamodb_table_name()
        try:
            result = self.dynamodb("DescribeTable",{"TableName":name})
        except HTTPError as error:
            body = error.read().decode()
            require("ResourceNotFoundException" in body, "DynamoDB table lookup failed: "+body)
            result = self.dynamodb("CreateTable",{"TableName":name,"KeySchema":[{"AttributeName":"id","KeyType":"HASH"}],
                  "AttributeDefinitions":[{"AttributeName":"id","AttributeType":"S"},{"AttributeName":"customerId","AttributeType":"S"}],
                  "ProvisionedThroughput":{"ReadCapacityUnits":1,"WriteCapacityUnits":1},
                  "GlobalSecondaryIndexes":[{"IndexName":"idx_global_customerId","KeySchema":[{"AttributeName":"customerId","KeyType":"HASH"}],"Projection":{"ProjectionType":"ALL"},"ProvisionedThroughput":{"ReadCapacityUnits":1,"WriteCapacityUnits":1}}]})
        table = result.get("Table",result.get("TableDescription",{}))
        require(table.get("KeySchema") == [{"AttributeName":"id","KeyType":"HASH"}], "Unexpected cart primary key")
        require(any(i["IndexName"] == "idx_global_customerId" for i in table.get("GlobalSecondaryIndexes",[])), "Cart customer index missing")
        self.wait_for("DynamoDB table ACTIVE",lambda:self.dynamodb("DescribeTable",{"TableName":name})["Table"]["TableStatus"] == "ACTIVE",timeout=45)
        return self.save("dynamodb-table",{"name":name,"managedBy":"T01; create only when missing, never delete on service startup"})

    def restore(self):
        with self.mutation():
            self.dynamodb_table_name()
            self.save("restore-before", {"state":self.status()})
            before_volumes = self.get("get","pvc","-n",self.config["namespace"])["items"]
            expected = {v["claim"] for v in self.config["restoreVolumes"]}
            require({v["metadata"]["name"] for v in before_volumes} == expected, "Unexpected PVC set; refusing destructive recovery")
            for claim in before_volumes:
                require(claim["metadata"].get("labels", {}).get("course.retail/managed-by") == "environment", "Unowned PVC")
                require(claim["status"]["phase"] == "Bound" and claim["spec"]["storageClassName"] == "standard", "Unexpected storage binding")
                pv = self.get("get","pv",claim["spec"]["volumeName"])
                ref = pv["spec"]["claimRef"]
                require(ref["namespace"] == self.config["namespace"] and ref["uid"] == claim["metadata"]["uid"], "PV ownership changed")
            existing_catalog = self.state().get("catalogFingerprint")
            if not existing_catalog:
                existing_catalog = self.catalog_fingerprint()
            self.state("restoring", mode=None, error=None, catalogFingerprint=existing_catalog)
            try:
                self.stop_controllers()
                for name in self.config["businessServices"]:
                    self.scale("deployment", name, 0, wait=False)
                for name in self.config["businessServices"]:
                    self.wait_workload("deployment", name, 0)
                for volume in self.config["restoreVolumes"]:
                    self.scale(volume["kind"], volume["workload"], 0)
                jobs = self.get("get","jobs","-n",self.config["namespace"])["items"]
                for job in jobs:
                    name = job["metadata"]["name"]
                    if job["metadata"].get("labels",{}).get("course.retail/managed-by") == "environment" and name.startswith("reset-"):
                        claims = [v["persistentVolumeClaim"]["claimName"] for v in job["spec"]["template"]["spec"].get("volumes",[]) if "persistentVolumeClaim" in v]
                        require(len(claims) == 1 and claims[0] in expected, "Unexpected recovery Job volume")
                        self.run(self.kube+["delete","job",name,"-n",self.config["namespace"],"--cascade=foreground","--wait=true"],timeout=120)
                remaining = [p for p in self.get("get","pods","-n",self.config["namespace"])["items"] if p["status"]["phase"] not in ("Succeeded","Failed")]
                require(not remaining, "Unexpected remaining Pods prevent safe data reset")
                for volume in self.config["restoreVolumes"]:
                    name = "reset-"+volume["claim"]+"-"+uuid4().hex[:6]
                    job = {"apiVersion":"batch/v1","kind":"Job","metadata":{"name":name,"namespace":self.config["namespace"]},"spec":{"backoffLimit":0,"activeDeadlineSeconds":90,"template":{"metadata":{"labels":OWNER},"spec":{"restartPolicy":"Never","automountServiceAccountToken":False,"containers":[{"name":"reset","image":self.cluster["images"]["helper"],"imagePullPolicy":"Never","command":["sh","-ec","test -d /data && find /data -mindepth 1 -maxdepth 1 -exec rm -rf -- '{}' +"],"resources":{"requests":{"cpu":"25m","memory":"32Mi"},"limits":{"memory":"64Mi"}},"volumeMounts":[{"name":"data","mountPath":"/data"}]}],"volumes":[{"name":"data","persistentVolumeClaim":{"claimName":volume["claim"]}}]}}}}
                    self.apply_objects([job])
                    self.run(self.kube+["wait","-n",self.config["namespace"],"--for=condition=complete","job/"+name,"--timeout=110s"],timeout=130)
                    self.run(self.kube+["delete","job",name,"-n",self.config["namespace"],"--wait=true"])
                for volume in self.config["restoreVolumes"]:
                    self.scale(volume["kind"], volume["workload"], 1)
                self.ensure_dynamodb_table()
                for name in self.config["businessServices"]:
                    self.scale("deployment",name,self.config["modes"]["B0"]["replicas"].get(name,1),wait=False)
                for name in self.config["businessServices"]:
                    self.wait_workload("deployment",name)
                self.scale("deployment",self.platform["reservationDeployment"],1,self.control_ns)
                counts = self.data_counts()
                require(all(v == 0 for v in counts.values()), f"Restore did not empty business data: {counts}")
                require(self.catalog_fingerprint() == existing_catalog, "Fixed catalog changed")
                after_volumes = self.get("get","pvc","-n",self.config["namespace"])["items"]
                before_ids = {(c["metadata"]["uid"],c["spec"]["volumeName"]) for c in before_volumes}
                require(before_ids == {(c["metadata"]["uid"],c["spec"]["volumeName"]) for c in after_volumes}, "Restore replaced PVC/PV")
                self.state("ready",mode="B0",error=None,lastResetAt=utc().isoformat(),catalogFingerprint=existing_catalog)
                return self.save("restore-after", {"passed":True,"mode":"B0","dataCounts":counts,"preservedPVCs":sorted(expected),"catalogFingerprint":existing_catalog})
            except Exception as error:
                self.state("restore-failed", error=str(error))
                raise
