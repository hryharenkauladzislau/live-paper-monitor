import os,json,time,sqlite3
from urllib.request import urlopen
from datetime import datetime
from verify import norm
from collections import Counter
FILES={'Marathon':'comparison.db','Maxline':'maxline.db','Stake':'guest_Stake.db','Shuffle':'guest_Shuffle.db'}
def get(url):
 with urlopen(url,timeout=8) as r:return json.load(r)
def dota(rows,x,y,start,period):
 sides={norm(x):x,norm(y):y}
 if len(sides)!=2:return
 series={}
 for m in rows:
  a,b=norm(m.get('radiant_name') or ''),norm(m.get('dire_name') or '')
  if set(sides)!={a,b} or not m.get('series_id') or abs(m['start_time']-start)>6*3600:continue
  if type(m.get('radiant_win'))!=bool or not m.get('duration'):continue
  series.setdefault(m['series_id'],{})[m['match_id']]=(m['start_time'],sides[a if m['radiant_win'] else b],m['series_type'])
 if len(series)!=1:return
 games=sorted(next(iter(series.values())).values())
 if abs(games[0][0]-start)>1800 or len({v[2] for v in games})!=1:return
 if period.startswith('map') and period[3:].isdigit():
  n=int(period[3:])
  if 0<n<=len(games):return games[n-1][1]
 elif period=='match':
  count=Counter(g[1] for g in games);need={1:2,2:3}.get(games[0][2])
  if need and max(count.values())==need and len(games)<2*need:return count.most_common(1)[0][0]
def check(m,market,ids):
 if str(m.get('id'))!=str(market):return 'id_mismatch',None
 if not m.get('closed'):return ('awaiting_resolution' if not m.get('acceptingOrders') else 'open'),None
 if m.get('umaResolutionStatus') not in (None,'resolved'):return 'pending_dispute',None
 names,prices=[json.loads(m[k]) if isinstance(m[k],str) else m[k] for k in ('outcomes','outcomePrices')]
 prices=list(map(float,prices))
 if set(names)!=set(ids) or len(names)!=2:return 'names_mismatch',None
 if sorted(prices)!=[0,1]:return 'nonbinary',None
 return 'resolved',names[prices.index(1)]
def run():
 audit=sqlite3.connect('review.db',timeout=10)
 audit.execute('create table if not exists results(site,id,t,checked,pm,external,status,primary key(site,id))')
 poly=sqlite3.connect('file:poly.db?mode=ro',uri=True)
 while True:
  try:
   games=get('https://api.opendota.com/api/proMatches')
   if not isinstance(games,list):games=[]
   print('CHECKUP OpenDota',len(games))
  except Exception as e:games=[];print('CHECKUP OpenDota',type(e).__name__)
  from pathlib import Path
  games=games+json.loads(Path(__file__).with_name('dota.json').read_text())
  cache={};events={}
  for k,path in FILES.items():
   if not os.path.exists(path):continue
   db=sqlite3.connect(path,timeout=12)
   try:
    query="""select v.id,v.side,v.confirmed,(select other from pairs where id=v.id and side=v.side limit 1),(select max(winner) from pairs where id=v.id) from verified v join bothbooks c on v.id=c.id and c.mode=v.mode where v.mode='dynamic' order by v.confirmed"""
    for i,x,t,y,prior in list(db.execute(query)):
     ext=None;pm=prior;status='unmapped'
     slug,period=i.rsplit(':',1)
     keys=list(poly.execute('select distinct market,start from tokens where event=? and period=?',(slug,period)))
     if len(keys)==1:
      market,stamp=keys[0]
      try:
       if slug.startswith('dota2-') and stamp:ext=dota(games,x,y,datetime.fromisoformat(stamp.replace('Z','+00:00')).timestamp(),period)
       if prior:status='resolved'
       else:
        if market not in cache:cache[market]=get('https://gamma-api.polymarket.com/markets/'+market)
        status,pm=check(cache[market],market,[x,y])
        if status in ('open','awaiting_resolution'):
         try:
          if slug not in events:events[slug]=get('https://gamma-api.polymarket.com/events/slug/'+slug)
          ev=events[slug]
          if ev.get('ended') is True and any(str(m['id'])==str(market) for m in ev['markets']):status='finished_pending'
         except Exception:pass
        if pm:
         with db:db.execute('update pairs set winner=? where id=? and winner is null and ? in (side,other)',(pm,i,pm))
      except Exception as e:status='lookup_'+type(e).__name__
     old=audit.execute('select external from results where site=? and id=?',(k,i)).fetchone()
     if not ext and old:ext=old[0]
     if pm and ext:status='agree' if pm==ext else 'conflict'
     print('VERDICT',json.dumps([k,i,t,time.time(),pm,ext,status]),flush=True)
     with audit:audit.execute('insert or replace into results values(?,?,?,?,?,?,?)',(k,i,t,time.time(),pm,ext,status))
   except Exception as e:print('REVIEW failed',k,str(e)[:100])
   finally:db.close()
  print('REVIEW',list(audit.execute("select status,count(*),count(external) from results group by status")),flush=True)
  time.sleep(150)
if __name__=='__main__':run()
