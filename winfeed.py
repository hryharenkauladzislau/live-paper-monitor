import names as nm
import sources
import os,asyncio as a,json,time,sqlite3,websockets,logging
from collections import Counter
from urllib.request import urlopen
from urllib.parse import urlencode
from datetime import datetime,timezone
import marathon as m
from verify import norm,setup,verify,show
from filtering import apply,init
from sizing import schema,observe
logging.getLogger('websockets').disabled=True
sports=('tennis','volleyball','esports')
labels={'ML':'match'}
for n,ordn in enumerate(['1st','2nd','3rd','4th','5th'],1):
 labels[ordn+' Map ML']='map'+str(n)
 labels['ML '+ordn+' Set']='set'+str(n)
def stamp(t):return datetime.fromtimestamp(t,timezone.utc).isoformat()
def catalogue(key,sport):
 url='https://api.odds-api.io/v3/events/live?'+urlencode(dict(apiKey=key,sport=sport))
 with urlopen(url,timeout=12) as f:d=json.load(f)
 return {str(e['id']):(sport,e['home'],e['away']) for e in d if e.get('status')=='live' and not e.get('replacedBy') and e.get('home') and e.get('away')}
def update(cache,msg,t):
 if not sources.book(msg):return
 i=str(msg['id'])
 if msg['type'] in ('no_markets','deleted') or msg.get('replacedBy'):
  cache.pop(i,None);return
 if msg['type'] not in ('created','updated'):return
 rows={}
 for mk in msg.get('markets') or []:
  label=labels.get(mk.get('name'))
  odds=mk.get('odds') or []
  if not label or len(odds)!=1 or mk.get('suspended'):continue
  o=odds[0]
  if o.get('suspended') or o.get('promo') or o.get('draw') not in (None,'',0,'0'):continue
  try:
   p,q=float(o['home']),float(o['away'])
   ts=m.stamp(mk['updatedAt'])
   if 1<min(p,q)<=max(p,q)<10000 and 0<=t-ts<=15:rows[label]=(p,q,ts)
  except (TypeError,KeyError,ValueError):continue
 cache[i]=rows
def join(poly,cache,teams,t,source='1win'):
 idx={};out=[];roster=nm.roster(poly,t)
 for sport,slug,period,x,y,body,ts,start in poly.execute("select sport,event,period,tokens.side,opponent,body,d.ts,start from tokens join depth d on event||':'||period=d.id and tokens.side=d.side join live_rates a on a.id=d.id where a.ts>? and d.ts>?",(t-300,t-15)):
  k=(sport,norm(x),norm(y),period)
  idx.setdefault(k,[]).append((slug,x,y,json.loads(body),ts,start))
 for i,markets in cache.items():
  if i not in teams:continue
  sport,x,y=teams[i]
  found=nm.resolve(sport,x,y,roster)
  if not found:continue
  expected,x,y=found
  for period,(p,q,ts) in markets.items():
   if not 0<=t-ts<=15:continue
   l=idx.get((sport,norm(x),norm(y),period),[])
   r=idx.get((sport,norm(y),norm(x),period),[])
   if len(l)>1 or len(r)>1 or not (l or r) or (l and r and l[0][0]!=r[0][0]):continue
   slug,h,g,_,_,start=(l or r)[0]
   if slug!=expected:continue
   if not l:h,g=g,h
   def leg(name,rows):
    if not rows or not rows[0][3]:return dict(name=name,price=None)
    px,n=rows[0][3][0]
    return dict(name=name,price=1/px,bet_limit=n*px)
   def book(k,ts,items):return dict(key=k,markets=[dict(key='h2h',last_update=stamp(ts),outcomes=items)])
   out.append(dict(id=slug+':'+period,sport_key=sport,home_team=h,away_team=g,commence_time=start or stamp(0),bookmakers=[book('polymarket',min(z[4] for z in l+r),[leg(h,l),leg(g,r)]),book(source,ts,[dict(name=h,price=p),dict(name=g,price=q)])]))
 counts=Counter(e['id'] for e in out)
 return [e for e in out if counts[e['id']]==1]
async def run(key,end):
 dbs={}
 poly=sqlite3.connect('file:poly.db?mode=ro',uri=True)
 cache={};teams={}
 async def refresh():
  while time.time()<end:
   results=await a.gather(*(a.to_thread(catalogue,key,s) for s in sports),return_exceptions=True)
   teams.clear()
   for result in results:
    if isinstance(result,dict):teams.update(result)
    else:print('1win calendar unavailable',type(result).__name__)
   await a.sleep(120)
 async def socket():
  url='wss://api.odds-api.io/v3/ws?'+urlencode(dict(apiKey=key,sport=','.join(sports),status='live',markets=','.join(labels)))
  while time.time()<end:
   try:
    async with websockets.connect(url,max_size=8388608) as w:
     async for raw in w:
      msg=json.loads(raw)
      if msg.get('type')=='error':raise ValueError()
      k=sources.book(msg)
      if k and msg.get('id') is not None:update(cache.setdefault(k,{}),msg,time.time())
   except Exception as exc:print('1win connection',type(exc).__name__)
   cache.clear();await a.sleep(65)
 tasks=[a.create_task(refresh()),a.create_task(socket())]
 log=0
 while time.time()<end:
  t=time.time()
  for k in set(cache)|set(dbs):
   if k not in dbs:
    if not cache[k]:continue
    dbs[k]=m.connect(sources.path(k));init(dbs[k]);schema(dbs[k]);setup(dbs[k])
   db=dbs[k];m.B=k
   quotes=cache.get(k,{})
   events=join(poly,quotes,teams,t,k)
   rates=dict(poly.execute('select id,max(rate) from live_rates where ts>? group by id having count(*)=1',(t-300,)))
   m.record(db,events,t)
   with db:
    apply(db,events,t,rates,'live');observe(db,poly,events,t,rates);verify(db,poly,events,t,rates)
   if t>log:
    print('FEED',k,len(teams),len(quotes),len(events));show(db)
  if t>log:log=t+120
  await a.sleep(2)
if __name__=='__main__':
 end=(float('inf') if __import__('os').getenv('PAPER_CONTINUOUS')=='1' else sqlite3.connect('day.db').execute('select start+2678400 from run').fetchone()[0])
 a.run(run(os.environ['ODDS_API_IO_KEY'],end))
