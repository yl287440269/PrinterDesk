"""Check the service via its own certificate and a minimal unauthenticated route."""
import os
import ssl
import urllib.request
import json

cert=os.environ.get("PRINTERDESK_TLS_CERT","/data/tls/server.crt")
ctx=ssl.create_default_context(cafile=cert)
opener=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPSHandler(context=ctx))
with opener.open("https://127.0.0.1:8765/healthz",timeout=3) as response:
    assert response.status==200 and json.load(response)=={"status":"ok"}
