"""T01 自有平台验收。不是 S0、正式对照或 T04 连续性实验。"""
from decimal import ROUND_CEILING
import json
from pathlib import Path
import re
import subprocess
import sys
import time
from uuid import uuid4

from lib.kubernetes import effective_requests, quantity, read_resources
from .platform import OWNER, require, utc


def seed(e):
    customer = "t01-" + uuid4().hex
    product = e.service_http("http://catalog/catalog/products")[0]
    e.service_http(f"http://carts/carts/{customer}/items", "POST",
                   {"itemId":product["id"],"quantity":1,"unitPrice":int(product["price"])})
    item = {"id":product["id"],"name":product["name"],"quantity":1,"price":int(product["price"])}
    address = {"firstName":"Course","lastName":"Acceptance","address1":"100 Main Street",
               "city":"Anytown","state":"CA","zip":"11111","email":"t01@example.com"}
    checkout = e.service_http(f"http://checkout/checkout/{customer}/update", "POST",
                             {"items":[item],"shippingAddress":address})
    cart = e.service_http(f"http://carts/carts/{customer}/items")
    require(cart and cart[0]["itemId"] == product["id"], "Cart seed failed")
    return {"customer":customer,"cart":cart,"checkout":checkout,"product":product}


def assert_seed(e, fixture):
    customer = fixture["customer"]
    require(e.service_http(f"http://carts/carts/{customer}/items") == fixture["cart"], "Shared cart data changed")
    require(e.service_http(f"http://checkout/checkout/{customer}") == fixture["checkout"], "Shared checkout data changed")


def check_budget(e):
    report = e.budget()
    ns = e.config["namespace"]
    quota_name = "quota-reject-"+uuid4().hex[:8]
    pod = {"apiVersion":"v1","kind":"Pod","metadata":{"name":quota_name,"namespace":ns,"labels":OWNER},
           "spec":{"restartPolicy":"Never","automountServiceAccountToken":False,"containers":[{"name":"probe","image":e.cluster["images"]["helper"],"imagePullPolicy":"Never","command":["sleep","60"],"resources":{"requests":{"cpu":"4000m","memory":"16Mi"}}}]}}
    try:
        e.run(e.kube+["create","-f","-"],stdin=json.dumps(pod))
    except RuntimeError as error:
        require("exceeded quota" in str(error).lower(), "Expected a quota admission rejection")
        rejection = str(error)
    else:
        e.run(e.kube+["delete","pod",quota_name,"-n",ns,"--wait=true"])
        raise ValueError("Quota probe was admitted unexpectedly")
    require(e.optional("pod",quota_name,ns) is None, "Rejected Pod must not exist")
    data = read_resources(kubeconfig=e.kubeconfig_path,context=e.config["context"],namespace=ns,deployments=e.config["businessServices"],timeout_seconds=30)
    workers = {n["name"] for n in e.cluster["nodes"] if n["role"] == "worker"}
    maximum = max(quantity(n["freeCpuMilli"]) for n in data["nodeResources"] if n["name"] in workers)
    request = int(maximum.to_integral_value(rounding=ROUND_CEILING))+1
    quota = e.get("get","resourcequota","retail-budget","-n",ns)["status"]
    free = quantity(quota["hard"]["requests.cpu"])-quantity(quota["used"].get("requests.cpu","0"))
    require(request/1000 < free, "No safe aggregate-budget/per-node fragmentation probe available")
    name = "pending-probe-"+uuid4().hex[:8]
    pod["metadata"]["name"] = name
    pod["spec"]["containers"][0]["resources"]["requests"]["cpu"] = str(request)+"m"
    pod["spec"]["affinity"] = {"nodeAffinity":{"requiredDuringSchedulingIgnoredDuringExecution":{"nodeSelectorTerms":[{"matchExpressions":[{"key":"node-role.kubernetes.io/control-plane","operator":"DoesNotExist"}]}]}}}
    try:
        e.apply_objects([pod])
        def pending():
            obj = e.get("get","pod",name,"-n",ns)
            conditions = obj["status"].get("conditions",[])
            if obj["status"]["phase"] == "Pending" and any(c.get("reason") == "Unschedulable" and "Insufficient" in c.get("message","") for c in conditions):
                return obj
            return False
        pending_pod = e.wait_for("Resource-limited Pending probe",pending,timeout=45)
        e.save("budget-pending",pending_pod)
    finally:
        e.run(e.kube+["delete","pod",name,"-n",ns,"--ignore-not-found","--wait=true","--grace-period=1"])
    return {"passed":True,"budget":report,"quotaRejection":rejection,"pendingPodUid":pending_pod["metadata"]["uid"],"pendingCpuRequestMilli":request}


