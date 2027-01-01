"""PrinterDesk: a local printer-monitoring web service. Python 3.9+."""
import os

_TRACE_STARTUP = __name__ == "__main__" and os.environ.get("PRINTERDESK_DEBUG_STARTUP") == "1"
if _TRACE_STARTUP:
    import faulthandler
    faulthandler.dump_traceback_later(8, repeat=True)

import argparse
import concurrent.futures as cf
import csv
import datetime as dt
import http.server
import io
import ipaddress
import json
from pathlib import Path
import re
import sqlite3
import socketserver
import sys
import urllib.request
import threading
import time
import uuid
import webbrowser
from urllib.parse import urlsplit

import snmp

ROOT = Path(__file__).resolve().parent
VERSION = "1.1"
def default_data():
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA", str(Path.home()/"AppData"/"Local")))/"PrinterDesk"/"data"
    if sys.platform == "darwin":
        return Path.home()/"Library"/"Application Support"/"PrinterDesk"/"data"
    return Path(os.environ.get("XDG_DATA_HOME", str(Path.home()/".local"/"share")))/"PrinterDesk"/"data"
DATA = Path(os.environ.get("PRINTERDESK_DATA", str(default_data()))).expanduser()
DB = DATA/"printers.sqlite3"
DEFAULT = {"interval":60,"low":15,"timeout":0.65,"workers":32}
LOCAL_NETS = tuple(ipaddress.ip_network(x) for x in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16","169.254.0.0/16"))
if os.environ.get("PRINTERDESK_ALLOW_LOOPBACK") == "1": LOCAL_NETS += (ipaddress.ip_network("127.0.0.0/8"),)
JOBS = {}
JOB_LOCK = threading.RLock()
POLL_LOCK = threading.RLock()
POLLING=set()
POLL_EXEC = cf.ThreadPoolExecutor(max_workers=12,thread_name_prefix="poll")
STOP=threading.Event()

def now(): return dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
def connect():
    c=sqlite3.connect(DB,timeout=10); c.row_factory=sqlite3.Row; c.execute("PRAGMA foreign_keys=ON"); return c
def init_db():
    DATA.mkdir(parents=True,exist_ok=True)
    try: DATA.chmod(0o700)
    except OSError: pass
    with connect() as c:
        c.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS devices (
            id TEXT PRIMARY KEY, ip TEXT NOT NULL, port INTEGER NOT NULL, version TEXT NOT NULL,
            community TEXT NOT NULL, alias TEXT NOT NULL DEFAULT '', location TEXT NOT NULL DEFAULT '',
            data TEXT NOT NULL DEFAULT '{}', checked TEXT, seen TEXT, error TEXT NOT NULL DEFAULT '',
            created TEXT NOT NULL, UNIQUE(ip,port));
        CREATE TABLE IF NOT EXISTS history (
            id INTEGER PRIMARY KEY AUTOINCREMENT, device_id TEXT NOT NULL REFERENCES devices(id) ON DELETE CASCADE,
            ts TEXT NOT NULL, reachable INTEGER NOT NULL, data TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
        """)
    try: DB.chmod(0o600)
    except OSError: pass
def settings():
    with connect() as c: return {**DEFAULT,**{r["key"]:json.loads(r["value"]) for r in c.execute("SELECT * FROM settings")}}
def safe_net(n):
    return n.version == 4 and any(n.subnet_of(x) for x in LOCAL_NETS)
def ip_value(value):
    try: ip=ipaddress.ip_address(str(value).strip())
    except ValueError: raise ValueError("请输入有效的 IPv4 地址")
    if ip.version!=4 or not any(ip in net for net in LOCAL_NETS):
        raise ValueError("仅允许内网 IPv4 地址（RFC1918 或链路本地地址）")
    return str(ip)
def subnet(value):
    try: net=ipaddress.ip_network(str(value).strip(),strict=False)
    except ValueError: raise ValueError("网段格式不正确，请使用 192.168.1.0/24 这样的 CIDR")
    if not safe_net(net): raise ValueError("仅允许内网 IPv4 网段（RFC1918 或链路本地地址）")
    if net.num_addresses>4096: raise ValueError("单次最多扫描 4096 个地址，请拆分为 /20 或更小的网段")
    return net
def options(body,current=None):
    current=current or {}
    ver=str(body.get("version",current.get("version","2c")))
    comm=body.get("community",current.get("community","public"))
    if ver not in ("1","2c","auto"): raise ValueError("仅支持 SNMP v1/v2c")
    if not isinstance(comm,str) or not comm.strip() or len(comm.encode("utf-8"))>128: raise ValueError("请输入有效的 SNMP 团体名")
    try: port=int(body.get("port",current.get("port",161))); timeout=float(body.get("timeout",settings()["timeout"]))
    except (TypeError,ValueError): raise ValueError("端口或超时格式不正确")
    if not 1<=port<=65535 or not 0.15<=timeout<=3: raise ValueError("端口范围 1–65535，超时范围 0.15–3 秒")
    return {"version":ver,"community":comm,"port":port,"timeout":timeout}
def discover_one(ip,opts):
    for version in (["2c","1"] if opts["version"]=="auto" else [opts["version"]]):
        result=snmp.discover(ip,{**opts,"version":version})
        if result: return result
    return None
def status(row,low):
    if row["checked"] is None: return "pending",[]
    if row["error"]: return "offline",[row["error"]]
    data=json.loads(row["data"])
    errors=list(data.get("errors",[]))
    for s in data.get("supplies",[]):
        if s["percent"] is not None and s["percent"]<=low:
            errors.append(s["name"]+(" 剩余空间不足" if s["class"]==4 else " 余量不足"))
    if data.get("device_status") in (3,5) and not errors: errors.append("设备报告异常")
    if errors: return "warning",errors
    return "online",[]
def device_public(row,low):
    # Keep trusted database fields authoritative when merging SNMP data.
    base=dict(row); data=json.loads(base.pop("data")); base.pop("community")
    st,alerts=status(row,low)
    out={**data,**base}
    out.update(status=st,alerts=alerts,name=base["alias"] or data.get("name") or base["ip"],
               device_location=base["location"] or data.get("location",""),
               busy={3:"就绪",4:"打印中",5:"预热中"}.get(data.get("printer_status"),"状态未知"),
               polling=base["id"] in POLLING)
    return out
def get_row(id):
    with connect() as c: return c.execute("SELECT * FROM devices WHERE id=?",(id,)).fetchone()
def all_devices():
    low=settings()["low"]
    with connect() as c: rows=c.execute("SELECT * FROM devices").fetchall()
    return sorted([device_public(r,low) for r in rows],key=lambda d:(ipaddress.ip_address(d["ip"]),d["port"]))
def add_device(ip,opts,alias="",location="",initial=None):
    id=uuid.uuid4().hex
    data = {"name":initial["name"],"model":initial["model"]} if initial else {}
    with connect() as c:
        try: c.execute("INSERT INTO devices(id,ip,port,version,community,alias,location,data,created) VALUES(?,?,?,?,?,?,?,?,?)",
                       (id,ip,opts["port"],opts["version"],opts["community"],alias,location,json.dumps(data,ensure_ascii=False),now()))
        except sqlite3.IntegrityError:
            old=c.execute("SELECT id FROM devices WHERE ip=? AND port=?",(ip,opts["port"])).fetchone()
            if old: return old["id"],False
            raise
    queue_poll(id)
    return id,True
def run_poll(id):
    try:
        row=get_row(id)
        if not row:return
        opts={"community":row["community"],"version":row["version"],"port":row["port"],"timeout":settings()["timeout"]}
        try: data=snmp.collect(row["ip"],opts)
        except Exception: data={"reachable":False,"error":"SNMP 采集失败"}
        stamp=now()
        with connect() as c:
            # Ignore a result if credentials changed or device was removed during the poll.
            current=c.execute("SELECT * FROM devices WHERE id=?",(id,)).fetchone()
            if not current or any(current[k]!=row[k] for k in ("ip","port","version","community")):return
            if data["reachable"]:
                c.execute("UPDATE devices SET data=?,checked=?,seen=?,error='' WHERE id=?",
                          (json.dumps(data,ensure_ascii=False),stamp,stamp,id))
            else: c.execute("UPDATE devices SET checked=?,error=? WHERE id=?",(stamp,data["error"],id))
            hist={"counters":data.get("counters",[]),"supplies":data.get("supplies",[]),"error":data.get("error",""),
                  "errors":data.get("errors",[])}
            c.execute("INSERT INTO history(device_id,ts,reachable,data) VALUES(?,?,?,?)",
                      (id,stamp,int(data["reachable"]),json.dumps(hist,ensure_ascii=False)))
            c.execute("DELETE FROM history WHERE device_id=? AND id NOT IN (SELECT id FROM history WHERE device_id=? ORDER BY id DESC LIMIT 200)",(id,id))
    finally:
        with POLL_LOCK: POLLING.discard(id)
def queue_poll(id):
    with POLL_LOCK:
        if id in POLLING or STOP.is_set():return False
        POLLING.add(id); POLL_EXEC.submit(run_poll,id); return True
def poll_loop():
    while not STOP.is_set():
        try:
            interval=settings()["interval"]
            if interval:
                with connect() as c: rows=c.execute("SELECT id,checked FROM devices").fetchall()
                for r in rows:
                    if not r["checked"] or (dt.datetime.now(dt.timezone.utc)-dt.datetime.fromisoformat(r["checked"])).total_seconds()>=interval:
                        queue_poll(r["id"])
        except Exception as e: print("Poll scheduler:",type(e).__name__)
        STOP.wait(3)
def scan_start(body):
    net=subnet(body.get("subnet","")); opts=options(body)
    hosts=[str(ip) for ip in net.hosts()]
    workers=settings()["workers"]
    with JOB_LOCK:
        if any(j["state"]=="running" for j in JOBS.values()):raise ValueError("已有扫描正在运行，请先结束或取消")
        # Only keep recent finished jobs in memory, including credentials needed for adding results.
        for key in list(JOBS)[:-6]:
            if JOBS[key]["state"]!="running": JOBS.pop(key,None)
        jid=uuid.uuid4().hex
        job={"id":jid,"subnet":str(net),"total":len(hosts),"done":0,"results":[],"state":"running","started":now(),
             "opts":opts,"cancel":threading.Event()}
        JOBS[jid]=job
    def work(ip):
        if job["cancel"].is_set(): return False,None
        try: return True,discover_one(ip,opts)
        except Exception:return True,None
    def runner():
        try:
            with cf.ThreadPoolExecutor(max_workers=workers,thread_name_prefix="scan") as pool:
                futures=[pool.submit(work,ip) for ip in hosts]
                for f in cf.as_completed(futures):
                    scanned,result=f.result()
                    with JOB_LOCK:
                        if scanned:job["done"]+=1
                        if result:job["results"].append(result)
            with JOB_LOCK:job["state"]="cancelled" if job["cancel"].is_set() else "finished"
        except Exception:
            with JOB_LOCK:job["state"]="error"
        finally:
            with JOB_LOCK:job["finished"]=now()
    threading.Thread(target=runner,daemon=True).start()
    return {"id":jid}
def job_public(jid):
    with JOB_LOCK:
        j=JOBS.get(jid)
        if not j:raise LookupError("扫描任务不存在或服务已重启")
        out={k:v for k,v in j.items() if k not in ("cancel","opts","results")}
        results=list(j["results"])
        out["cancelling"]=j["cancel"].is_set()
    with connect() as c: added={(r["ip"],r["port"]) for r in c.execute("SELECT ip,port FROM devices")}
    out["results"]=sorted([{**x,"added":(x["ip"],x["port"]) in added} for x in results],key=lambda x:ipaddress.ip_address(x["ip"]))
    return out
def add_from_scan(jid,body):
    ips=body.get("ips",[])
    if not isinstance(ips,list) or not all(isinstance(x,str) for x in ips):raise ValueError("请选择打印机")
    with JOB_LOCK:
        j=JOBS.get(jid)
        if not j:raise LookupError("扫描任务不存在")
        wanted=[r for r in j["results"] if r["ip"] in ips]; opts=dict(j["opts"])
    count=0
    for r in wanted:
        _,created=add_device(r["ip"],{**opts,"version":r["version"]},initial=r)
        count+=int(created)
    return {"added":count,"selected":len(wanted)}
def export_csv():
    out=io.StringIO(); w=csv.writer(out)
    def cell(s):
        s=str(s if s is not None else "")
        return "'"+s if s.startswith(("=","+","-","@","\t","\r","\n")) else s
    w.writerow(["IP","端口","名称","型号","序列号","位置","SNMP 版本","状态","计数器（数值与单位）","最后成功采集","告警"])
    for d in all_devices():
        w.writerow([cell(x) for x in [d["ip"],d["port"],d["name"],d.get("model",""),d.get("serial",""),d["device_location"],d["version"],
          {"online":"在线","warning":"告警","offline":"SNMP 无响应","pending":"待采集"}[d["status"]],"; ".join(str(x["value"])+" "+x["unit"] for x in d.get("counters",[])),
          d.get("seen",""),"; ".join(d["alerts"])]])
    return ("\ufeff"+out.getvalue()).encode("utf-8")

class LoopbackServer(http.server.ThreadingHTTPServer):
    def server_bind(self):
        # We only bind a literal loopback address. Reverse DNS can block startup.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self,fmt,*args): pass
    def allowed(self):
        host=self.headers.get("Host","").split(":")[0].lower()
        if host not in ("127.0.0.1","localhost"):return False
        origin=self.headers.get("Origin")
        return not origin or (urlsplit(origin).scheme=="http" and urlsplit(origin).netloc==self.headers.get("Host"))
    def send(self,status,body,kind="application/json; charset=utf-8",extra=None):
        if not isinstance(body,bytes):body=json.dumps(body,ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type",kind);self.send_header("Content-Length",str(len(body)))
        self.send_header("Cache-Control","no-store");self.send_header("X-Content-Type-Options","nosniff")
        self.send_header("X-Frame-Options","DENY"); self.send_header("Referrer-Policy","no-referrer")
        self.send_header("Content-Security-Policy","default-src 'self'; style-src 'self'; script-src 'self'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'")
        for k,v in (extra or {}).items():self.send_header(k,v)
        self.end_headers()
        try:self.wfile.write(body)
        except (BrokenPipeError,ConnectionResetError):pass
    def payload(self):
        if not self.headers.get("Content-Type","").startswith("application/json"):raise ValueError("请求必须使用 JSON")
        n=int(self.headers.get("Content-Length","0"))
        if not 0<n<=65536:raise ValueError("请求长度无效")
        data=json.loads(self.rfile.read(n))
        if not isinstance(data,dict):raise ValueError("请求格式无效")
        return data
    def dispatch(self,method):
        if not self.allowed():return self.send(403,{"error":"仅允许本地访问"})
        path=urlsplit(self.path).path
        try:
            if method=="GET":
                if path in ("/","/index.html","/style.css","/script.js"):
                    filename="index.html" if path=="/" else path[1:]
                    mime={"html":"text/html","css":"text/css","js":"text/javascript"}[filename.split(".")[-1]]
                    return self.send(200,(ROOT/"web"/filename).read_bytes(),mime+"; charset=utf-8")
                if path=="/api/health":return self.send(200,{"app":"PrinterDesk","version":VERSION,"data":str(DATA.resolve())})
                if path=="/api/devices":return self.send(200,all_devices())
                if path=="/api/settings":return self.send(200,settings())
                if path=="/api/scan/current":
                    with JOB_LOCK:jid=next(reversed(JOBS),None)
                    return self.send(200,job_public(jid) if jid else None)
                if path=="/api/export":return self.send(200,export_csv(),"text/csv; charset=utf-8",{"Content-Disposition":'attachment; filename="printers.csv"'})
                m=re.fullmatch(r"/api/scan/([a-f0-9]{32})",path)
                if m:return self.send(200,job_public(m[1]))
                m=re.fullmatch(r"/api/devices/([a-f0-9]{32})",path)
                if m:
                    row=get_row(m[1])
                    if not row:raise LookupError("设备不存在")
                    d=device_public(row,settings()["low"])
                    with connect() as c:
                        d["history"]=[{"ts":r["ts"],"reachable":bool(r["reachable"]),**json.loads(r["data"])}
                           for r in c.execute("SELECT * FROM history WHERE device_id=? ORDER BY id DESC LIMIT 30",(m[1],))]
                    return self.send(200,d)
            else:
                body=self.payload()
                if path=="/api/shutdown":
                    STOP.set()
                    with JOB_LOCK:
                        for j in JOBS.values():j["cancel"].set()
                    self.send(200,{"ok":True})
                    threading.Thread(target=self.server.shutdown,daemon=True).start()
                    return
                if path=="/api/scan":return self.send(202,scan_start(body))
                if path=="/api/devices/manual":
                    ip=ip_value(body.get("ip",""));opts=options(body)
                    alias=str(body.get("alias",""))[:120].strip(); loc=str(body.get("location",""))[:120].strip()
                    discovered=discover_one(ip,opts)
                    if not discovered and not body.get("allow_unverified"):raise ValueError("未收到打印机 MIB 响应；检查 IP、SNMP 版本及团体名")
                    if not discovered and opts["version"]=="auto":raise ValueError("未验证设备时请选择明确的 SNMP 版本")
                    id,created=add_device(ip,{**opts,"version":discovered["version"] if discovered else opts["version"]},alias,loc,discovered)
                    return self.send(200,{"id":id,"added":created})
                if path=="/api/devices/poll-all":
                    count=sum(queue_poll(d["id"]) for d in all_devices());return self.send(202,{"queued":count})
                if path=="/api/settings":
                    try: values={"interval":int(body["interval"]),"low":int(body["low"]),"timeout":float(body["timeout"]),"workers":int(body["workers"])}
                    except (KeyError,ValueError,TypeError):raise ValueError("设置格式不正确")
                    if values["interval"]!=0 and not 30<=values["interval"]<=3600:raise ValueError("采集间隔为 0（关闭）或 30–3600 秒")
                    if not 1<=values["low"]<=50 or not .15<=values["timeout"]<=3 or not 1<=values["workers"]<=64:raise ValueError("设置超出允许范围")
                    with connect() as c:c.executemany("INSERT OR REPLACE INTO settings(key,value) VALUES(?,?)",[(k,json.dumps(v)) for k,v in values.items()])
                    return self.send(200,settings())
                m=re.fullmatch(r"/api/scan/([a-f0-9]{32})/(add|cancel)",path)
                if m:
                    if m[2]=="add":return self.send(200,add_from_scan(m[1],body))
                    with JOB_LOCK:
                        j=JOBS.get(m[1])
                        if not j:raise LookupError("扫描任务不存在")
                        j["cancel"].set()
                    return self.send(200,{"ok":True})
                m=re.fullmatch(r"/api/devices/([a-f0-9]{32})/(poll|edit|remove)",path)
                if m:
                    row=get_row(m[1])
                    if not row:raise LookupError("设备不存在")
                    if m[2]=="poll":return self.send(202,{"queued":queue_poll(m[1])})
                    if m[2]=="remove":
                        with connect() as c:c.execute("DELETE FROM devices WHERE id=?",(m[1],))
                        return self.send(200,{"ok":True})
                    opts=options(body,dict(row))
                    if opts["version"]=="auto":raise ValueError("请选择明确的 SNMP 版本")
                    alias=str(body.get("alias",row["alias"]))[:120].strip();loc=str(body.get("location",row["location"]))[:120].strip()
                    with connect() as c:
                        try:c.execute("UPDATE devices SET alias=?,location=?,port=?,version=?,community=? WHERE id=?",
                                     (alias,loc,opts["port"],opts["version"],opts["community"],row["id"]))
                        except sqlite3.IntegrityError:raise ValueError("已存在同 IP 和端口的设备")
                    queue_poll(row["id"])
                    return self.send(200,{"ok":True})
            self.send(404,{"error":"未找到"})
        except LookupError as e:self.send(404,{"error":str(e)})
        except (ValueError,TypeError,KeyError) as e:self.send(400,{"error":str(e)})
        except Exception as e:
            print("API error:",type(e).__name__,str(e)[:150]);self.send(500,{"error":"程序内部错误，请检查终端日志"})
    def do_GET(self):self.dispatch("GET")
    def do_POST(self):self.dispatch("POST")

def main():
    # Redirected streams on Windows may use a legacy code page. A localized
    # startup message must never prevent the local server from starting.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="backslashreplace")
    p=argparse.ArgumentParser(description="PrinterDesk 局域网打印机管理")
    p.add_argument("--port",type=int,default=None);p.add_argument("--no-browser",action="store_true")
    args=p.parse_args()
    init_db()
    # Reuse a running instance with the same data directory. If a different local
    # application occupies the port, try the next port rather than opening it.
    ports=[args.port] if args.port is not None else list(range(8765,8771))
    for port in ports:
        if not port:continue
        try:
            opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
            with opener.open(f"http://127.0.0.1:{port}/api/health",timeout=.35) as r:
                health=json.load(r)
            if health.get("app")=="PrinterDesk" and health.get("data")==str(DATA.resolve()):
                if not args.no_browser:webbrowser.open(f"http://127.0.0.1:{port}")
                return
        except Exception:pass
    server=None
    for port in ports:
        try:
            server=LoopbackServer(("127.0.0.1",port),Handler)
            break
        except OSError:pass
    if server is None:raise SystemExit("本地端口无法绑定，请使用 --port 指定其他端口")
    threading.Thread(target=poll_loop,daemon=True).start()
    url=f"http://127.0.0.1:{server.server_port}"
    print(f"PrinterDesk {VERSION} 已启动：{url}\n数据目录：{DATA}\n在系统设置中退出，或按 Ctrl+C 停止。",flush=True)
    if not args.no_browser:threading.Timer(.5,lambda:webbrowser.open(url)).start()
    if _TRACE_STARTUP:faulthandler.cancel_dump_traceback_later()
    try:server.serve_forever()
    except KeyboardInterrupt:pass
    finally:
        STOP.set()
        with JOB_LOCK:
            for j in JOBS.values():j["cancel"].set()
        server.server_close();POLL_EXEC.shutdown(wait=True,cancel_futures=True)
if __name__=="__main__":main()
