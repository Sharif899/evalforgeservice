#!/usr/bin/env python3
"""Bounded load check for public endpoints. No model or judge calls.

Example: python scripts/load_test.py --base-url http://127.0.0.1:8000 --requests 200 --concurrency 20
"""
import argparse,concurrent.futures,json,statistics,time,urllib.request

def one(args):
    url=args.base_url.rstrip('/')+args.path; started=time.monotonic()
    try:
        with urllib.request.urlopen(url,timeout=args.timeout) as r: r.read(65536); code=r.status
    except Exception as exc: code=getattr(exc,'code',0)
    return code,(time.monotonic()-started)*1000

def pct(values,p):
    if not values:return None
    values=sorted(values); return round(values[min(len(values)-1,int(len(values)*p))],2)

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--base-url',required=True); ap.add_argument('--path',default='/health'); ap.add_argument('--requests',type=int,default=100); ap.add_argument('--concurrency',type=int,default=10); ap.add_argument('--timeout',type=float,default=15); args=ap.parse_args()
    if not 1<=args.requests<=5000 or not 1<=args.concurrency<=100: raise SystemExit('requests 1..5000, concurrency 1..100')
    started=time.monotonic()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrency) as pool: rows=list(pool.map(one,[args]*args.requests))
    elapsed=time.monotonic()-started; lat=[x[1] for x in rows]; codes={}
    for code,_ in rows:codes[str(code)]=codes.get(str(code),0)+1
    print(json.dumps({'path':args.path,'requests':args.requests,'concurrency':args.concurrency,'seconds':round(elapsed,3),'requests_per_second':round(args.requests/elapsed,2),'status_codes':codes,'latency_ms':{'mean':round(statistics.mean(lat),2),'p50':pct(lat,.5),'p95':pct(lat,.95),'p99':pct(lat,.99),'max':round(max(lat),2)}},indent=2))
if __name__=='__main__':main()
