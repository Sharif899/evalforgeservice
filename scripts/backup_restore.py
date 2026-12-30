#!/usr/bin/env python3
"""Backup and restore drill.

SQLite: online backup API plus integrity and table counts, then a
restore into a new file and the same checks.
Postgres: pg_dump custom format. Restore requires an explicit
--restore-url for a disposable database and pg_restore; it never
guesses a target. Database URLs are read from the environment and
never printed.
"""
import argparse,hashlib,json,os,shutil,sqlite3,subprocess,sys
from pathlib import Path

def sha(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()

def sqlite_counts(path):
    con=sqlite3.connect(f'file:{path}?mode=ro',uri=True)
    try:
        integrity=con.execute('PRAGMA integrity_check').fetchone()[0]
        tables=[r[0] for r in con.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%' order by name")]
        return {'integrity':integrity,'tables':{t:con.execute(f'SELECT COUNT(*) FROM "{t}"').fetchone()[0] for t in tables}}
    finally:con.close()

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--output',required=True); ap.add_argument('--restore-output'); ap.add_argument('--restore-url',help='disposable Postgres target, explicit only'); args=ap.parse_args()
    url=os.environ.get('DATABASE_URL','sqlite:///./evalforgeservice.db'); out=Path(args.output); out.parent.mkdir(parents=True,exist_ok=True)
    result={'backup':str(out)}
    if url.startswith('sqlite'):
        source=url.split('sqlite:///',1)[-1] if 'sqlite:///' in url else url.removeprefix('sqlite://')
        src=sqlite3.connect(source); dst=sqlite3.connect(out)
        with dst:src.backup(dst)
        dst.close();src.close(); result['source_check']=sqlite_counts(out)
        if args.restore_output:
            restored=Path(args.restore_output); restored.parent.mkdir(parents=True,exist_ok=True)
            src=sqlite3.connect(out); dst=sqlite3.connect(restored)
            with dst:src.backup(dst)
            dst.close();src.close(); result['restore']=str(restored); result['restore_check']=sqlite_counts(restored)
            if result['source_check']!=result['restore_check']: raise SystemExit('restore drill mismatch')
    elif url.startswith(('postgres://','postgresql://','postgresql+psycopg://')):
        if not shutil.which('pg_dump'): raise SystemExit('pg_dump is required for Postgres backup')
        clean=url.replace('postgresql+psycopg://','postgresql://',1)
        subprocess.run(['pg_dump','--format=custom','--file',str(out),clean],check=True)
        result['format']='postgres custom'
        if args.restore_url:
            if not shutil.which('pg_restore'): raise SystemExit('pg_restore is required')
            target=args.restore_url.replace('postgresql+psycopg://','postgresql://',1)
            subprocess.run(['pg_restore','--clean','--if-exists','--no-owner','--dbname',target,str(out)],check=True)
            result['restore']='completed to explicit disposable target'
    else: raise SystemExit('unsupported DATABASE_URL scheme')
    result['sha256']=sha(out); result['bytes']=out.stat().st_size
    print(json.dumps(result,indent=2))
if __name__=='__main__':main()
