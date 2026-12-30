"""Structured JSON logging with secret-safe fields."""
from __future__ import annotations
import json, logging, sys, time

class JsonFormatter(logging.Formatter):
    def format(self,record):
        data={"ts":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(record.created)),"level":record.levelname,"logger":record.name,"message":record.getMessage()}
        for key in ("event","request_id","method","path","status","duration_ms","run_id","delivery_id","provider","mailjet_status","mail_error_code","mail_error_message","mail_error_related","message_id","message_uuid"):
            if hasattr(record,key): data[key]=getattr(record,key)
        if record.exc_info: data["exception"]=self.formatException(record.exc_info)
        return json.dumps(data,ensure_ascii=False)

def configure_logging(level="INFO"):
    root=logging.getLogger("evalforge")
    root.setLevel(getattr(logging,str(level).upper(),logging.INFO))
    if not any(getattr(h,"_evalforge_json",False) for h in root.handlers):
        h=logging.StreamHandler(sys.stdout); h.setFormatter(JsonFormatter()); h._evalforge_json=True; root.addHandler(h)
    root.propagate=False
    return root
