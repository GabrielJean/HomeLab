"""Run python3 build.py to regenerate the four provisioned dashboards."""
import json
from pathlib import Path

RATE = "[$__rate_interval]"
LOAD = ("green", (0.75, "orange"), (0.9, "red"))
FAULT = ("green", (1, "red"))
READY = ("red", (1, "green"))
BLUE, PURPLE = "light-blue", "purple"
MCPU = "suffix: mCPU"


def thresholds(scale):
    base, *steps = scale
    return dict(mode="absolute", steps=[dict(value=None, color=base)] +
                [dict(value=v, color=c) for v, c in steps])


class Dashboard:
    def __init__(self, home, kind):
        self.home = home
        self.uid = f"talos-{home}-{kind}"
        self.ds = dict(type="prometheus", uid=f"home{home}")
        self.panels, self.variables = [], []
        self.x = self.y = 0
        self.links = []
        for n in (home, 3 - home):
            for key, label in (("cluster", "Cluster"), ("apps", "Applications")):
                uid = f"talos-{n}-{key}"
                if uid != self.uid:
                    self.links.append(dict(type="link", title=f"Talos-{n} · {label}",
                                           url="/d/" + uid, keepTime=True))

    def save(self, title):
        assert self.x == 0
        doc = dict(uid=self.uid, title=f"Talos-{self.home} · {title}", schemaVersion=39,
                   tags=[f"talos-{self.home}", title.lower()], editable=False,
                   time={"from": "now-3h", "to": "now"}, refresh="1m", graphTooltip=1,
                   links=self.links, templating=dict(list=self.variables), panels=self.panels)
        Path(__file__).with_name(self.uid + ".json").write_text(json.dumps(doc, indent=2) + "\n")

    def variable(self, name, selector):
        q = f"label_values({selector}, {name})"
        self.variables.append(dict(name=name, label=name.title(), type="query", datasource=self.ds,
                                   query=dict(query=q, refId="StandardVariableQuery"), definition=q,
                                   refresh=2, sort=1, multi=True, includeAll=True, allValue=".*",
                                   current=dict(text="All", value="$__all")))

    def query_variable(self, name, expr):
        q = f"query_result(group by({name})({expr}))"
        self.variables.append(dict(name=name, label=name.title(), type="query", datasource=self.ds,
                                   query=dict(query=q, refId="StandardVariableQuery"), definition=q,
                                   regex=f'/{name}="([^"]+)"/', refresh=2, sort=1, multi=True,
                                   includeAll=True, allValue=".*", current=dict(text="All", value="$__all")))

    def panel(self, title, kind, w, h, queries=(), unit="short", color=None, **options):
        pos = dict(x=self.x, y=self.y, w=w, h=h)
        self.x += w
        if self.x == 24:
            self.x = 0
            self.y += h
        p = dict(id=len(self.panels)+1, title=title, type=kind, gridPos=pos)
        self.panels.append(p)
        if kind == "row":
            p.update(collapsed=False, panels=[])
            return
        field = dict(unit=unit, min=0, color=dict(mode="palette-classic"))
        if isinstance(color, tuple):
            field.update(color=dict(mode="thresholds"), thresholds=thresholds(color))
        elif color:
            field.update(color=dict(mode="fixed", fixedColor=color))
        if unit == "percentunit":
            field.update(decimals=1)
            if kind != "timeseries":
                field.update(max=1)
        if unit == MCPU:
            field.update(decimals=2 if kind != "timeseries" else 1)
        if kind == "timeseries":
            field.update(custom=dict(fillOpacity=16, gradientMode="opacity", lineWidth=2,
                                     showPoints="never", lineInterpolation="linear"))
            options.update(legend=dict(displayMode="table", placement="bottom",
                                       calcs=["lastNotNull", "max"], showLegend=True),
                           tooltip=dict(mode="multi", sort="desc"))
        else:
            options.update(reduceOptions=dict(calcs=["lastNotNull"], fields="", values=False))
        instant = kind in ("bargauge", "table") or options.get("graphMode") == "none"
        p.update(datasource=self.ds, fieldConfig=dict(defaults=field, overrides=[]), options=options,
                 targets=[dict(refId=chr(65+i), expr=q, legendFormat=legend, instant=instant,
                               range=not instant, format="table" if kind == "table" else "time_series")
                          for i, (legend, q) in enumerate(queries)])
        return p

    def row(self, title):
        self.panel(title, "row", 24, 1)

    def card(self, title, q, unit, color):
        panel = self.panel("", "stat", 4, 3, [(title, q)], unit, color,
                           graphMode="none", textMode="value_and_name",
                           orientation="vertical", colorMode="value", justifyMode="center",
                           text=dict(titleSize=13, valueSize=23))
        panel["fieldConfig"]["defaults"]["displayName"] = title
        return panel

    def trend(self, title, unit, *queries, width=12):
        panel = self.panel(title, "timeseries", width, 7, queries, unit)
        for name, color in [("CPU busy", BLUE), ("Memory used", PURPLE),
                            ("Received", BLUE), ("Sent", "light-orange")]:
            if any(label == name for label, _ in queries):
                panel["fieldConfig"]["overrides"].append(dict(matcher=dict(id="byName", options=name),
                    properties=[dict(id="color", value=dict(mode="fixed", fixedColor=color))]))
        return panel

    def rank(self, title, q, unit, color, scope):
        p = self.panel(title, "bargauge", 12, 10, [("{{"+scope+"}}", f"topk(8, {q})")],
                       unit, color, orientation="horizontal", displayMode="basic",
                       showUnfilled=True, namePlacement="top", maxVizHeight=42, text=dict(titleSize=12, valueSize=14), valueMode="color")
        url = f"/d/talos-{self.home}-apps?" + "${__url_time_range}&var-" + scope + "=${__field.labels." + scope + "}"
        if scope == "workload":
            url += "&var-namespace=${__field.labels.namespace}&${view:queryparam}"
        p["fieldConfig"]["defaults"]["links"] = [dict(title="Inspect "+scope, url=url, oneClick=True)]


