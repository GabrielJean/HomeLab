"""Run with Python 3 after editing to regenerate both Grafana dashboards."""
import json
from pathlib import Path

pod = 'namespace=~"$namespace",pod=~"$pod",pod!=""'
container = pod + ',container=~"$container",container!="",container!="POD"'
group = "sum by(namespace,pod)"
legend = "{{namespace}} / {{pod}}"


def metric(name, rate=False, labels=container):
    expr = name + "{" + labels + "}"
    if rate:
        expr = "rate(" + expr + "[$__rate_interval])"
    return group + "(" + expr + ")"


cpu = metric("container_cpu_usage_seconds_total", True)
mem = metric("container_memory_working_set_bytes")
ready = metric("kube_pod_container_status_ready")
count = ready.replace("sum by", "count by")
restarts = metric("kube_pod_container_status_restarts_total")
recent = group + "(increase(kube_pod_container_status_restarts_total{" + container + "}[1h]))"
selected = " and on(namespace,pod) (" + count + ")"
rx = metric("container_network_receive_bytes_total", True, pod + ',interface="eth0"') + selected
tx = rx.replace("receive", "transmit")


def dashboard(home):
    ds = dict(type="prometheus", uid=f"home{home}")
    variables, panels = [], []
    for name, selector in [
        ("namespace", "kube_pod_container_info"),
        ("pod", 'kube_pod_container_info{namespace=~"$namespace"}'),
        ("container", "kube_pod_container_info{" + pod + "}"),
    ]:
        q = f"label_values({selector}, {name})"
        variables.append(dict(name=name, label=name.title(), type="query", datasource=ds,
                              query=dict(query=q, refId="StandardVariableQuery"), definition=q,
                              refresh=2, sort=1, multi=True, includeAll=True, allValue=".*",
                              current=dict(text="All", value="$__all")))

    def add(title, kind, pos, expr, unit="short", color="palette-classic", **options):
        x, y, w, h = pos
        field = dict(unit=unit, min=0, color=dict(mode=color))
        if kind == "timeseries":
            field["custom"] = dict(fillOpacity=12, lineWidth=2, showPoints="never", gradientMode="opacity")
            options.update(legend=dict(displayMode="table", placement="bottom", calcs=["lastNotNull", "max"]),
                           tooltip=dict(mode="multi", sort="desc"))
        if kind in ("stat", "bargauge"):
            field["color"] = dict(mode="fixed", fixedColor=color)
            options.update(reduceOptions=dict(calcs=["lastNotNull"], fields="", values=False))
        instant = kind in ("table", "bargauge")
        panel = dict(id=len(panels)+1, title=title, type=kind, datasource=ds,
                     gridPos=dict(x=x,y=y,w=w,h=h), fieldConfig=dict(defaults=field, overrides=[]),
                     targets=[dict(refId="A", expr=expr, legendFormat=legend, instant=instant,
                                   range=not instant)], options=options)
        panels.append(panel)
        return panel

    for n, (title, expr, unit, color) in enumerate([
        ("Pods", "count(" + count + ")", "short", "blue"),
        ("Containers ready", "sum(" + ready + ") / sum(" + count + ")", "percentunit", "green"),
        ("Restarts · last hour", "round(sum(" + recent + "))", "short", "orange"),
        ("CPU · cores", "sum(" + cpu + ")", "cores", "purple"),
        ("Working memory", "sum(" + mem + ")", "bytes", "light-blue"),
        ("Network · eth0", "sum(" + rx + ") + sum(" + tx + ")", "Bps", "yellow"),
    ]):
        card = add(title, "stat", (4*n,0,4,4), expr, unit, color, graphMode="area", textMode="value")
        if n == 1:
            card["fieldConfig"]["defaults"].update(color=dict(mode="thresholds"),
                thresholds=dict(mode="absolute",steps=[dict(value=None,color="red"),dict(value=1,color="green")]))

    table = add("Pod inventory · current selection", "table", (0,4,24,10), "", showHeader=True, sortBy=[dict(displayName="Ready", desc=False)])
    table["targets"] = []
    rename = {"workload":"Namespace / pod"}
    for ref, title, expr, unit in [
        ("A","Ready",ready+" / "+count,"percentunit"), ("B","CPU",cpu,"cores"),
        ("C","Memory",mem,"bytes"), ("D","Restarts",restarts,"short"),
        ("E","Age","time() - max by(namespace,pod)(kube_pod_start_time{"+pod+"})"+selected,"s"),
    ]:
        # Keep just the shared key so Grafana can merge all instant query frames.
        key = 'max by(workload)(label_join('+expr+', "workload", " / ", "namespace", "pod"))'
        table["targets"].append(dict(refId=ref,expr=key,instant=True,range=False,format="table"))
        rename["Value #"+ref] = title
        props = [dict(id="unit",value=unit)]
        if ref == "A":
            props.extend([dict(id="min", value=0), dict(id="max", value=1),
                          dict(id="custom.cellOptions", value=dict(type="color-background")),
                          dict(id="thresholds", value=dict(mode="absolute", steps=[
                              dict(color="red", value=None), dict(color="green", value=1)]))])
        if ref in "BC":
            props.append(dict(id="custom.cellOptions",value=dict(type="gauge",mode="gradient")))
        table["fieldConfig"]["overrides"].append(dict(matcher=dict(id="byName",options=title),properties=props))
    table["transformations"] = [dict(id="joinByField",options=dict(byField="workload",mode="outerTabular")),
                                dict(id="filterFieldsByName",options=dict(include=dict(names=list(rename)))),
                                dict(id="organize",options=dict(renameByName=rename))]
    for i,(name,expr,unit,color) in enumerate([("CPU",cpu,"cores","purple"),("Memory",mem,"bytes","blue")]):
        add(name+" · top 8 now","bargauge",(12*i,14,12,8),"topk(8,"+expr+")",unit,color,
            orientation="horizontal",displayMode="gradient",showUnfilled=True)
    for i,(name,expr,unit) in enumerate([
        ("CPU usage · cores",cpu,"cores"), ("Memory · working set",mem,"bytes"),
        ("Network in · eth0",rx,"Bps"), ("Network out · eth0",tx,"Bps"),
        ("Disk reads",metric("container_fs_reads_bytes_total",True),"Bps"),
        ("Disk writes",metric("container_fs_writes_bytes_total",True),"Bps"),
        ("Containers not ready",count+" - "+ready,"short"), ("Restarts · rolling hour","round("+recent+")","short"),
    ]):
        chart = add(name,"timeseries",(12*(i%2),22+9*(i//2),12,9),expr,unit)
        if i in (2,3):
            chart["description"] = "Pod-level eth0 traffic. Container selection narrows the pods, not the traffic within each pod. Host-network pods can share counters."
    # Match usage and limits per container before aggregating to a pod.
    # Containers without limits are excluded from both sides of the ratio.
    for index, (resource, usage, title) in enumerate([
        ("cpu", 'rate(container_cpu_usage_seconds_total{' + container + '}[$__rate_interval])',
         "CPU limit used"),
        ("memory", 'container_memory_working_set_bytes{' + container + '}', "Memory limit used"),
    ]):
        labels = "namespace,pod,container"
        limits = ("max by(" + labels + ")(kube_pod_container_resource_limits{"
                  + container + ',resource="' + resource + '"}) > 0')
        used = "sum by(" + labels + ")(" + usage + ")"
        ratio = (group + "((" + used + ") and on(" + labels + ") (" + limits + ")) / "
                 + group + "(" + limits + ")")
        panel = add(title, "timeseries", (12*index,58,12,9), ratio, "percentunit")
        panel["description"] = "Shows containers with a configured limit. Pods without limits have no series."
        panel["fieldConfig"]["defaults"]["thresholds"] = dict(mode="absolute", steps=[
            dict(color="green", value=None), dict(color="orange", value=0.8), dict(color="red", value=1)])
        panel["fieldConfig"]["defaults"]["custom"]["thresholdsStyle"] = dict(mode="line")
    return dict(title=f"Home {home} · Pod monitor",uid=f"pods-home{home}",schemaVersion=39,
                tags=["kubernetes","pods"],refresh="1m",time={"from":"now-3h","to":"now"},
                templating=dict(list=variables),panels=panels,
                links=[dict(type="link",title=title,url="/d/"+uid,keepTime=True) for title,uid in
                       [("Both homes","two-homes"),(f"Home {3-home}",f"pods-home{3-home}")]])


for site in (1,2):
    Path(__file__).with_name(f"home{site}.json").write_text(json.dumps(dashboard(site), indent=2)+"\n")
