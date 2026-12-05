"""Real football: what the man a pass reaches does with it, by how high the pass went (StatsBomb's ground / low /
high pass; "long" = 30 m+): how often he loses it straight away (a Miscontrol), heads it on, and how long before
he plays it on with his foot.  StatsBomb open data (github.com/statsbomb/open-data): the Premier League 2015/16
matches' event files.  usage: python dev/aerial_real.py <folder of event json files>
(5 Dec: gameplay/ball_control.py - a ball taken in the air.)  Result, 120 matches:
  Ground Pass      miscontrol  1.8%  headed on  0.0%
  Ground Pass long miscontrol  1.3%  headed on  0.0%
  Low Pass         miscontrol  5.8%  headed on  1.3%
  Low Pass long    miscontrol  3.1%  headed on  0.1%
  High Pass        miscontrol 10.2%  headed on 15.5%
  High Pass long   miscontrol 13.4%  headed on 11.8%"""
import json, glob, sys, os, statistics as S
from collections import Counter, defaultdict
def ts(e):
    h,m,s=e['timestamp'].split(':'); return int(h)*3600+int(m)*60+float(s)
res=defaultdict(Counter); times=defaultdict(list); first_body=defaultdict(Counter)
for f in glob.glob(os.path.join(sys.argv[1], '*.json')):
    ev=json.load(open(f)); byid={e['id']:e for e in ev}
    for i,e in enumerate(ev):
        if e['type']['name']!='Pass' or 'outcome' in e['pass']: continue
        if e['pass'].get('type',{}).get('name') in ('Corner','Free Kick','Throw-in','Goal Kick','Kick Off'): continue
        h=e['pass']['height']['name']; rec=e['pass'].get('recipient',{}).get('id')
        if rec is None: continue
        L=e['pass'].get('length',0)
        if h=='High Pass' and L<15: continue
        cat=h+(' long' if L>=30 else '')
        # find recipient's next actions in the same period
        t0=None; nxt=None
        for e2 in ev[i+1:i+40]:
            if e2['period']!=e['period']: break
            if e2.get('player',{}).get('id')!=rec: 
                if t0 is not None and e2['type']['name'] in ('Pass','Shot','Clearance','Duel','Interception','Ball Recovery') and e2.get('possession_team',{}).get('id')!=e['possession_team']['id']: pass
                continue
            n=e2['type']['name']
            if n=='Ball Receipt*':
                t0=ts(e2); continue
            if n in ('Carry',): continue
            nxt=e2; break
        if t0 is None or nxt is None: continue
        n=nxt['type']['name']; res[cat]['all']+=1; res[cat][n]+=1
        bp=None
        if n=='Pass': bp=nxt['pass'].get('body_part',{}).get('name')
        if n=='Shot': bp=nxt['shot'].get('body_part',{}).get('name')
        if n=='Clearance': bp=nxt.get('clearance',{}).get('body_part',{}).get('name')
        if bp=='Head': res[cat]['headed_on']+=1
        if n in ('Pass','Shot') and bp!='Head':
            dt=ts(nxt)-t0
            if 0<=dt<20: times[cat].append(dt)
for c in sorted(res):
    r=res[c]; a=r['all']
    print(f"{c:16s} n={a:6d} miscontrol={100*r['Miscontrol']/a:5.1f}%  dispossessed={100*r['Dispossessed']/a:4.1f}%  headed on={100*r['headed_on']/a:5.1f}%  "
          f"time to play it (foot) median={S.median(times[c]):.2f}s  first-time(<0.3s)={100*sum(t<0.3 for t in times[c])/len(times[c]):4.1f}%")
