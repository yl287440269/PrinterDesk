"""Loopback-only mock printer SNMP agent for reproducible integration testing."""
import socket
import threading
import snmp

def b(v):return snmp.tlv(4,v if isinstance(v,bytes) else v.encode("utf-8"))
def n(v):return snmp.integ(v)
def counter(v):return snmp.integ(v,0x41)
def uptime(v):return snmp.integ(v,0x43)

class MockPrinter:
    def __init__(self,version=None,community="public"):
        self.sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        self.sock.bind(("127.0.0.1",0));self.port=self.sock.getsockname()[1]
        self.sock.settimeout(.15);self.version=version;self.community=community.encode()
        self.stop=threading.Event()
        items={snmp.SYS_DESC:b("Test printer SNMP agent"),snmp.SYS_NAME:b("Lab Printer"),snmp.SYS_LOCATION:b("Office A"),
               snmp.SYS_UPTIME:uptime(360000),
               snmp.HR_DESC+".7":b("Test Laser 410"),snmp.HR_DEVICE_STATUS+".7":n(2),
               snmp.HR_STATUS+".7":n(3),snmp.HR_ERROR+".7":b(bytes(2)),
               snmp.PRT_NAME+".7":b("Lab Printer"),snmp.PRT_SERIAL+".7":b("TEST-001"),
               snmp.MARKER_UNIT+".7.1":n(7),snmp.MARKER_COUNT+".7.1":counter(12345)}
        for i,name,level,cls,typ in ((1,"Black Toner",75,3,3),(2,"Cyan Toner",10,3,3),(3,"Waste Toner",68,4,4),(4,"Unknown Supply",-2,3,3)):
            for field,value in ((4,n(cls)),(5,n(typ)),(6,b(name)),(7,n(19)),(8,n(100)),(9,n(level))):
                items[snmp.SUPPLY_TABLE+"."+str(field)+".7."+str(i)]=value
        self.items={snmp.oid_tuple(k):v for k,v in items.items()}
        self.keys=sorted(self.items)
        self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()
    def run(self):
        while not self.stop.is_set():
            try:raw,ad=self.sock.recvfrom(65535)
            except socket.timeout:continue
            except OSError:break
            try:
                version,community,pdu,req,err,idx,vbs=snmp.parse_packet(raw)
                if community!=self.community or self.version not in (None,version):continue
                result=[];error=0;index=0
                for pos,(oid,_,_) in enumerate(vbs,1):
                    if pdu==0xA0:
                        if oid in self.items:result.append((oid,self.items[oid]))
                        elif version==0:error=2;index=pos;break
                        else:result.append((oid,snmp.tlv(0x81,b"")))
                    elif pdu in (0xA1,0xA5):
                        following=[k for k in self.keys if k>oid]
                        if pdu==0xA1:following=following[:1]
                        else:following=following[:idx]
                        if not following:
                            if version==0:error=2;index=pos;break
                            result.append((oid,snmp.tlv(0x82,b"")))
                        else:result.extend((k,self.items[k]) for k in following)
                if error:result=[(oid,snmp.tlv(5,b"")) for oid,_,_ in vbs]
                res=snmp.build_packet(version,community,req,0xA2,result,error,index)
                self.sock.sendto(res,ad)
            except Exception:continue
    def close(self):self.stop.set();self.sock.close();self.thread.join(1)
    def __enter__(self):return self
    def __exit__(self,*_):self.close()
