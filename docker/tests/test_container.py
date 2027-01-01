"""Integration tests using a loopback UDP mock printer and verified HTTPS."""
import base64
import json
import os
from pathlib import Path
import socket
import ssl
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
import urllib.error

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import snmp
from mock_agent import MockPrinter

PASSWORD="test-only-"+"x"*40

class TestSNMP(unittest.TestCase):
    def test_protocols(self):
        for wire,version in ((0,"1"),(1,"2c")):
            with MockPrinter(version=wire) as mock:
                opts={"port":mock.port,"version":version,"community":"public","timeout":.2}
                self.assertEqual(snmp.discover("127.0.0.1",opts)["model"],"Test Laser 410")
                d=snmp.collect("127.0.0.1",opts)
                self.assertTrue(d["reachable"])
                self.assertEqual(d["serial"],"TEST-001")
                self.assertEqual(d["counters"][0]["value"],12345)
                self.assertEqual([x["percent"] for x in d["supplies"]],[75,10,68,None])
                self.assertEqual(d["supplies"][2]["class"],4)

class TestContainer(unittest.TestCase):
    def test_secure_full_flow(self):
        with MockPrinter() as mock,tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            cert,key=root/"server.crt",root/"server.key"
            subprocess.run(["openssl","req","-x509","-newkey","rsa:2048","-nodes","-days","1","-sha256",
                 "-subj","/CN=127.0.0.1","-addext","subjectAltName=IP:127.0.0.1,DNS:localhost",
                 "-addext","basicConstraints=critical,CA:FALSE","-keyout",str(key),"-out",str(cert)],
                 check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            with socket.socket() as sock:sock.bind(("127.0.0.1",0));port=sock.getsockname()[1]
            env={**os.environ,"PRINTERDESK_ADMIN_PASSWORD":PASSWORD,"PRINTERDESK_ADMIN_USER":"admin",
                 "PRINTERDESK_ALLOWED_HOSTS":"127.0.0.1,localhost","PRINTERDESK_DATA":str(root/"data"),
                 "PRINTERDESK_TLS_CERT":str(cert),"PRINTERDESK_TLS_KEY":str(key),"PRINTERDESK_ALLOW_LOOPBACK":"1"}
            cmd=[sys.executable,str(ROOT/"app.py"),"--listen","127.0.0.1","--port",str(port)]
            opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPSHandler(context=ssl.create_default_context(cafile=cert)))
            auth="Basic "+base64.b64encode(("admin:"+PASSWORD).encode()).decode()
            def request(path,body=None,authorized=True,extra=None):
                headers={"Authorization":auth} if authorized else {}
                if extra:headers.update(extra)
                if body is not None:headers["Content-Type"]="application/json"
                req=urllib.request.Request(f"https://127.0.0.1:{port}/{path}",headers=headers,
                  data=json.dumps(body).encode() if body is not None else None)
                with opener.open(req,timeout=4) as resp:
                    if path=="api/export":return resp.read().decode("utf-8-sig")
                    if path=="":return resp.read().decode("utf-8")
                    return json.load(resp)
            def wait(fn):
                deadline=time.monotonic()+10
                while time.monotonic()<deadline:
                    try:
                        val=fn()
                        if val:return val
                    except (urllib.error.URLError,ConnectionError):pass
                    time.sleep(.1)
                self.fail("Timed out")
            def forbidden(path,code,body=None,authorized=True,extra=None):
                with self.assertRaises(urllib.error.HTTPError) as raised:
                    request(path,body,authorized,extra)
                self.assertEqual(raised.exception.code,code)
            proc=subprocess.Popen(cmd,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            try:
                self.assertEqual(wait(lambda:request("healthz",authorized=False)),{"status":"ok"})
                forbidden("api/devices",401,authorized=False)
                forbidden("",401,authorized=False)
                forbidden("api/devices",401,extra={"Authorization":"Basic invalid"})
                forbidden("api/devices",403,extra={"Host":"rebind.example"})
                forbidden("api/scan",403,{"subnet":"127.0.0.1/32"},extra={"Origin":"https://evil.example"})
                forbidden("api/devices",403,extra={"Sec-Fetch-Site":"cross-site"})
                forbidden("api/shutdown",405,{})
                forbidden("api/scan",400,{"subnet":"8.8.8.0/24"})
                self.assertIn("PrinterDesk",request(""))
                self.assertEqual(request("api/health")["version"],"1.2-docker")
                scan=request("api/scan",{"subnet":"127.0.0.1/32","version":"auto","port":mock.port,"community":"public","timeout":.2})
                def completed():
                    job=request("api/scan/"+scan["id"])
                    return job if job["state"]=="finished" else None
                job=wait(completed)
                self.assertEqual(len(job["results"]),1)
                self.assertEqual(request("api/scan/"+scan["id"]+"/add",{"ips":["127.0.0.1"]})["added"],1)
                self.assertEqual(request("api/scan/"+scan["id"]+"/add",{"ips":["127.0.0.1"]})["added"],0)
                def polled():
                    ds=request("api/devices")
                    return ds[0] if ds and ds[0]["status"]=="warning" else None
                d=wait(polled)
                self.assertEqual(d["alerts"],["Cyan Toner 余量不足"])
                self.assertNotIn("community",d)
                self.assertIn("12345 印面",request("api/export"))
                self.assertTrue(request("api/devices/"+d["id"])["history"][0]["reachable"])
                request("api/devices/"+d["id"]+"/edit",{"alias":"财务打印机","location":"楼上"})
                self.assertEqual(request("api/devices/"+d["id"])["name"],"财务打印机")
                proc.terminate()
                self.assertEqual(proc.wait(timeout=8),0)
                proc=subprocess.Popen(cmd,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
                wait(lambda:request("healthz",authorized=False))
                self.assertEqual(request("api/devices")[0]["id"],d["id"])
                self.assertEqual(request("api/devices")[0]["name"],"财务打印机")
                request("api/devices/"+d["id"]+"/remove",{})
                self.assertEqual(request("api/devices"),[])
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    proc.wait(timeout=8)

if __name__=="__main__":unittest.main()
