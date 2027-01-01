import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import time
import unittest
import urllib.request
import urllib.error
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import snmp
from mock_agent import MockPrinter

class TestSNMP(unittest.TestCase):
    def test_ber_and_oid(self):
        for s in ["1.3.6.1.2.1.43.5.1.1.17.123456","2.999.3.0","0.39.1"]:
            _,value,_=snmp.read_tlv(snmp.encode_oid(s))
            self.assertEqual(snmp.oid_text(snmp.decode_oid(value)),s)
        packet=snmp.build_packet(1,b"public",123,0xa2,[("1.3.6.1",snmp.integ(-3)),("1.3.6.2",snmp.integ(4294967295,0x41)),("1.3.6.3",snmp.tlv(4,b"x"*180))])
        result=snmp.parse_packet(packet)
        self.assertEqual(result[6][0][2],-3)
        self.assertEqual(result[6][1][2],4294967295)
        self.assertEqual(len(result[6][2][2]),180)
    def test_udp_v1_v2c(self):
        for proto,ver in [(0,"1"),(1,"2c")]:
            with MockPrinter(version=proto) as printer:
                opts={"port":printer.port,"version":ver,"community":"public","timeout":.2}
                d=snmp.discover("127.0.0.1",opts)
                self.assertEqual(d["model"],"Test Laser 410")
                p=snmp.collect("127.0.0.1",opts)
                self.assertTrue(p["reachable"])
                self.assertEqual(p["serial"],"TEST-001")
                self.assertEqual(p["counters"][0]["value"],12345)
                self.assertEqual(p["counters"][0]["unit"],"印面")
                self.assertEqual([s["percent"] for s in p["supplies"]],[75,10,68,None])
                self.assertEqual(p["supplies"][2]["class"],4)
                self.assertIsNone(snmp.discover("127.0.0.1",{**opts,"community":"wrong"}))

class TestAPI(unittest.TestCase):
    def test_scan_add_poll_export_remove(self):
        with MockPrinter() as mock, tempfile.TemporaryDirectory() as db:
            with socket.socket() as s:s.bind(("127.0.0.1",0));port=s.getsockname()[1]
            env={**os.environ,"PRINTERDESK_DATA":db,"PRINTERDESK_ALLOW_LOOPBACK":"1","PYTHONIOENCODING":"cp1252:strict","PRINTERDESK_DEBUG_STARTUP":"1"}
            proc=subprocess.Popen([sys.executable,str(Path(__file__).resolve().parents[1]/"app.py"),"--port",str(port),"--no-browser"],env=env,stdout=subprocess.DEVNULL)
            opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
            def request(path,body=None):
                req=urllib.request.Request(f"http://127.0.0.1:{port}/api/{path}",data=json.dumps(body).encode() if body is not None else None,headers={"Content-Type":"application/json"})
                with opener.open(req,timeout=6) as r:
                    data=r.read()
                    return data.decode("utf-8-sig") if path=="export" else json.loads(data)
            def wait(fn, timeout=10):
                deadline=time.monotonic()+timeout
                last_error=None
                while time.monotonic()<deadline:
                    if proc.poll() is not None:
                        self.fail(f"PrinterDesk exited early with status {proc.returncode}")
                    try:
                        val=fn()
                        if val:return val
                    except urllib.error.HTTPError:raise
                    except (urllib.error.URLError,ConnectionError) as exc:last_error=exc
                    time.sleep(.1)
                self.fail(f"timed out after {timeout}s on 127.0.0.1:{port}, last error: {last_error!r}")
            try:
                wait(lambda:request("settings"), timeout=30)
                self.assertEqual(request("health")["version"], "1.1")
                self.assertEqual(request("health")["data"],str(Path(db).resolve()))
                # A duplicate instance on the same port and data path should exit.
                dupe=subprocess.run([sys.executable,str(Path(__file__).resolve().parents[1]/"app.py"),"--port",str(port),"--no-browser"],env=env,timeout=15,capture_output=True)
                self.assertEqual(dupe.returncode,0)
                with self.assertRaises(urllib.error.HTTPError) as bad:request("scan",{"subnet":"8.8.8.0/24"})
                self.assertEqual(bad.exception.code,400)
                job=request("scan",{"subnet":"127.0.0.1/32","community":"public","port":mock.port,"version":"auto","timeout":.2})["id"]
                def complete():
                    j=request("scan/"+job);return j if j["state"]=="finished" else None
                result=wait(complete)
                self.assertEqual(len(result["results"]),1)
                self.assertEqual(result["results"][0]["ip"],"127.0.0.1")
                self.assertEqual(request("scan/"+job+"/add",{"ips":["127.0.0.1"]})["added"],1)
                self.assertEqual(request("scan/"+job+"/add",{"ips":["127.0.0.1"]})["added"],0)
                def collected():
                    devices=request("devices")
                    return devices[0] if devices and devices[0]["status"]=="warning" else None
                d=wait(collected)
                self.assertEqual(d["alerts"],["Cyan Toner 余量不足"])
                self.assertNotIn("community",d)
                detail=request("devices/"+d["id"])
                self.assertTrue(detail["history"][0]["reachable"])
                self.assertIn("12345 印面",request("export"))
                request("devices/"+d["id"]+"/edit",{"alias":"财务打印机","location":"办公室"})
                self.assertEqual(request("devices/"+d["id"])["name"],"财务打印机")
                self.assertEqual(request("devices/"+d["id"])["device_location"],"办公室")
                request("settings",{"interval":0,"low":5,"timeout":.25,"workers":8})
                self.assertEqual(request("devices")[0]["status"],"online")
                request("devices/"+d["id"]+"/edit",{"community":"wrong"})
                def offline():
                    row=request("devices")[0];return row if row["status"]=="offline" else None
                off=wait(offline)
                self.assertTrue(off["error"]);self.assertTrue(off["seen"])
                self.assertEqual(off["counters"][0]["value"],12345)
                request("devices/"+d["id"]+"/remove",{})
                self.assertEqual(request("devices"),[])
                # Keep a manually added printer in the database, stop via UI API, and restart.
                manual=request("devices/manual",{"ip":"127.0.0.1","port":mock.port,"version":"2c","community":"public"})
                self.assertTrue(manual["added"])
                request("shutdown",{})
                self.assertEqual(proc.wait(timeout=6),0)
                proc=subprocess.Popen([sys.executable,str(Path(__file__).resolve().parents[1]/"app.py"),"--port",str(port),"--no-browser"],env=env,stdout=subprocess.DEVNULL)
                self.assertEqual(wait(lambda:request("devices"), timeout=30)[0]["id"],manual["id"])
            finally:
                if proc.poll() is None:proc.terminate();proc.wait(timeout=5)
if __name__=="__main__":unittest.main()