def check_ownership(e):
    e.switch_mode("B0")
    e.switch_mode("B0")
    e.switch_mode("B1")
    e.switch_mode("B1")
    before = e.get("get","hpa","-n",e.config["namespace"])["items"]
    try:
        e.switch_mode("B2")
    except ValueError as error:
        require("not been delivered" in str(error), "Unexpected B2 failure")
        missing = str(error)
    else:
        raise ValueError("Undelivered B2 must not start")
    after = e.get("get","hpa","-n",e.config["namespace"])["items"]
    require({h["metadata"]["uid"] for h in before} == {h["metadata"]["uid"] for h in after}, "Failed B2 request altered B1")
    command = [sys.executable,"-B",str(Path(__file__).with_name("retail.py")),"switch","--config",str(e.config_path),"--mode","B0"]
    competing = subprocess.run(command,capture_output=True,text=True,encoding="utf-8",timeout=45)
    require(competing.returncode != 0 and "Lease" in competing.stdout, "Concurrent operation was not rejected")
    e.save("competing-operation",{"exitCode":competing.returncode,"stdout":competing.stdout,"stderr":competing.stderr})
    require(e.status()["mode"] == "B1", "Rejected concurrent operation changed controller ownership")
    e.switch_mode("B0")
    return {"passed":True,"sequence":["B0","B0","B1","B1","B2 rejected preserving B1","concurrent B0 rejected","B0"],"b2Dependency":missing}


def metrics_count(e, pod, service):
    path = "/metrics" if service == "catalog" else "/actuator/prometheus"
    text = e.service_http(f"http://{pod['status']['podIP']}:8080{path}")
    matches = []
    for line in text.splitlines():
        if line.startswith("#"):
            continue
        if service == "catalog":
            selected = line.startswith("gin_requests_total{") and '/catalog/products' in line
        else:
            selected = line.startswith("http_server_requests_seconds_count{") and '/carts/{customerId}/items' in line and 'method="GET"' in line
        if selected:
            matches.append(float(line.split()[-1]))
    return sum(matches), text


def burst(e, url, count=100):
    script = "const h=require('http');let n=0,ok=0,errors=0;function next(){if(n++>=100){if(ok+errors===100)console.log(JSON.stringify({ok,errors}));return}h.get(process.argv[1],{agent:false},r=>{r.resume();r.on('end',()=>{if(r.statusCode===200)ok++;else errors++;next()})}).on('error',()=>{errors++;next()})}for(let i=0;i<8;i++)next();"
    result = json.loads(e.run(e.kube+["exec","-n",e.config["namespace"],"deployment/checkout","--","node","-e",script,url]))
    require(result["ok"] == count and result["errors"] == 0, "Service burst had failures")
    return result


def check_shared(e):
    fixture = seed(e)
    try:
        for name in ("catalog","carts","checkout"):
            e.scale("deployment",name,2)
        direct = []
        for service in ("carts","checkout"):
            path = f"/carts/{fixture['customer']}/items" if service == "carts" else f"/checkout/{fixture['customer']}"
            for pod in e.workload_pods("deployment",service):
                actual = e.service_http(f"http://{pod['status']['podIP']}:8080{path}")
                require(actual == fixture["cart" if service == "carts" else "checkout"], "Cross-replica state mismatch")
                direct.append({"service":service,"podUid":pod["metadata"]["uid"],"node":pod["spec"]["nodeName"],"sameState":True})
        other = e.service_http("http://carts/carts/t01-isolated-"+uuid4().hex+"/items")
        require(other == [], "Separate cart sessions share state")
        receiving = []
        for service in ("catalog","carts"):
            pods = e.workload_pods("deployment",service)
            before = {p["metadata"]["uid"]:metrics_count(e,p,service)[0] for p in pods}
            url = "http://catalog/catalog/products" if service == "catalog" else f"http://carts/carts/{fixture['customer']}/items"
            burst(e,url)
            for pod in pods:
                count, raw = metrics_count(e,pod,service)
                e.save("metrics-"+pod["metadata"]["uid"],{"raw":raw})
                delta = count-before[pod["metadata"]["uid"]]
                require(delta > 0, f"No Service traffic reached {pod['metadata']['name']}")
                receiving.append({"service":service,"podUid":pod["metadata"]["uid"],"node":pod["spec"]["nodeName"],"businessRequests":delta})
        return {"passed":True,"sharedState":direct,"serviceTraffic":receiving,"sessionIsolation":True,"scope":"Direct Pod reads prove shared state; separate Service requests and per-Pod counters prove multi-instance routing."}
    finally:
        for name in ("checkout","carts","catalog"):
            e.scale("deployment",name,1)


