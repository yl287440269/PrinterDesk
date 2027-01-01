"""Small, dependency-free SNMP v1/v2c read-only client (UDP/BER)."""
import secrets
import socket
import time

SYS_DESC = "1.3.6.1.2.1.1.1.0"
SYS_NAME = "1.3.6.1.2.1.1.5.0"
SYS_LOCATION = "1.3.6.1.2.1.1.6.0"
SYS_UPTIME = "1.3.6.1.2.1.1.3.0"
HR_DESC = "1.3.6.1.2.1.25.3.2.1.3"
HR_DEVICE_STATUS = "1.3.6.1.2.1.25.3.2.1.5"
HR_STATUS = "1.3.6.1.2.1.25.3.5.1.1"
HR_ERROR = "1.3.6.1.2.1.25.3.5.1.2"
PRINT_MIB = "1.3.6.1.2.1.43"
PRT_NAME = PRINT_MIB + ".5.1.1.16"
PRT_SERIAL = PRINT_MIB + ".5.1.1.17"
MARKER_UNIT = PRINT_MIB + ".10.2.1.3"
MARKER_COUNT = PRINT_MIB + ".10.2.1.4"
SUPPLY_TABLE = PRINT_MIB + ".11.1.1"
ALERT_TABLE = PRINT_MIB + ".18.1.1"

class SNMPError(Exception): pass
class SNMPTimeout(SNMPError): pass

def oid_tuple(value):
    return tuple(map(int, value.split("."))) if isinstance(value, str) else tuple(value)

def oid_text(value):
    return ".".join(map(str, value))