def cluster(home):
    d = Dashboard(home, "cluster")
    cpu = '1 - avg(rate(node_cpu_seconds_total{mode="idle"}' + RATE + '))'
    mem = '1 - sum(node_memory_MemAvailable_bytes) / sum(node_memory_MemTotal_bytes)'
    disk = '1 - node_filesystem_avail_bytes{mountpoint="/var"} / node_filesystem_size_bytes{mountpoint="/var"}'
    ready = 'kube_node_status_condition{condition="Ready",status="true"}'
    active = 'kube_pod_status_phase{phase=~"Running|Pending|Unknown"} == 1'
    unready = 'sum((kube_pod_status_ready{condition="true"} == bool 0) and on(namespace,pod) (' + active + '))'
    node = d.card("Node", ready, "short", READY)
    node["fieldConfig"]["defaults"]["mappings"] = [dict(type="value", options={
        "1": dict(text="Ready", color="green"), "0": dict(text="Not ready", color="red")})]
    d.card("Unready pods", unready, "short", FAULT)
    d.card("Targets down", "sum(up == bool 0)", "short", FAULT)
    d.card("CPU busy", cpu, "percentunit", LOAD)
    d.card("Memory used", mem, "percentunit", LOAD)
    d.card("Disk · /var", disk, "percentunit", LOAD)
    d.row("Host capacity")
    d.trend("CPU and memory", "percentunit", ("CPU busy", cpu), ("Memory used", mem))
    d.trend("Free disk space · /var", "bytes", ("Available", 'node_filesystem_avail_bytes{mountpoint="/var"}'))
    d.row("Top namespaces   /   Select a bar to inspect applications")
    d.rank("CPU · millicores", '1000 * sum by(namespace)(rate(container_cpu_usage_seconds_total{container!="",container!="POD"}'
           + RATE + '))', MCPU, BLUE, "namespace")
    d.rank("Working memory", 'sum by(namespace)(container_memory_working_set_bytes{container!="",container!="POD"})',
           "bytes", PURPLE, "namespace")
    d.row("Traffic and disk activity")
    # node-exporter uses its own network namespace. The root cgroup reports host counters.
    d.trend("Host network · eth0", "Bps", *[
        (label, 'rate(container_network_' + key + '_bytes_total{id="/",interface="eth0"}' + RATE + ')')
        for label, key in [("Received", "receive"), ("Sent", "transmit")]])
    d.trend("Disk throughput · sda", "Bps", *[(label, 'rate(node_disk_'+key+'_bytes_total{device="sda"}'+RATE+')')
                                            for label, key in [("Read", "read"), ("Write", "written")]])
    d.row("Kubernetes and monitoring")
    d.trend("Pod phases", "short", ("{{phase}}", 'sum by(phase)(kube_pod_status_phase)'))
    d.trend("Node pressure · 1 means active", "short",
            ("{{condition}}", 'kube_node_status_condition{condition=~".*Pressure",status="true"}'))
    d.panel("Scrape success · selected time range", "bargauge", 12, 7,
            [("{{job}}", 'avg by(job)(avg_over_time(up[$__range]))')], "percentunit",
            ("red", (0.95, "orange"), (0.999, "green")), orientation="horizontal", displayMode="basic")
    d.trend("Scrape duration", "s", ("{{job}}", "max by(job)(scrape_duration_seconds)"))
    d.save("Cluster")


