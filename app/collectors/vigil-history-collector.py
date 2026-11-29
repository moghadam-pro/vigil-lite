#!/usr/bin/env python3
"""Read-only aggregation for Vigil: WG deltas, vnStat daily, persistent device history.
No nft/iptables/ip routing changes; inventory uses existing device collector data.
"""
import datetime as dt
import json, os, re, sqlite3, subprocess, tempfile
from pathlib import Path
D=Path('/var/lib/vigil-lite')
DB=D/'history.db'
DEVDB=D/'devices.db'
STATE=D/'history.json'
DEVJSON=D/'devices.json'
BASELINE=Path('/var/lib/vigil/traffic/ireland-baseline.env')

def run(cmd, timeout=12):
    p=subprocess.run(cmd,capture_output=True,text=True,timeout=timeout)
    if p.returncode: raise RuntimeError(f'{cmd[0]} returned {p.returncode}: {p.stderr[:120]}')
    return p.stdout

def atomic_json(path, data):
    fd,temp=tempfile.mkstemp(prefix='vigil-history-',dir=str(path.parent))
    try:
        with os.fdopen(fd,'w') as f:
            json.dump(data,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
        os.chmod(temp,0o644);os.replace(temp,path)
    finally:
        if os.path.exists(temp):os.unlink(temp)

def main():
    now=dt.datetime.now(dt.timezone.utc)
    stamp=now.isoformat(timespec='seconds').replace('+00:00','Z')
    cn=sqlite3.connect(DB,timeout=15)
    cn.execute('PRAGMA journal_mode=WAL')
    cn.executescript('''
    CREATE TABLE IF NOT EXISTS wg_totals(iface TEXT PRIMARY KEY, last_rx INTEGER, last_tx INTEGER, cumulative_rx INTEGER NOT NULL, cumulative_tx INTEGER NOT NULL, since TEXT NOT NULL, last_sample TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS device_presence(mac TEXT PRIMARY KEY, first_seen TEXT NOT NULL, last_associated TEXT, last_seen TEXT, last_ip TEXT, last_hostname TEXT, last_kind TEXT, last_os TEXT);
    ''')
    raw=run(['wg','show','all','transfer'])
    totals={}
    for line in raw.splitlines():
        fields=line.split()
        if len(fields)!=4 or not fields[2].isdigit() or not fields[3].isdigit():continue
        iface,rx,tx=fields[0],int(fields[2]),int(fields[3])
        old=cn.execute('SELECT last_rx,last_tx,cumulative_rx,cumulative_tx,since FROM wg_totals WHERE iface=?',(iface,)).fetchone()
        if old is None:
            cn.execute('INSERT INTO wg_totals VALUES(?,?,?,?,?,?,?)',(iface,rx,tx,0,0,stamp,stamp))
            c_rx=c_tx=0;since=stamp
        else:
            previous_rx,previous_tx,c_rx,c_tx,since=old
            c_rx += rx-previous_rx if rx>=previous_rx else rx
            c_tx += tx-previous_tx if tx>=previous_tx else tx
            cn.execute('UPDATE wg_totals SET last_rx=?,last_tx=?,cumulative_rx=?,cumulative_tx=?,last_sample=? WHERE iface=?',(rx,tx,c_rx,c_tx,stamp,iface))
        totals[iface]={'rx':c_rx,'tx':c_tx,'total':c_rx+c_tx,'since':since,'sampled_at':stamp}

    devices=[]
    live=json.loads(DEVJSON.read_text()) if DEVJSON.exists() else {'devices':[]}
    try:
        live_stamp=dt.datetime.fromisoformat(live['checked_at'].replace('Z','+00:00'))
        live_is_fresh=(now-live_stamp).total_seconds() <= 180
    except (KeyError, TypeError, ValueError):
        live_is_fresh=False
    live_by_mac={r.get('mac','').upper():r for r in live.get('devices',[]) if r.get('mac')}
    dc=sqlite3.connect(f'file:{DEVDB}?mode=ro',uri=True,timeout=8)
    dc.row_factory=sqlite3.Row
    for r in dc.execute('SELECT mac,hostname,os,ip,last_seen FROM devices'):
        mac=(r['mac'] or '').upper();current=live_by_mac.get(mac,{})
        first=cn.execute('SELECT first_seen,last_associated,last_seen FROM device_presence WHERE mac=?',(mac,)).fetchone()
        first_seen=first[0] if first else (r['last_seen'] or stamp)
        last_online=stamp if live_is_fresh and current.get('online',False) else (first[1] if first else None)
        last_seen=r['last_seen'] or (first[2] if first else stamp)
        hostname=current.get('hostname') or r['hostname'] or 'Unknown device'
        ip=current.get('ip') or r['ip'] or ''
        os_name=current.get('os') or r['os'] or 'Unknown'
        kind=current.get('kind') or 'Unknown'
        cn.execute('INSERT INTO device_presence(mac,first_seen,last_associated,last_seen,last_ip,last_hostname,last_kind,last_os) VALUES(?,?,?,?,?,?,?,?) '
                   'ON CONFLICT(mac) DO UPDATE SET last_associated=excluded.last_associated,last_seen=excluded.last_seen,last_ip=excluded.last_ip,last_hostname=excluded.last_hostname,last_kind=excluded.last_kind,last_os=excluded.last_os',
                   (mac,first_seen,last_online,last_seen,ip,hostname,kind,os_name))
    for r in cn.execute('SELECT mac,first_seen,last_associated,last_seen,last_ip,last_hostname,last_kind,last_os FROM device_presence'):
        mac,first_seen,last_online,last_seen,ip,name,kind,os_name=r
        current=live_by_mac.get(mac,{})
        online=bool(current.get('online',False)) if live_is_fresh else None
        usages=dc.execute('SELECT day,upload,download FROM usage WHERE mac=? ORDER BY day',(mac,)).fetchall()
        today=now.strftime('%Y-%m-%d');month=now.strftime('%Y-%m')
        total_up=sum(int(v['upload']) for v in usages);total_down=sum(int(v['download']) for v in usages)
        devices.append({'mac':mac,'hostname':name,'kind':kind,'os':os_name,'ip':ip,'online':online,
            'first_seen':first_seen,'last_online':last_online,'last_seen':last_seen,
            'upload_total':total_up,'download_total':total_down,'total':total_up+total_down,
            'daily_usage':[{'date':v['day'],'upload':int(v['upload']),'download':int(v['download']),'total':int(v['upload'])+int(v['download'])} for v in usages],
            'today_upload':sum(int(v['upload']) for v in usages if v['day']==today),
            'today_download':sum(int(v['download']) for v in usages if v['day']==today),
            'month_upload':sum(int(v['upload']) for v in usages if v['day'].startswith(month)),
            'month_download':sum(int(v['download']) for v in usages if v['day'].startswith(month))})
    dc.close()
    devices.sort(key=lambda d:(not d['online'], -(dt.datetime.fromisoformat((d['last_online'] or d['last_seen'] or d['first_seen']).replace('Z','+00:00')).timestamp()),d['hostname'].casefold()))
    vn=json.loads(run(['vnstat','-i','ens5','--json']))
    iface=next((x for x in vn.get('interfaces',[]) if x.get('name')=='ens5'),None)
    days=[]
    if iface:
        for entry in iface.get('traffic',{}).get('day',[]):
            date=entry.get('date',{})
            if all(k in date for k in ('year','month','day')):
                day=f"{int(date['year']):04d}-{int(date['month']):02d}-{int(date['day']):02d}"
                down=int(entry.get('rx',0));up=int(entry.get('tx',0))
                days.append({'date':day,'download':down,'upload':up,'total':down+up})
    days.sort(key=lambda x:x['date'])
    monitor_since=None
    if BASELINE.exists():
        values=dict(line.split('=',1) for line in BASELINE.read_text().splitlines() if '=' in line)
        candidate=values.get('START_UTC')
        if candidate:
            try:
                dt.datetime.fromisoformat(candidate.replace('Z','+00:00'));monitor_since=candidate
            except ValueError:pass
    if monitor_since is None:
        monitor_since=min((v['since'] for v in totals.values()),default=None)
    report={'checked_at':stamp,'monitoring_since':monitor_since,'monitoring_source':'original traffic baseline' if BASELINE.exists() else 'first stored WG sample',
       'wg':totals,'devices':devices,'device_count':len(devices),'online_count':sum(x['online'] is True for x in devices) if live_is_fresh else None,
       'device_data_fresh':live_is_fresh,
       'daily':days,'daily_source':'vnStat ens5 RX/TX calendar days (UTC)',
       'notes':{'wg':'Cumulative since first history sample; historic transfer before collection cannot be reconstructed.',
                'device':'Per-device totals from existing SQLite usage records; may be incomplete on IP/MAC changes or missed snapshots.',
                'presence':'Last associated is observed by the new collector; historic association timestamps are unavailable.'}}
    cn.commit();cn.close();atomic_json(STATE,report)
    print('history updated:',len(devices),'devices;',len(totals),'WG interfaces;',len(days),'days')
if __name__=='__main__':main()