def check_persistence(e):
    fixture = seed(e)
    shopping = e.smoke()
    orders = e.order_ids()
    time.sleep(2)  # Redis appendonly everysec must have time to fsync before restart.
    results = []
    for volume in e.config["restoreVolumes"]:
        before = e.workload_pods(volume["kind"],volume["workload"])
        e.run(e.kube+["rollout","restart",volume["kind"]+"/"+volume["workload"],"-n",e.config["namespace"]])
        old = {p["metadata"]["uid"] for p in before}
        e.wait_for("Backend replacement",lambda: bool(e.workload_pods(volume["kind"],volume["workload"])) and not any(p["metadata"]["uid"] in old for p in e.workload_pods(volume["kind"],volume["workload"])))
        e.wait_workload(volume["kind"],volume["workload"],1)
        assert_seed(e,fixture)
        require(e.order_ids() == orders, "Orders lost after backend restart")
        results.append({"backend":volume["workload"],"oldPodUids":sorted(old),"newPodUids":[p["metadata"]["uid"] for p in e.workload_pods(volume["kind"],volume["workload"])],"statePreserved":True})
    return {"passed":True,"backends":results,"shoppingOrderId":shopping["createdOrderId"],"fixtureCustomer":fixture["customer"]}


def load_process(e, url, seconds, concurrency, label):
    script = Path(__file__).with_name("http_load.js").read_text(encoding="utf-8")
    path = e.evidence/(label+"-load.log")
    output = path.open("w",encoding="utf-8")
    process = subprocess.Popen(e.kube+["exec","-n",e.config["namespace"],"deployment/checkout","--","node","-e",script,
                                      json.dumps({"url":url,"seconds":seconds,"concurrency":concurrency})],
                               stdout=output,stderr=subprocess.STDOUT,env=e.env)
    return process, output, path


def snapshot(e, service):
    hpa = e.optional("hpa",service+"-cpu",e.config["namespace"])
    obj = e.get("get","deployment",service,"-n",e.config["namespace"])
    pods = e.workload_pods("deployment",service)
    return {"at":utc().isoformat(),"service":service,"desired":obj["spec"]["replicas"],"actual":obj.get("status",{}).get("replicas",0),"ready":obj.get("status",{}).get("readyReplicas",0),"pods":[{"uid":p["metadata"]["uid"],"phase":p["status"]["phase"],"conditions":p["status"].get("conditions",[])} for p in pods],"hpa":hpa.get("status",{}) if hpa else None}


def check_hpa(e, service):
    require(e.metrics_available(), "Metrics unavailable")
    fixture = seed(e)
    url = "http://catalog/catalog/products" if service == "catalog" else f"http://carts/carts/{fixture['customer']}/items"
    timeline = []
    process, stream, path = load_process(e,url,15,32,service+"-b0")
    try:
        while process.poll() is None:
            e.check_lease()
            row = snapshot(e,service)
            require(row["desired"] == e.config["modes"]["B0"]["replicas"][service], "B0 changed under load")
            timeline.append({"phase":"B0",**row})
            time.sleep(3)
        require(process.returncode == 0, "B0 diagnostic load failed")
    finally:
        stream.close()
    baseline_load = json.loads(path.read_text(encoding="utf-8").strip().splitlines()[-1])
    require(baseline_load["completed"] > 0, "No real business requests completed")
    # Let the CPU observation window return to idle before starting the HPA run.
    time.sleep(25)
    e.switch_mode("B1")
    process, stream, path = load_process(e,url,75,64,service+"-b1")
    expanded = False
    try:
        while process.poll() is None:
            e.check_lease()
            row = snapshot(e,service)
            timeline.append({"phase":"B1-load",**row})
            e.save(service+"-timeline",timeline)
            if row["ready"] >= 2:
                expanded = True
            time.sleep(5)
        require(process.returncode == 0, "B1 diagnostic load failed")
    finally:
        stream.close()
    actual_load = json.loads(path.read_text(encoding="utf-8").strip().splitlines()[-1])
    require(actual_load["completed"] > 0, "No real B1 requests completed")
    try:
        require(expanded, f"Real traffic did not cause {service} HPA expansion; thresholds unchanged")
        def down():
            row = snapshot(e,service)
            timeline.append({"phase":"B1-idle",**row})
            e.save(service+"-timeline",timeline)
            return row["desired"] == 1 and row["ready"] == 1 and row["actual"] == 1
        e.wait_for("HPA downscale "+service,down,timeout=300)
        return {"passed":True,"service":service,"baselineLoad":baseline_load,"hpaLoad":actual_load,"maxReady":max(r["ready"] for r in timeline),"timeline":timeline,"scope":"Real service CPU HPA wiring test, not S0 or sustainable throughput. Generator runs as a bounded Node process in the fixed Checkout Pod."}
    finally:
        e.switch_mode("B0")