def workloads(ns, match=".*"):
    """Map pods to their controller. Resolve ReplicaSets to Deployments via kube-state-metrics."""
    def label(expr, source):
        return f'label_replace({expr}, "workload", "$1", "{source}", "(.+)")'

    rs_filter = ns + ',created_by_kind="ReplicaSet"'
    rs = 'kube_pod_info{' + rs_filter + '}'
    owners = ('kube_replicaset_owner{' + ns + ',owner_kind="Deployment",owner_is_controller="true",'
              'owner_name=~"' + match + '"}')
    deployments = (rs + ' * on(namespace,created_by_name) group_left(workload) label_replace('
                   + label(owners, "owner_name") + ', "created_by_name", "$1", "replicaset", "(.+)")')
    # Static control-plane pods share a Node owner and must stay distinct.
    other = 'kube_pod_info{' + ns + ',created_by_kind!~"ReplicaSet|Node|",created_by_name=~"' + match + '"}'
    static = 'kube_pod_info{' + ns + ',created_by_kind=~"Node|",pod=~"' + match + '"}'
    standalone = ('(kube_pod_info{' + rs_filter + ',created_by_name=~"' + match + '"} unless on(namespace,created_by_name) '
                  'label_replace(kube_replicaset_owner{owner_kind="Deployment",owner_is_controller="true"}, '
                  '"created_by_name", "$1", "replicaset", "(.+)"))')
    return ('group by(namespace,pod,workload)(' + label(standalone, "created_by_name") + ' or ' + deployments + ' or ' +
            label(other, "created_by_name") + ' or ' + label(static, "pod") + ')')


def storage(d, pod, selected):
    # A PVC can be mounted by several pods. Keep one row per binding, but only
    # one history series per claim. Never sum shared directory usage across pods.
    key = "namespace,persistentvolumeclaim"
    bindings = ("group by(namespace,pod,persistentvolumeclaim)("
                "kube_pod_spec_volumes_persistentvolumeclaims_info{" + pod + "}" + selected + ")")
    join = " * on(" + key + ") group_left() "
    requested = "kube_persistentvolumeclaim_resource_requests_storage_bytes"
    used = "node_pvc_used_bytes"
    usage = "(" + used + " / on(" + key + ") (" + requested + " > 0))"
    d.row("Persistent storage   /   Active pods")
    title = "PVC usage by pod"
    if d.home == 1:
        title += "   ·   Plex and Plexapps share media inside the Samba volume"
    queries = []
    for expr in (requested, used, usage):
        # The first frame supplies the display columns for the outer join.
        q = ('label_join(' + bindings + join + expr +
             ', "binding", "/", "namespace", "pod", "persistentvolumeclaim")')
        queries.append(("", q if expr == requested else "max by(binding)(" + q + ")"))
    table = d.panel(title, "table", 24, 9, queries, showHeader=True,
                    sortBy=[dict(displayName="Of request", desc=True)])
    table["description"] = (
        "Allocated disk blocks for each PVC directory. Requests are reference sizes, not enforced quotas. "
        "The same claim can appear on multiple pods. Shared paths overlap, so do not add these rows. "
        "Local directory blocks and Vault filesystem usage are checked every 5 minutes. "
        "A dash means no measurement is available. Container filters select pods, not individual mounts.")
    table["fieldConfig"]["defaults"]["noValue"] = "—"
    rename = {"namespace": "Namespace", "pod": "Pod", "persistentvolumeclaim": "PVC",
              "Value #A": "Requested", "Value #B": "Used", "Value #C": "Of request"}
    table["transformations"] = [
        dict(id="joinByField", options=dict(byField="binding", mode="outerTabular")),
        dict(id="organize", options=dict(
            renameByName=rename, indexByName={name: i for i, name in enumerate(rename)},
            excludeByName={k: True for k in ("binding", "Time", "Time 1", "Time 2", "Time 3")}))]
    for name in rename.values():
        if name in ("Namespace", "Pod", "PVC"):
            props = {"custom.filterable": True, "custom.wrapText": True,
                     "custom.minWidth": 190 if name == "Pod" else 125}
        elif name == "Of request":
            props = {"unit": "percentunit", "decimals": 1, "min": 0, "max": 1,
                     "custom.minWidth": 180, "color": dict(mode="thresholds"),
                     "thresholds": thresholds(("blue", (0.8, "orange"), (1, "red"))),
                     "custom.cellOptions": dict(type="gauge", mode="basic", valueDisplayMode="text")}
        else:
            props = {"unit": "bytes", "custom.width": 112}
        table["fieldConfig"]["overrides"].append(dict(matcher=dict(id="byName", options=name),
            properties=[dict(id=k, value=v) for k, v in props.items()]))
    for name, metric, unit in [("Used space by PVC", used, "bytes"),
                               ("Usage relative to request", usage, "percentunit")]:
        d.trend(name, unit, ("{{namespace}} / {{persistentvolumeclaim}}",
                             metric + " and on(" + key + ") " + bindings))


