"""本地商城部署入口；仅使用标准库，所有集群访问显式指定上下文。"""
from __future__ import annotations

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
from html import unescape
from http.cookiejar import CookieJar
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import sys
from threading import Lock
import time
from urllib.parse import urlencode
from urllib.request import HTTPCookieProcessor, ProxyHandler, Request, build_opener
from urllib.request import urlopen
import zipfile

SOURCE_ROOT = Path(__file__).resolve().parents[2]
if str(SOURCE_ROOT) not in sys.path:
    sys.path.insert(0, str(SOURCE_ROOT))
from scripts.environment.platform import OWNER, PlatformMixin
from lib.kubernetes import effective_requests

ROOT = Path(__file__).resolve().parents[4]
DEFAULT_CONFIG = ROOT / "course/deploy/retail/environment.json"


def require(condition, message: str):
    if not condition:
        raise ValueError(message)


def quantity(value: str) -> Decimal:
    for suffix, multiplier in (("Gi", 1024**3), ("Mi", 1024**2), ("Ki", 1024), ("m", .001)):
        if value.endswith(suffix):
            return Decimal(value[:-len(suffix)]) * Decimal(str(multiplier))
    return Decimal(value)


def read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


class RetailEnvironment(PlatformMixin):
    def __init__(self, config: Path, command: str):
        self.config_path = config.resolve()
        self.config = read_json(config)
        self.cluster = read_json(ROOT / self.config["clusterConfig"])
        self.deploy_dir = config.resolve().parent
        self.image_lock = self.deploy_dir / "images.lock.json"
        self.upstream = read_json(self.deploy_dir / "upstream.lock.json")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        self.evidence = ROOT / self.config["evidenceDir"] / f"{stamp}-{command}"
        self.evidence.mkdir(parents=True)
        self.local = ROOT / self.config["localDir"]
        self.local.mkdir(parents=True, exist_ok=True)
        self.kubeconfig_path = ROOT / "course" / self.cluster["workspace"]["stateDir"] / "private/kubeconfig"
        self.kube = ["kubectl", "--kubeconfig", str(self.kubeconfig_path),
                     "--context", self.config["context"], "--request-timeout=30s"]
        self.docker = ["docker", "--context", self.cluster["docker"]["context"]]
        self.env = dict(os.environ, DOCKER_CONTEXT=self.cluster["docker"]["context"])
        self.seq = 0
        self._log_lock = Lock()
        self._lease_holder = None

    def run(self, args, *, timeout=60, stdin=None):
        with self._log_lock:
            self.seq += 1
            log = self.evidence / f"{self.seq:03d}-{Path(args[0]).stem}.log"
        with log.open("w", encoding="utf-8") as output:
            process = subprocess.Popen(args, stdin=subprocess.PIPE if stdin is not None else subprocess.DEVNULL,
                                       stdout=output, stderr=subprocess.STDOUT, env=self.env,
                                       text=True, encoding="utf-8", cwd=ROOT)
            try:
                process.communicate(stdin, timeout=timeout)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
                raise RuntimeError(f"Command timed out; see {log.relative_to(ROOT)}") from None
        text = log.read_text(encoding="utf-8", errors="replace")
        if process.returncode:
            raise RuntimeError(f"Command failed ({process.returncode}); {log.relative_to(ROOT)}\n{text[-2500:]}")
        return text

    def get(self, *args):
        return json.loads(self.run(self.kube + list(args) + ["-o", "json"]))

    def save(self, name, value):
        path = self.evidence / f"{name}.json"
        if path.exists():
            path = self.evidence / f"{name}-{time.monotonic_ns()}.json"
        write_json(path, value)
        return value

    def kind_load(self, images, *, nodes=None):
        kind = ROOT / "course" / self.cluster["kind"]["binary"]
        require(hashlib.sha256(kind.read_bytes()).hexdigest() == self.cluster["kind"]["sha256"], 'Validation failed: hashlib.sha256(kind.read_bytes()).hexdigest() == self.cluster["kind"]["sha256"]')
        workers = ",".join(nodes or [n["name"] for n in self.cluster["nodes"] if n["role"] == "worker"])
        print(f"Importing {len(images)} images into {workers}", flush=True)
        self.run([str(kind), "load", "docker-image", "--name", self.cluster["cluster"]["name"],
                  "--nodes", workers] + images, timeout=600)

    def images(self):
        previous = {i["name"]: i for i in read_json(self.image_lock)["images"]} if self.image_lock.exists() else {}
        locked = []
        for image in self.config["images"]:
            old = previous.get(image["name"])
            ref = old["pullRef"] if old else image["pull"]
            print(f"Preparing {image['name']}: {ref}", flush=True)
            present = subprocess.run(self.docker + ["image", "inspect", ref], capture_output=True, env=self.env).returncode == 0
            if not present:
                for attempt in range(3):
                    try:
                        self.run(self.docker + ["pull", ref], timeout=600)
                        break
                    except RuntimeError:
                        if attempt == 2:
                            raise
                        print(f"Retrying the same approved source for {image['name']}", flush=True)
            info = json.loads(self.run(self.docker + ["image", "inspect", ref]))[0]
            require(info["Os"] == "linux" and info["Architecture"] == "amd64", "Unexpected image platform")
            digest = next(d for d in info["RepoDigests"] if d.startswith(image["pull"].rsplit(":", 1)[0] + "@"))
            if old:
                require(info["Id"] == old["imageId"], "Locked image content changed")
            tag = image["upstream"].rsplit(":", 1)[1]
            local_ref = f"retail-course/{image['name']}:{tag}-{info['Id'].split(':')[1][:12]}"
            self.run(self.docker + ["tag", ref, local_ref])
            locked.append(dict(image, pullRef=digest, imageId=info["Id"], localRef=local_ref))
            self.save("images-progress", {"images": locked})
        value = {"platform": "linux/amd64", "images": locked}
        write_json(self.image_lock, value)
        self.kind_load([i["localRef"] for i in locked])
        return self.save("images", value)

    def render(self):
        manifest = self.deploy_dir / "base/kubernetes.yaml"
        require(hashlib.sha256(manifest.read_bytes()).hexdigest() == self.upstream["manifestSha256"], 'Validation failed: hashlib.sha256(manifest.read_bytes()).hexdigest() == self.upstream["manifestSha256"]')
        yaml_text = self.run(["kubectl", "kustomize", str(ROOT / self.config["overlay"])])
        output = self.run(self.kube + ["create", "--dry-run=client", "--validate=false", "-f", "-", "-o", "json"], stdin=yaml_text)
        # kubectl emits adjacent JSON documents for a multi-document YAML input.
        decoder = json.JSONDecoder()
        items = []
        while output.strip():
            output = output.lstrip()
            document, end = decoder.raw_decode(output)
            items.extend(document["items"] if document.get("kind") == "List" else [document])
            output = output[end:]
        result = {"apiVersion": "v1", "kind": "List", "items": items}
        settings = {(i["kind"], i["metadata"]["name"]): i.get("data", {}) for i in items if i["kind"] in ("ConfigMap", "Secret")}
        images = {i["upstream"]: i["localRef"] for i in read_json(self.image_lock)["images"]}
        workloads = []
        for item in result["items"]:
            item["metadata"].setdefault("labels", {}).update(OWNER)
            if item["kind"] == "ResourceQuota" and self.config.get("businessQuota"):
                item["spec"]["hard"] = self.config["businessQuota"]
            if item["kind"] in ("Deployment", "StatefulSet"):
                dependencies = []
                for c in item["spec"]["template"]["spec"]["containers"]:
                    for ref in c.get("envFrom", []):
                        for field, kind in (("configMapRef", "ConfigMap"), ("secretRef", "Secret")):
                            if field in ref:
                                key = (kind, ref[field]["name"])
                                dependencies.append([list(key), settings.get(key, {})])
                if dependencies:
                    digest = hashlib.sha256(json.dumps(dependencies, sort_keys=True).encode()).hexdigest()
                    item["spec"]["template"]["metadata"].setdefault("annotations", {})["course.retail/config-sha256"] = digest
                item["spec"]["replicas"] = self.config["modes"]["B0"]["replicas"].get(item["metadata"]["name"], 1)
                workloads.append(item["metadata"]["name"])
                for container in item["spec"]["template"]["spec"]["containers"]:
                    container["image"] = images[container["image"]]
                    container["imagePullPolicy"] = "Never"
                    require(container.get("resources", {}).get("requests", {}).get("cpu"), 'Validation failed: container.get("resources", {}).get("requests", {}).get("cpu")')
                    require(container["resources"]["requests"].get("memory"), 'Validation failed: container["resources"]["requests"].get("memory")')
        require(set(workloads) == set(self.config["businessServices"] + ["carts-dynamodb", "checkout-redis", "orders-postgresql"]), 'Validation failed: set(workloads) == set(self.config["businessServices"] + ["carts-dynamodb", "checkout-redis", "orders-postgresql"])')
        require(not any(i["metadata"]["name"] in ("catalog-mysql", "orders-rabbitmq", "catalog-db") for i in result["items"]), 'Validation failed: not any(i["metadata"]["name"] in ("catalog-mysql", "orders-rabbitmq", "catalog-db") for i in result["items"])')
        self.save("rendered", result)
        return result

    def preflight(self, rendered):
        nodes = self.get("get", "nodes")["items"]
        require({n["metadata"]["name"] for n in nodes} == {n["name"] for n in self.cluster["nodes"]}, 'Validation failed: {n["metadata"]["name"] for n in nodes} == {n["name"] for n in self.cluster["nodes"]}')
        for node in nodes:
            require(any(c["type"] == "Ready" and c["status"] == "True" for c in node["status"]["conditions"]), 'Validation failed: any(c["type"] == "Ready" and c["status"] == "True" for c in node["status"]["conditions"])')
            spec = next(n for n in self.cluster["nodes"] if n["name"] == node["metadata"]["name"])
            budget = self.cluster["budget"]
            cpu = Decimal(str(spec["cpus"])) - quantity(budget["systemReserved"]["cpu"]) - quantity(budget["kubeReserved"]["cpu"])
            memory = spec["memoryMiB"] * 1024**2 - quantity(budget["systemReserved"]["memory"]) - quantity(budget["kubeReserved"]["memory"]) - quantity(budget["evictionHard"]["memory.available"])
            require(quantity(node["status"]["allocatable"]["cpu"]) == cpu, 'Validation failed: quantity(node["status"]["allocatable"]["cpu"]) == cpu')
            require(quantity(node["status"]["allocatable"]["memory"]) == memory, 'Validation failed: quantity(node["status"]["allocatable"]["memory"]) == memory')
        namespace = self.run(self.kube + ["get", "namespace", self.config["namespace"], "--ignore-not-found", "-o", "json"])
        if namespace.strip():
            require(json.loads(namespace)["metadata"].get("labels", {}).get("course.retail/managed-by") == "environment", "Namespace ownership mismatch")
            require(not self.get("get", "hpa", "-n", self.config["namespace"])["items"], "Active HPA: stop via the mode owner first")
        pods = self.get("get", "pods", "-A")["items"]
        remaining = {}
        for node in nodes:
            if "node-role.kubernetes.io/control-plane" in node["metadata"].get("labels", {}):
                continue
            remaining[node["metadata"]["name"]] = [quantity(node["status"]["allocatable"][k]) for k in ("cpu", "memory")]
        for pod in pods:
            if pod["metadata"]["namespace"] == self.config["namespace"] or pod["status"]["phase"] in ("Succeeded", "Failed"):
                continue
            node = pod["spec"].get("nodeName")
            if node in remaining:
                requests = effective_requests(pod)
                for j, k in enumerate(("cpu", "memory")):
                    remaining[node][j] -= requests[k]
        requested = []
        for item in rendered["items"]:
            if item["kind"] in ("Deployment", "StatefulSet"):
                containers = item["spec"]["template"]["spec"]["containers"]
                requested.append((item["metadata"]["name"], [sum(quantity(c["resources"]["requests"][k]) for c in containers) for k in ("cpu", "memory")]))
        total = [sum(r[j] for _, r in requested) for j in (0, 1)]
        quota = next(i for i in rendered["items"] if i["kind"] == "ResourceQuota")["spec"]["hard"]
        require(total[0] <= quantity(quota["requests.cpu"]) <= sum(r[0] for r in remaining.values()), 'Validation failed: total[0] <= quantity(quota["requests.cpu"]) <= sum(r[0] for r in remaining.values())')
        require(total[1] <= quantity(quota["requests.memory"]) <= sum(r[1] for r in remaining.values()), 'Validation failed: total[1] <= quantity(quota["requests.memory"]) <= sum(r[1] for r in remaining.values())')
        placement = {}
        for name, req in sorted(requested, key=lambda r: r[1][1], reverse=True):
            fits = [n for n, r in remaining.items() if all(r[j] >= req[j] for j in (0, 1))]
            require(fits, f"No worker can fit {name}")
            node = max(fits, key=lambda n: remaining[n][1])
            placement[name] = node
            remaining[node] = [remaining[node][j] - req[j] for j in (0, 1)]
        return self.save("preflight", {"passed": True, "baselineCpuMilli": int(total[0]*1000), "baselineMemoryMi": int(total[1]/1024**2), "quota": quota, "illustrativePlacement": placement, "note": "Placement is a feasibility check, not a scheduler reservation; existing PVC node affinity is checked by actual rollout."})

    def _deploy_baseline(self):
        rendered = self.render()
        self.preflight(rendered)
        locked = read_json(self.image_lock)["images"]
        image_checks = []
        for node in self.cluster["nodes"]:
            if node["role"] != "worker":
                continue
            images = json.loads(self.run(self.docker + ["exec", node["name"], "crictl", "images", "-o", "json"]))["images"]
            for expected in locked:
                actual = next((i for i in images if "docker.io/" + expected["localRef"] in i.get("repoTags", [])), None)
                require(actual is not None and actual["id"] == expected["imageId"], f"Image missing or changed on {node['name']}: {expected['name']}")
                image_checks.append({"node":node["name"], "image":expected["name"], "imageId":actual["id"]})
        self.save("node-images", image_checks)
        business = self.config["businessServices"]
        apps = [i for i in rendered["items"] if i["kind"] == "Deployment" and i["metadata"]["name"] in business]
        infrastructure = [i for i in rendered["items"] if i not in apps]
        print("Applying backends before business services", flush=True)
        self.apply_objects(infrastructure)
        for volume in self.config["restoreVolumes"]:
            self.wait_workload(volume["kind"], volume["workload"], 1)
        self.ensure_dynamodb_table()
        self.apply_objects(apps)
        for name in business:
            self.wait_workload("deployment", name)
        return self.verify()

    def verify(self):
        ns = self.config["namespace"]
        pods = self.get("get", "pods", "-n", ns)["items"]
        pvc = self.get("get", "pvc", "-n", ns)["items"]
        deployments = self.get("get", "deployment", "-n", ns)["items"]
        stateful = self.get("get", "statefulset", "-n", ns)["items"]
        hpa = self.get("get", "hpa", "-n", ns)["items"]
        self.save("pods", pods)
        self.save("pvc", pvc)
        self.save("workloads", deployments + stateful)
        require(len(deployments) == 7 and len(stateful) == 1, "Unexpected workload set")
        require(len(pvc) == 3 and all(p["status"]["phase"] == "Bound" for p in pvc), 'Validation failed: len(pvc) == 3 and all(p["status"]["phase"] == "Bound" for p in pvc)')
        active = [p for p in pods if not p["metadata"].get("deletionTimestamp") and p["status"]["phase"] not in ("Succeeded", "Failed")]
        require(len(active) >= 8 and all(any(c["type"] == "Ready" and c["status"] == "True" for c in p["status"].get("conditions", [])) for p in active), 'Validation failed: len(active) >= 8 and all(any(c["type"] == "Ready" and c["status"] == "True" for c in p["status"].get("conditions", [])) for p in active)')
        current = self.status()
        require(current["mode"] in ("B0", "B1", "B2"), "Platform has incomplete or conflicting controller state")
        desired_total = 0
        for workload in deployments + stateful:
            name = workload["metadata"]["name"]
            desired = workload["spec"].get("replicas", 1)
            desired_total += desired
            if name in self.config["candidateScalingServices"] and current["mode"] != "B0":
                require(self.config["modes"]["B1"]["minReplicas"] <= desired <= self.config["modes"]["B1"]["maxReplicas"], "Target replicas outside shared bounds")
            else:
                expected = self.config["modes"]["B0"]["replicas"].get(name, 1)
                require(desired == expected, "Fixed replica allocation changed: " + name)
            status = workload.get("status", {})
            require(status.get("observedGeneration", 0) >= workload["metadata"]["generation"]
                    and status.get("replicas", 0) == desired and status.get("readyReplicas", 0) == desired,
                    "Workload has not converged: " + name)
        require(len(active) == desired_total, "Unexpected active Pods")
        if current["mode"] == "B1":
            expected_hpas = {h["metadata"]["name"]:h["spec"] for h in self.hpa_objects()}
            for h in hpa:
                require(h["metadata"].get("labels", {}).get("course.retail/managed-by") == "environment", "Unowned HPA")
                expected = expected_hpas.get(h["metadata"]["name"])
                require(expected is not None and all(h["spec"].get(k) == expected[k] for k in ("scaleTargetRef", "minReplicas", "maxReplicas", "metrics", "behavior")), "HPA configuration drift")
        return {"passed": True, "namespace": ns, "readyPods": len(active), "boundPVCs": len(pvc), "hpaCount": len(hpa), "businessServices": self.config["businessServices"], "mode": current["mode"], "metricsApiInstalled": any(a["metadata"]["name"] == "v1beta1.metrics.k8s.io" for a in self.get("get", "apiservices")["items"])}

    @contextmanager
    def forward(self, resource="service/ui", remote=80):
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        with (self.evidence / f"forward-{port}.log").open("w", encoding="utf-8") as log:
            process = subprocess.Popen(self.kube + ["-n", self.config["namespace"], "port-forward", "--address=127.0.0.1", resource, f"{port}:{remote}"], stdout=log, stderr=subprocess.STDOUT, env=self.env)
            try:
                for _ in range(150):
                    if process.poll() is not None:
                        raise RuntimeError("Port-forward exited")
                    try:
                        with socket.create_connection(("127.0.0.1", port), timeout=.2):
                            break
                    except OSError:
                        time.sleep(.2)
                else:
                    raise RuntimeError("Port-forward readiness timed out")
                yield f"http://127.0.0.1:{port}"
            finally:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()

    def order_ids(self):
        text = self.run(self.kube + ["-n", self.config["namespace"], "exec", "statefulset/orders-postgresql", "--", "psql", "-U", "orders", "-d", "orders", "-At", "-c", "SELECT coalesce(json_agg(id), '[]'::json) FROM orders;"])
        return set(json.loads(text.strip()))

    def _smoke(self):
        self.verify()
        before = self.order_ids()
        jar = CookieJar()
        opener = build_opener(ProxyHandler({}), HTTPCookieProcessor(jar))
        steps = []
        with self.forward() as base:
            def request(path, form=None):
                data = urlencode(form).encode() if form is not None else None
                with opener.open(Request(base+path, data=data), timeout=45) as response:
                    body = response.read().decode()
                    steps.append({"path":path, "method":"POST" if form is not None else "GET", "status":response.status, "bytes":len(body)})
                    self.save("http-steps", steps)
                    return body
            request("/home")
            products = json.loads(request("/proxy/catalog/products"))
            require(products and products[0]["id"], 'Validation failed: products and products[0]["id"]')
            product = products[0]
            request("/catalog/" + product["id"])
            request("/cart", {"productId":product["id"], "quantity":1})
            cart = request("/cart")
            require(product["name"] in unescape(cart), "Added product missing from cart page")
            request("/checkout")
            shipping = request("/checkout", {"firstName":"Course", "lastName":"Smoke", "email":"course-smoke@example.com", "address1":"100 Main Street", "address2":"", "city":"Anytown", "state":"CA", "zipCode":"11111"})
            tokens = re.findall(r'<input[^>]*name="(?:token|delivery-[^"]+)"[^>]*value="([^"]+)"', shipping)
            if not tokens:
                tokens = re.findall(r'<input[^>]*value="([^"]+)"[^>]*name="(?:token|delivery-[^"]+)"', shipping)
            (self.evidence / "checkout-delivery.html").write_text(shipping, encoding="utf-8")
            require(tokens, "No delivery option on checkout page")
            request("/checkout/delivery", {"token":tokens[0]})
            confirmation = request("/checkout/payment", {"cardHolder":"Course Smoke", "cardNumber":"1234567890123456", "expiryDate":"01/35", "cvc":"123"})
        after = self.order_ids()
        created = after-before
        require(len(created) == 1 and next(iter(created)) in confirmation, "UI confirmation must match a new PostgreSQL order")
        require(product["name"] in unescape(confirmation), "Ordered product missing from confirmation page")
        return {"passed":True, "productId":product["id"], "createdOrderId":next(iter(created)), "postgresOrderCountBefore":len(before), "postgresOrderCountAfter":len(after), "sessionCount":len([c for c in jar if c.name=='SESSIONID']), "steps":steps, "scope":"One UI shopping flow through Service endpoints with PostgreSQL order verification. Payment/shipping are simulated. Not a load or scaling experiment."}

    def build_catalog(self):
        source_root = ROOT / "course/.local/retail-upstream"
        source_root.mkdir(parents=True, exist_ok=True)
        archive = source_root / "source.zip"
        if not archive.exists():
            archive.write_bytes(urlopen(self.upstream["sourceUrl"], timeout=60).read())
        require(hashlib.sha256(archive.read_bytes()).hexdigest() == self.upstream["sourceArchiveSha256"], 'Validation failed: hashlib.sha256(archive.read_bytes()).hexdigest() == self.upstream["sourceArchiveSha256"]')
        source = source_root / f"retail-store-sample-app-{self.upstream['commit']}"
        with zipfile.ZipFile(archive) as zipped:
            for member in zipped.infolist():
                target = (source_root / member.filename).resolve()
                require(target.is_relative_to(source_root.resolve()), "Unsafe archive path")
                if not target.exists():
                    zipped.extract(member, source_root)
                if "/src/catalog/" in member.filename and not member.is_dir():
                    require(target.read_bytes() == zipped.read(member), f"Modified upstream source: {member.filename}")
        tag = f"retail-course/catalog-source:{self.upstream['tag']}-{self.upstream['commit'][:12]}"
        dockerfile = source / "src/catalog/Dockerfile"
        print("Building unmodified Catalog using its upstream Dockerfile", flush=True)
        self.run(self.docker + ["buildx", "build", "--load", "--progress=plain", "--metadata-file", str(self.evidence / "build-metadata.json"),
                               "--label", "org.opencontainers.image.revision=" + self.upstream["commit"],
                               "--label", "org.opencontainers.image.source=" + self.upstream["repository"],
                               "-t", tag, str(source / "src/catalog")], timeout=1800)
        info = json.loads(self.run(self.docker + ["image", "inspect", tag]))[0]
        state = {"sourceCommit":self.upstream["commit"], "dockerfileSha256":hashlib.sha256(dockerfile.read_bytes()).hexdigest(), "image":tag, "imageId":info["Id"], "note":"Unmodified upstream Dockerfile uses a floating Amazon Linux base, package updates and Go dependencies. This is a build exercise, not a bit-identical reproduction of the official image."}
        write_json(self.local / "catalog-source.json", state)
        return {"passed":True, **state}

    def _verify_source(self):
        self.verify()
        state = read_json(self.local / "catalog-source.json")
        require(state["sourceCommit"] == self.upstream["commit"], 'Validation failed: state["sourceCommit"] == self.upstream["commit"]')
        info = json.loads(self.run(self.docker + ["image", "inspect", state["image"]]))[0]
        require(info["Id"] == state["imageId"], 'Validation failed: info["Id"] == state["imageId"]')
        self.kind_load([state["image"]])
        baseline = next(i["localRef"] for i in read_json(self.image_lock)["images"] if i["name"] == "catalog")
        ns = self.config["namespace"]
        current = self.get("get", "deployment", "catalog", "-n", ns)
        require(current["spec"]["replicas"] == 1, "Source exercise requires the idle single-replica baseline")
        require(current["spec"]["template"]["spec"]["containers"][0]["image"] == baseline, 'Validation failed: current["spec"]["template"]["spec"]["containers"][0]["image"] == baseline')
        try:
            self.run(self.kube + ["-n", ns, "set", "image", "deployment/catalog", "catalog=" + state["image"]])
            self.run(self.kube + ["-n", ns, "rollout", "status", "deployment/catalog", "--timeout=120s"], timeout=150)
            smoke = self.smoke()
        finally:
            print("Restoring locked official Catalog image", flush=True)
            self.run(self.kube + ["-n", ns, "set", "image", "deployment/catalog", "catalog=" + baseline])
            self.run(self.kube + ["-n", ns, "rollout", "status", "deployment/catalog", "--timeout=120s"], timeout=150)
        return {"passed":True, "sourceImage":state, "smoke":smoke, "restoredOfficialImage":baseline}


