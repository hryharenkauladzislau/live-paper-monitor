import names as nm
import signal
import re,time,sqlite3,sys
from by import start,sync_playwright
def parse(body,site):
 lines=[x.strip() for x in body.splitlines() if x.strip()]
 for n,s in enumerate(lines):
  if s.lower()!='live' or n+10>=len(lines) or not re.fullmatch(r'[1-5](st|nd|rd|th) set',lines[n+1],re.I):continue
  j=n+2
  if site=='Shuffle':
   if not lines[j].startswith('+'):continue
   j+=1
  x,y=lines[j:j+2]
  if re.search('srl|simulated|virtual',x+y,re.I) or x==y:continue
  j+=2
  while j<len(lines) and re.fullmatch(r'[0-9]+|A|AD',lines[j]):j+=1
  if site=='Stake':
   if lines[j:j+1]!=['Winner']:continue
   j+=1
  if j+4>len(lines):continue
  a,p,b,q=lines[j:j+4]
  if not all(re.fullmatch(r'\d+\.\d+',v) and 1<float(v)<10000 for v in (p,q)):continue
  odds={a.casefold():float(p),b.casefold():float(q)}
  if len(odds)==2 and set(odds)=={x.casefold(),y.casefold()}:yield x,y,odds[x.casefold()],odds[y.casefold()]
from winfeed import m,join,init,schema,setup,apply,observe,verify
def prepare(site):
 db=m.connect('guest_'+site+'.db');init(db);schema(db);setup(db)
 return db
def ingest(db,poly,site,sport,quotes,t):
 t=round(t,6)
 m.B=site.lower()
 teams={i:(sport.lower(),x,y) for i,(x,y,p,q) in enumerate(quotes)}
 cache={i:{'match':(p,q,t)} for i,(x,y,p,q) in enumerate(quotes)}
 events=join(poly,cache,teams,t+0.000001,m.B)
 rates=dict(poly.execute('select id,max(rate) from live_rates where ts>? group by id having count(*)=1',(t-300,)))
 t+=0.000001; m.record(db,events,t)
 with db:
  apply(db,events,t,rates,'live');observe(db,poly,events,t,rates);verify(db,poly,events,t,rates)
 return len(events)
def state(body,quotes):
 if quotes:return 'priced'
 lines={z.strip().lower() for z in body.splitlines()}
 if 'suspended' in lines:return 'suspension_visible'
 if 'winner' in lines:return 'no_valid_pair'
 if any(z in lines for z in ('no live events','no events available','no events')):return 'empty'
 return 'unverified_page'
def run():
 signal.alarm(180)
 end=time.time()+int(sys.argv[1])
 db=sqlite3.connect('guestlines.db',timeout=10)
 db.execute('pragma journal_mode=WAL')
 db.execute('create table if not exists snapshots(observed real,site text,sport text,side text,other text,p real,q real)')
 db.execute('create table if not exists health(t real,site text,sport text,status text,priced int,matched int)')
 def health(status,n=0,matches=0):
  with db:db.execute('insert into health values(?,?,?,?,?,?)',(time.time(),site,sport,status,n,matches))
  print('HEALTH',site,sport,status,n,matches,flush=True)
 poly=sqlite3.connect('file:poly.db?mode=ro',uri=True)
 stores={k:prepare(k) for k in ('Stake','Shuffle')}
 with sync_playwright() as pw:
  browser,root=start(pw)
  pages={'Stake':root,'Shuffle':browser.new_context().new_page()}
  cooldown={}
  while time.time()<end:
   for sport in ['Tennis','Volleyball']:
    for site,store in stores.items():
     if time.time()>=end:return
     if cooldown.get(site,0)>time.time():continue
     signal.alarm(120)
     if not browser.is_connected():return
     page=pages[site]
     if page.is_closed():
      page=pages[site]=browser.new_context().new_page()
     phase='navigation'
     try:
      url='https://stake.com/sports/live/'+sport.lower() if site=='Stake' else 'https://shuffle.com/sports?section=bet-live&sport='+sport.upper()
      resp=page.goto(url,wait_until='commit',timeout=25000)
      if not resp or resp.status!=200:
       code=resp.status if resp else 0
       health('http_'+str(code))
       cooldown[site]=end if code in (403,451) else time.time()+180
       continue
      phase='render'
      try:page.get_by_text('Winner',exact=True).first.wait_for(state='visible',timeout=15000)
      except Exception:pass
      if sport.lower() not in page.url.lower():
       health('redirect');continue
      ingest(store,poly,site,sport,[],time.time())
      for i in range(3):
       phase='read'
       body=page.locator('body').inner_text(timeout=5000)
       quotes=list(parse(body,site)) if 'Winner' in body.splitlines() else []
       t=time.time()
       phase='compare'
       with db:db.executemany('insert into snapshots values(?,?,?,?,?,?,?)',[(t,site,sport,*z) for z in quotes])
       if i==0:nm.audit(site,[(sport.lower(),x,y) for x,y,p,q in quotes],nm.roster(poly,t))
       matched=ingest(store,poly,site,sport,quotes,t)
       health(state(body,quotes),len(quotes),matched)
       if i<2:page.wait_for_timeout(5000)
     except Exception as e:
      health(phase+'_'+type(e).__name__)
      if type(e).__name__=='TargetClosedError':return
      if phase!='compare':
       ctx=page.context
       try:page.close()
       except Exception:pass
       pages[site]=ctx.new_page()
       cooldown[site]=time.time()+30
   signal.alarm(120)
   time.sleep(10)
if __name__=='__main__':run()