def check_restart(e):
    fingerprint = e.catalog_fingerprint()
    counts = e.data_counts()
    before = e.get("get","pvc","-n",e.config["namespace"])["items"]
    containers = json.loads(e.run(e.docker+["inspect"]+[n["name"] for n in e.cluster["nodes"]]))
    for node in containers:
        require(node["Config"]["Labels"].get("io.x-k8s.kind.cluster") == e.cluster["cluster"]["name"], "Container ownership mismatch")
    # API outage is bounded by starting the same containers immediately; never rebuild.
    names = [n["name"] for n in e.cluster["nodes"]]
    try:
        e.run(e.docker+["stop","--time","20"]+names,timeout=100)
    finally:
        e.run(e.docker+["start"]+names,timeout=90)
    def ready():
        try:
            e.validate_cluster()
            return True
        except Exception:
            return False
    e.wait_for("Existing cluster restart",ready,timeout=180)
    for volume in e.config["restoreVolumes"]:
        e.wait_workload(volume["kind"],volume["workload"],1)
    for name in e.config["businessServices"]:
        e.wait_workload("deployment",name)
    e.wait_workload("deployment",e.platform["reservationDeployment"],1,e.control_ns)
    require(e.catalog_fingerprint() == fingerprint and e.data_counts() == counts, "Restart changed application data")
    after = e.get("get","pvc","-n",e.config["namespace"])["items"]
    require({c["metadata"]["uid"] for c in before} == {c["metadata"]["uid"] for c in after}, "Restart replaced PVCs")
    e.wait_for("Metrics recovered",e.metrics_available,timeout=150)
    return {"passed":True,"sameContainers":True,"samePVCs":True,"sameData":counts,"scope":"Stop/start existing node containers; not a Windows or Docker Desktop reboot."}


def check_restore(e):
    first = e.restore()
    second = e.restore()
    require(first["dataCounts"] == second["dataCounts"] == {"orders":0,"cartItems":0,"checkoutKeys":0}, "Restore is not idempotent")
    return {"passed":True,"first":first,"second":second}


CHECKS = {"budget":check_budget,"ownership":check_ownership,"shared":check_shared,
          "persistence":check_persistence,"hpa-catalog":lambda e:check_hpa(e,"catalog"),
          "hpa-carts":lambda e:check_hpa(e,"carts"),"restart":check_restart,"restore":check_restore}


def run_acceptance(e, checks=None):
    names = checks or list(CHECKS)
    require(all(n in CHECKS for n in names), "Unknown acceptance check")
    require(e.status()["mode"] == "B0", "Acceptance must start in stable B0")
    outcomes = {}
    try:
        for name in names:
            print("Acceptance: "+name,flush=True)
            try:
                outcomes[name] = CHECKS[name](e)
            except Exception as error:
                outcomes[name] = {"passed":False,"error":str(error)}
                try:
                    e.save(name+"-failure-status",e.status())
                    e.save(name+"-failure-events",e.get("get","events","-n",e.config["namespace"]))
                except Exception:
                    pass
                e.save("check-"+name,outcomes[name])
                raise
            e.save("check-"+name,outcomes[name])
    finally:
        e.save("acceptance-progress",outcomes)
        if e.status()["mode"] not in ("restore-failed","restoring"):
            e.switch_mode("B0")
            if e.data_counts() != {"orders":0,"cartItems":0,"checkoutKeys":0}:
                e.restore()
    verification = e.verify()
    return {"passed":all(v["passed"] for v in outcomes.values()),"checks":outcomes,"finalState":verification,
            "finalDataCounts":e.data_counts(),"dependencies":{"B2":"awaiting T03 real controller integration","S0":"awaiting T05 capacity calibration and parameter freeze"},
            "scope":"T01 platform acceptance only; no formal experiment number assigned."}