def main(argv=None):
    parser = argparse.ArgumentParser(description="Local retail baseline: pinned official images + Kustomize")
    parser.add_argument("command", choices=("images", "render", "deploy", "verify", "smoke", "serve", "build-catalog", "verify-source", "budget", "status", "switch", "restore", "acceptance"))
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--mode", choices=("B0", "B1", "B2"))
    parser.add_argument("--checks", help="Comma-separated acceptance checks; default all")
    args = parser.parse_args(argv)
    runner = RetailEnvironment(args.config, args.command)
    try:
        if args.command == "serve":
            print(f"UI: http://127.0.0.1:{runner.config['uiPort']} (Ctrl+C to stop)", flush=True)
            try:
                while True:
                    process = subprocess.Popen(runner.kube + ["-n", runner.config["namespace"], "port-forward", "--address=127.0.0.1", "service/ui", f"{runner.config['uiPort']}:80"])
                    write_json(runner.local / "ui-forward.json", {"pid":os.getpid(),"childPid":process.pid,"port":runner.config["uiPort"],"namespace":runner.config["namespace"],"context":runner.config["context"],"resource":"service/ui"})
                    process.wait()
                    print("UI tunnel ended; retrying after Pod/API recovery", flush=True)
                    time.sleep(3)
            except KeyboardInterrupt:
                process.terminate()
                process.wait(timeout=5)
            return 0
        if args.command == "switch":
            require(args.mode is not None, "switch requires --mode")
            result = runner.switch_mode(args.mode)
        elif args.command == "acceptance":
            result = runner.acceptance(args.checks.split(",") if args.checks else None)
        else:
            result = getattr(runner, args.command.replace("-", "_"))()
        if args.command == "render":
            result = {"passed": True, "resources": len(result["items"]), "manifest": str((runner.evidence / "rendered.json").relative_to(ROOT))}
        result = {"checkedAt":datetime.now(timezone.utc).isoformat(), "command":args.command, **result}
        runner.save("result", result)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        print(f"Evidence: {runner.evidence.relative_to(ROOT)}", flush=True)
        return 0 if result.get("passed", True) else 1
    except Exception as error:
        runner.save("result", {"passed":False, "command":args.command, "error":str(error), "checkedAt":datetime.now(timezone.utc).isoformat()})
        print(str(error), flush=True)
        print(f"Evidence: {runner.evidence.relative_to(ROOT)}", flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