def applications(home):
    d = Dashboard(home, "apps")
    # Exclude platform namespaces so newly deployed applications appear automatically.
    platform = ("kube-.*|cert-manager|external-secrets|flux-system|headlamp|local-path-storage|"
                "monitoring|tailscale|traefik|volsync-system")
    views = [("All pods", "__none__"), ("My apps", platform)]
    d.variables.append(dict(
        name="view", label="View", type="custom", multi=False, includeAll=False,
        description="My apps hides Kubernetes, networking, storage, monitoring and cluster management pods.",
        query=", ".join(f"{label} : {value}" for label, value in views),
        options=[dict(text=label, value=value, selected=i == 0) for i, (label, value) in enumerate(views)],
        current=dict(text=views[0][0], value=views[0][1])))
    exclude = 'namespace!~"${view:raw}"'
    ns = exclude + ',namespace=~"$namespace"'
    pod = ns + ',pod=~"$pod",pod!=""'
    sel = pod + ',container=~"$container",container!="",container!="POD"'
    d.variable("namespace", "kube_pod_info{" + exclude + "}")
    d.query_variable("workload", workloads(ns))
    mapping = workloads(ns, "$workload")
    d.query_variable("pod", mapping)
    scope = " and on(namespace,pod) " + mapping
    d.variable("container", "kube_pod_container_status_ready{" + pod + "}")

    def bypod(expr):
        return "sum by(namespace,pod)(" + expr + ")"

    def ranked(expr):
        return "sum by(namespace,workload)((" + expr + ") * on(namespace,pod) group_left(workload) " + mapping + ")"

    active = 'kube_pod_status_phase{' + pod + ',phase=~"Running|Pending|Unknown"} == 1'
    status = 'kube_pod_container_status_ready{' + sel + '} and on(namespace,pod) (' + active + ')' + scope
    count = 'count by(namespace,pod)(' + status + ')'
    ready = bypod(status) + ' / ' + count
    cpu = '1000 * ' + bypod('rate(container_cpu_usage_seconds_total{' + sel + '}' + RATE + ')')
    mem = bypod('container_memory_working_set_bytes{' + sel + '}')
    restarts = bypod('increase(kube_pod_container_status_restarts_total{' + sel + '}[1h])')
    selected = ' and on(namespace,pod) (' + count + ')'
    cpu_total = "sum(" + cpu + scope + ")"
    mem_total = "sum(" + mem + scope + ")"
    d.card("Active pods", 'count(' + count + ')', "short", BLUE)
    d.card("Ready", 'avg(' + status + ')', "percentunit", READY)
    d.card("Pods pending", 'sum(kube_pod_status_phase{' + pod + ',phase="Pending"}' + selected + ')',
           "short", FAULT)
    d.card("CPU · mCPU", cpu_total, "none", BLUE)["fieldConfig"]["defaults"]["decimals"] = 1
    d.card("Memory", mem_total, "bytes", PURPLE)
    d.card("Restarts · 1h", 'round(sum(' + restarts + scope + '))', "short", FAULT)
    d.row("Top workloads   /   Select a bar to inspect replicas")
    d.rank("CPU · millicores", ranked(cpu), MCPU, BLUE, "workload")
    d.rank("Working memory", ranked(mem), "bytes", PURPLE, "workload")
    d.row("Pod health   /   Active pods only")
    columns = [("Ready", ready, "percentunit"), ("CPU", cpu + selected, MCPU),
               ("Memory", mem + selected, "bytes"), ("Restarts · 1h", "round(" + restarts + ")" + selected, "short"),
               ("Age", "(time() - max by(namespace,pod)(kube_pod_start_time{" + pod + "}))" + selected, "s")]
    queries = [("", 'max by(workload)(label_join(' + q + ', "workload", " / ", "namespace", "pod"))')
               for _, q, _ in columns]
    table = d.panel("Inventory · least ready first", "table", 24, 10, queries, showHeader=True,
                    sortBy=[dict(displayName="Ready", desc=False)])
    table["description"] = "Bars compare current usage to the highest value in each column. Use the Pod filter for details."
    table["fieldConfig"]["overrides"].append(dict(
        matcher=dict(id="byName", options="Namespace / pod"),
        properties=[dict(id="custom.minWidth", value=260), dict(id="custom.wrapText", value=True),
                    dict(id="custom.filterable", value=True)]))
    rename = {"workload": "Namespace / pod"}
    for target, (name, _, unit) in zip(table["targets"], columns):
        rename["Value #" + target["refId"]] = name
        props = dict(unit=unit)
        if name in ("CPU", "Memory"):
            props.update(color=dict(mode="fixed", fixedColor=BLUE if name == "CPU" else PURPLE),
                         **{"custom.minWidth": 158, "custom.cellOptions": dict(type="gauge", mode="basic",
                                                                           valueDisplayMode="text")})
            if name == "CPU":
                props.update(decimals=2)
        else:
            props["custom.width"] = {"Ready": 80, "Age": 96, "Restarts · 1h": 104}[name]
        if name == "Ready":
            props.update(thresholds=thresholds(READY), color=dict(mode="thresholds"),
                         **{"custom.cellOptions": dict(type="color-text")})
        table["fieldConfig"]["overrides"].append(dict(matcher=dict(id="byName", options=name),
            properties=[dict(id=k, value=v) for k, v in props.items()]))
    table["transformations"] = [dict(id="joinByField", options=dict(byField="workload", mode="outerTabular")),
                                dict(id="organize", options=dict(renameByName=rename,
                                     excludeByName={"Time": True, **{f"Time {i}": True for i in range(1, 6)}}))]
    storage(d, pod, selected)
    d.row("Usage over time   /   Current selection")
    for title, unit, usage, color in [("CPU · millicores", MCPU, cpu_total, BLUE),
                                      ("Working memory", "bytes", mem_total, PURPLE)]:
        trend = d.trend(title, unit, ("Usage", usage))
        trend["fieldConfig"]["defaults"]["color"] = dict(mode="fixed", fixedColor=color)
    d.row("Configured resources   /   Current selection")
    for resource, unit, factor in [("cpu", MCPU, "1000 * "), ("memory", "bytes", "")]:
        lines = []
        for kind in ("requests", "limits"):
            metric = 'kube_pod_container_resource_' + kind + '{' + sel + ',resource="' + resource + '"}'
            lines.append((kind.title(), factor + "sum(" + metric + selected + ")"))
        panel = d.trend("CPU · requests and limits" if resource == "cpu" else "Memory · requests and limits",
                        unit, *lines)
        panel["description"] = "Totals include configured values only. A missing line means no value was reported."
    d.row("Stability and traffic")
    d.trend("Container restarts · rolling hour", "short", ("Restarts", "round(sum(" + restarts + scope + "))"))
    d.trend("Pod network · eth0 across all containers", "Bps",
            *[(label, "sum(" + bypod('rate(container_network_' + key + '_bytes_total{' + pod +
                                     ',interface="eth0"}' + RATE + ')') + selected + ')')
              for label, key in [("Received", "receive"), ("Sent", "transmit")]])
    d.row("Workload failures")
    d.trend("Pod phases", "short",
            ("{{phase}}", "sum by(phase)(kube_pod_status_phase{" + pod + "}" + scope + ")"))
    d.trend("Container state", "short", *[
        (state.title(), "sum(kube_pod_container_status_" + state + "{" + sel + "}" + scope + ")")
        for state in ("running", "waiting", "terminated")])
    probe = "workload:prober_probe_total:rate5m"
    workload = ns + ',workload=~"$workload"'
    total = 'sum without(result)(' + probe + '{' + workload + '})'
    passed = 'sum without(result)(' + probe + '{' + workload + ',result="successful"})'
    panel = d.trend("App liveness · rolling 5 minutes", "percentunit",
                    ("{{namespace}} / {{workload}}", f"({passed} or 0 * {total}) / ({total} > 0)"),
                    width=24)
    panel["description"] = ("Percentage of kubelet liveness probes that passed over the preceding "
                            "five minutes. Use the Workload filter to choose lines. Gaps indicate "
                            "no results, for example when an app is scaled to zero.")
    field = panel["fieldConfig"]["defaults"]
    del field["min"]
    field["max"] = 1
    field["custom"].update(fillOpacity=0, spanNulls=False, lineInterpolation="stepAfter")
    panel["options"]["legend"]["calcs"] = ["lastNotNull", "min"]
    panel["targets"][0]["interval"] = "1m"
    d.save("Applications")


if __name__ == "__main__":
    for n in (1, 2):
        cluster(n)
        applications(n)