def tlv(tag, value):
    n = len(value)
    size = bytes([n]) if n < 128 else n.to_bytes((n.bit_length()+7)//8, "big")
    if n >= 128: size = bytes([0x80 | len(size)]) + size
    return bytes([tag]) + size + value

def integ(n, tag=2):
    n = int(n)
    size = max(1, (n.bit_length()+8)//8)
    return tlv(tag, n.to_bytes(size, "big", signed=True))

def base128(n):
    if n < 0: raise ValueError("negative OID arc")
    a = [n & 127]
    while n >> 7:
        n >>= 7
        a.append((n & 127) | 128)
    return bytes(reversed(a))

def encode_oid(value):
    arcs = oid_tuple(value)
    if len(arcs) < 2 or arcs[0] not in (0,1,2) or (arcs[0] < 2 and arcs[1] > 39):
        raise ValueError("invalid OID")
    return tlv(6, base128(arcs[0]*40 + arcs[1]) + b"".join(base128(n) for n in arcs[2:]))

def decode_oid(data):
    a, n, pending = [], 0, False
    for b in data:
        n = (n << 7) | (b & 127)
        pending = bool(b & 128)
        if not pending: a.append(n); n = 0
    if pending or not a: raise SNMPError("invalid OID")
    x = min(a[0]//40, 2)
    return (x, a[0]-x*40, *a[1:])

def read_tlv(data, i=0):
    if i+2 > len(data): raise SNMPError("truncated BER")
    tag, n = data[i], data[i+1]; i += 2
    if n & 128:
        size = n & 127
        if not 1 <= size <= 4 or i+size > len(data): raise SNMPError("invalid BER length")
        n = int.from_bytes(data[i:i+size], "big"); i += size
    if i+n > len(data): raise SNMPError("truncated BER value")
    return tag, data[i:i+n], i+n

def fields(data):
    i = 0
    while i < len(data):
        tag, val, i = read_tlv(data, i)
        yield tag, val

def decode_value(tag, val):
    if tag == 2: return int.from_bytes(val, "big", signed=True)
    if tag in (0x41,0x42,0x43,0x46): return int.from_bytes(val, "big")
    if tag == 6: return oid_text(decode_oid(val))
    if tag == 0x40: return ".".join(map(str,val))
    if tag in (5,0x80,0x81,0x82): return None
    return val

def build_packet(version, community, req_id, pdu, bindings, e1=0, e2=0):
    vbs = b"".join(tlv(0x30, encode_oid(oid) + value) for oid,value in bindings)
    return tlv(0x30, integ(version) + tlv(4, community) +
               tlv(pdu, integ(req_id)+integ(e1)+integ(e2)+tlv(0x30,vbs)))

def parse_packet(data):
    tag, body, end = read_tlv(data)
    if tag != 0x30 or end != len(data): raise SNMPError("invalid message")
    msg = list(fields(body))
    if len(msg) != 3 or msg[0][0] != 2 or msg[1][0] != 4: raise SNMPError("invalid header")
    version = decode_value(*msg[0]); community = msg[1][1]
    pdu, body = msg[2]; parts = list(fields(body))
    if len(parts) != 4 or [p[0] for p in parts] != [2,2,2,0x30]: raise SNMPError("invalid PDU")
    req, err, idx = [decode_value(*p) for p in parts[:3]]
    vbs = []
    for t, item in fields(parts[3][1]):
        pair = list(fields(item))
        if t != 0x30 or len(pair) != 2 or pair[0][0] != 6: raise SNMPError("invalid varbind")
        vbs.append((decode_oid(pair[0][1]), pair[1][0], decode_value(*pair[1])))
    return version, community, pdu, req, err, idx, vbs

class Client:
    def __init__(self, ip, community="public", version="2c", port=161, timeout=0.65, budget=15):
        self.ip, self.port, self.community = ip, int(port), community.encode("utf-8")
        self.version = 0 if version == "1" else 1
        self.timeout = float(timeout)
        self.deadline = time.monotonic()+budget

    def request(self, oids, pdu=0xA0, max_reps=12):
        req = secrets.randbelow(2**31-1)+1
        packet = build_packet(self.version, self.community, req, pdu, [(o,tlv(5,b"")) for o in oids],
                              0, max_reps if pdu == 0xA5 else 0)
        timeout = min(self.timeout, self.deadline-time.monotonic())
        if timeout <= 0: raise SNMPTimeout("采集超时")
        try:
            with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as s:
                s.settimeout(timeout); s.connect((self.ip,self.port)); s.send(packet)
                end = time.monotonic()+timeout
                while True:
                    left = end-time.monotonic()
                    if left <= 0: raise SNMPTimeout("SNMP 无响应")
                    s.settimeout(left)
                    raw = s.recv(65535)
                    try: ver, comm, typ, rid, err, idx, vbs = parse_packet(raw)
                    except (SNMPError,ValueError): continue
                    if (ver,comm,typ,rid) != (self.version,self.community,0xA2,req): continue
                    if err: raise SNMPError(f"SNMP error {err} (index {idx})")
                    return vbs
        except (socket.timeout, OSError) as e:
            raise SNMPTimeout("SNMP 无响应") from e

    def get(self, oid):
        try:
            out = self.request([oid])
            return out[0][2] if out and out[0][0] == oid_tuple(oid) else None
        except SNMPError: return None

    def many(self, oids):
        try:
            ans = self.request(oids)
            result = {oid_text(o):v for o,_,v in ans}
            return [result.get(oid_text(oid_tuple(o))) for o in oids]
        except SNMPError:
            return [self.get(o) for o in oids] if self.version == 0 else [None]*len(oids)

    def first(self, root):
        base = oid_tuple(root)
        try:
            ans = self.request([root], 0xA1)
            if ans and ans[0][0][:len(base)] == base and ans[0][2] is not None:
                return ans[0][0],ans[0][2]
        except SNMPError: pass
        return None

    def walk(self, root, limit=120):
        base = oid_tuple(root); cur = base; result = {}
        bulk = self.version == 1
        while len(result) < limit:
            try: ans = self.request([cur], 0xA5 if bulk else 0xA1)
            except SNMPError:
                if bulk and not result and time.monotonic() < self.deadline:
                    bulk = False; continue
                break
            if not ans: break
            for oid,tag,value in ans:
                if oid <= cur or oid[:len(base)] != base or value is None: return result
                result[oid[len(base):]] = value; cur = oid
                if len(result) >= limit: return result
        return result

def display(value):
    if value is None: return ""
    if isinstance(value,bytes):
        for enc in ("utf-8","gb18030","latin1"):
            try: return value.decode(enc).strip("\x00 \r\n")[:500]
            except UnicodeDecodeError: pass
    return str(value)[:500]

def discover(ip, options):
    c = Client(ip, **options, budget=5)
    # Check for an SNMP response before querying printer-specific tables.
    desc = c.get(SYS_DESC)
    hr = c.first(HR_STATUS) if desc is not None else None
    mib = c.first(PRINT_MIB) if desc is not None and hr is None else None
    if hr is None and mib is None: return None
    name = c.get(SYS_NAME)
    model = c.get(HR_DESC+"."+str(hr[0][-1])) if hr else None
    if not name:
        prt = c.first(PRT_NAME)
        name = prt[1] if prt else None
    return {"ip":ip,"port":options["port"],"version":options["version"],
            "name":display(name) or ip,"model":display(model) or display(desc),
            "evidence":"HOST-RESOURCES-MIB" if hr else "Printer-MIB"}

ERR_LABELS = ["纸张不足","缺纸","墨粉不足","墨粉耗尽","机盖打开","卡纸","设备离线",
              "需要维护","进纸盒缺失","出纸盒缺失","耗材缺失","出纸盒将满","出纸盒已满",
              "进纸盒为空","预防性维护逾期"]
UNITS={3:"万分之一英寸",4:"微米",5:"字符",6:"行",7:"印面",8:"纸张",9:"点行",11:"小时",16:"英尺",17:"米"}
SUPPLY_TYPES={3:"墨粉",4:"废粉",5:"墨水",6:"墨盒",7:"色带",8:"废墨",9:"感光鼓",10:"显影剂",11:"定影油",15:"定影器",16:"电晕丝",18:"清洁单元",19:"定影清洁垫",20:"转印单元",21:"墨粉盒"}

def collect(ip, options):
    c = Client(ip, **options, budget=20)
    desc = c.get(SYS_DESC)
    if desc is None: # Retry once for transient packet loss.
        desc = c.get(SYS_DESC)
    if desc is None:
        return {"reachable":False,"error":"SNMP 无响应：检查网络、UDP 端口、版本与团体名"}
    name,loc,uptime = c.many([SYS_NAME,SYS_LOCATION,SYS_UPTIME])
    hr = c.first(HR_STATUS)
    if hr is None and c.first(PRINT_MIB) is None:
        return {"reachable":False,"error":"SNMP 有响应，但未识别到标准打印机 MIB"}
    printer_status = hr[1] if hr else None
    model = None; dev_status = None; raw_error = None
    if hr:
        ix = str(hr[0][-1])
        model,dev_status,raw_error = c.many([HR_DESC+"."+ix,HR_DEVICE_STATUS+"."+ix,HR_ERROR+"."+ix])
    errors = [label for i,label in enumerate(ERR_LABELS)
              if isinstance(raw_error,bytes) and i//8 < len(raw_error) and raw_error[i//8] & (0x80 >> (i%8))]
    serial = c.first(PRT_SERIAL); prtname = c.first(PRT_NAME)
    counts = c.walk(MARKER_COUNT, limit=12)
    counters = []
    for ix, count in counts.items():
        if not isinstance(count,int) or count < 0: continue
        unit = c.get(MARKER_UNIT+"."+oid_text(ix))
        counters.append({"index":oid_text(ix),"value":count,"unit":UNITS.get(unit,"未知单位"),"unit_code":unit})
    table = c.walk(SUPPLY_TABLE, limit=220); rows = {}
    for ix,val in table.items():
        if len(ix) >= 3: rows.setdefault(ix[1:],{})[ix[0]] = val
    supplies = []
    for ix,row in sorted(rows.items()):
        if not any(k in row for k in [6,8,9]): continue
        cap,level = row.get(8),row.get(9)
        percent = None
        if isinstance(level,int) and level >= 0:
            if row.get(7) == 19 and (not isinstance(cap,int) or cap <= 0): percent = min(100,level)
            elif isinstance(cap,int) and cap > 0: percent = round(100*level/cap)
        if percent is not None: percent = max(0,min(100,percent))
        supplies.append({"index":oid_text(ix),"name":display(row.get(6)) or SUPPLY_TYPES.get(row.get(5),"耗材 "+oid_text(ix)),
                         "percent":percent,"level":level,"capacity":cap,"class":row.get(4),
                         "type":row.get(5),"unit":row.get(7)})
    return {"reachable":True,"name":display(name) or (display(prtname[1]) if prtname else "") or ip,
            "model":display(model) or display(desc),"description":display(desc),"location":display(loc),
            "serial":display(serial[1]) if serial else "", "uptime":uptime if isinstance(uptime,int) else None,
            "printer_status":printer_status,"device_status":dev_status,"errors":errors,
            "counters":counters,"supplies":supplies,"error":""}
