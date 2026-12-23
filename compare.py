import names as nm
import json
from sizing import schema,observe,daily
from filtering import init,replay,summary,apply
from by import *
from parseby import *
from marathon import connect,record,report,datetime
from datetime import timezone
from verify import norm,compatible,setup,show,verify
def stamp(t):return datetime.fromtimestamp(t,timezone.utc).isoformat()
def detail(html):
 soup=BeautifulSoup(html,'html.parser')
 for head in soup.select('[data-test="rowhead--market--expanded"]'):
  title=head.text.strip()
  m=re.fullmatch(r'Результат, (\d+)-(?:я|й) (карта|сет|партия)',title,re.I)
  if not m:
   m=re.fullmatch(r'(?:Result,? )?(\d+)(?:st|nd|rd|th) (set|map)(?: winner| result)?',title,re.I)
  if not m:continue
  block=head.parent
  if [v.text for v in block.select('[data-test="label"]')]!=['1','2']:continue
  p=[v.text for v in block.select('[data-test="Coeff"] [data-test="value"]')]
  if len(p)==2 and all(re.fullmatch(r'\d+\.\d+',v) for v in p):
   yield ('map' if m[2].lower() in ('карта','map') else 'set')+m[1],*map(float,p)
def run():
 db=connect('comparison.db');init(db);schema(db);setup(db);replay(db);summary(db);daily(db)
 db.execute('create table if not exists line(ts real,url text,period text,a text,b text,p real,q real)')
 poly=sqlite3.connect('file:poly.db?mode=ro',uri=True)
 end=(float('inf') if __import__('os').getenv('PAPER_CONTINUOUS')=='1' else sqlite3.connect('day.db').execute('select start+2678400 from run').fetchone()[0])
 with sync_playwright() as pw:
  browser,root=start(pw)
  pages={};next_log=0;visited={}
  while time.time()<end:
   now=time.time();matches={};events=[];needed=set()
   roster=nm.roster(poly,now);raw=[];batch=[];names=set();live=set();offered=set();inventory={};active_names=set()
   if not poly.execute("select 1 from sqlite_master where name='depth'").fetchone():
    time.sleep(2);continue
   for sport,slug,period,x,y,body,ts in poly.execute("select sport,event,period,tokens.side,opponent,body,d.ts from tokens join depth d on event||':'||period=d.id and tokens.side=d.side join live_rates a on a.id=d.id where a.ts>? and d.ts>?",(now-300,now-60)):
    prefix=(sport,norm(x),norm(y))
    names.add(prefix)
    levels=json.loads(body)
    if levels and now-ts<=15:
     ask,n=levels[0]
     matches.setdefault(prefix+(period,),[]).append((slug,x,y,ask,ask*n,ts))
   for sport in ['esports','volleyball','tennis']:
    path=sport+'.html'
    if not os.path.exists(path) or now-os.path.getmtime(path)>5:continue
    for url,kind,x,y,p,q in parse(open(path).read()):
     if '/'+sport+'/' not in url:continue
     inventory.setdefault(sport,set()).add((norm(x),norm(y)));live.add(url);rows=[('match',p,q)] if p is not None else []
     raw.append((sport,x,y))
     found=nm.resolve(sport,x,y,roster)
     prefix=(sport,norm(found[1]),norm(found[2])) if found else (sport,'','')
     if prefix in names or (sport,prefix[2],prefix[1]) in names:
      active_names.add((sport,norm(x),norm(y)));needed.add(url)
      if url in pages:
       try:rows+=list(detail(pages[url].content()))
       except Exception:pass
     for period,px,py in rows:
      batch.append((now,url,period,x,y,px,py))
      if not found:continue
      left=matches.get(prefix+(period,),[])
      right=matches.get((sport,prefix[2],prefix[1],period),[])
      offered.add((url,period))
      if len(left)>1 or len(right)>1 or not(left or right):continue
      if left and right and left[0][0]!=right[0][0]:continue
      base=(left or right)[0]
      if base[0]!=found[0]:continue
      def opposite(z):return (z[0],z[2],z[1],None,None,z[5])
      l=left[0] if left else opposite(base)
      r=right[0] if right else opposite(base)
      if not compatible(sport,url,l[0]):continue
      def book(key,t,items):return dict(key=key,markets=[dict(key='h2h',last_update=stamp(t),outcomes=[dict(name=z[1],price=v,bet_limit=lim) for z,v,lim in items])])
      events.append(dict(id=l[0]+':'+period,home_team=l[1],away_team=r[1],sport_key=sport,commence_time=(poly.execute('select start from tokens where event=? limit 1',(l[0],)).fetchone()[0] or stamp(0)),live_source="Polymarket live flag, Marathonbet live page",bookmakers=[book('polymarket',min(l[5],r[5]),[(z,1/z[3] if z[3] else None,z[4]) for z in (l,r)]),book('marathonbet',min(now,os.path.getmtime(path)),[(l,px,None),(r,py,None)])]))
   with db:db.executemany('insert into line values(?,?,?,?,?,?,?)',batch)
   if now>=next_log:
    nm.audit('Marathon',raw,roster)
    for sport in ('esports','volleyball','tennis'):
     normalized={tuple(sorted(k[1:3])) for k in names if k[0]==sport}
     print('INVENTORY',sport,'bk,poly,names,ready,comparable',len(inventory.get(sport,())),len(normalized),sum(k[0]==sport for k in active_names),len({tuple(sorted(k[1:3])) for k in matches if k[0]==sport}),sum(e['sport_key']==sport for e in events),flush=True)
    next_log=now+60
   print('COVERAGE matches_bk,matched_names,markets_bk,comparable,one_side',len(live),len(needed),len(offered),len(events),sum(any(o['price'] is None for o in e['bookmakers'][0]['markets'][0]['outcomes']) for e in events),flush=True)
   from collections import Counter
   ids=Counter(e['id'] for e in events)
   events=[e for e in events if ids[e['id']]==1]
   record(db,events,now)
   rates={}
   if poly.execute("select 1 from sqlite_master where name='live_rates'").fetchone():
    rates=dict(poly.execute("select id,max(rate) from live_rates where ts>? group by id having count(*)=1",(now-300,)))
   with db:
    db.execute("update filtered set active=0 where source='live' and active=1 and t<? and not exists(select 1 from observed o where o.id=filtered.id and o.mode=filtered.mode and o.side=filtered.side and o.t=filtered.t and last_seen>=?)",(now-30,now-30))
    apply(db,events,now,rates,'live')
    if poly.execute("select 1 from sqlite_master where name='depth'").fetchone():observe(db,poly,events,now,rates)
    verify(db,poly,events,now,rates)
   with db:
    for key, in list(db.execute('select distinct id from pairs where active')):
     if not any(e['id']==key for e in events):db.execute('update pairs set active=0 where id=?',(key,))
   print(stamp(now),[e['id'] for e in events],flush=True)
   for url in nm.rotation(pages,needed,3,visited,time.time(),{}):
    page=root.context.new_page()
    try:
     page.goto('https://www.marathonbet.by'+url,wait_until='commit',timeout=6500)
     pages[url]=page
    except Exception:page.close()
   time.sleep(2)
  report(db);browser.close()
if __name__=='__main__':run()
