import re,sqlite3,time,signal,sys,os
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit
from playwright.sync_api import sync_playwright
from names import resolve,roster
def parse(d):
 sports={s['id']:s for s in d['sports']}
 events={e['id']:e for e in d['events'] if e.get('place')=='live'}
 for block in d['customFactors']:
  e=events.get(block.get('e'))
  if not e or e.get('blocked') or block.get('blocked'):continue
  root=events.get(e.get('parentId',e['id']))
  if not root or root.get('level')!=1 or root.get('blocked'):continue
  league=sports.get(root['sportId'],{})
  sport=sports.get(league.get('parentId'),{}).get('alias')
  if sport not in ('esports','volleyball','tennis'):continue
  x,y=root.get('team1'),root.get('team2')
  if not x or not y or x==y or re.search('virtual|simulated|2x2|2х2|киберфутбол',league.get('name',''),re.I):continue
  period='match'
  if e!=root:
   m=re.fullmatch(r'([1-9])-(я карта|й сет)',e.get('name',''))
   if not m or (sport=='esports')!=(m[2]=='я карта'):continue
   period=('map' if sport=='esports' else 'set')+m[1]
  legs=[a for a in block.get('factors',[]) if a.get('f') in (921,922,923)]
  if len(legs)!=2 or any(a.get('blocked') or a.get('p') is not None for a in legs):continue
  odds={a['f']:a.get('v') for a in legs}
  if set(odds)!={921,923} or not all(type(v) in (float,int) and 1<v<10000 for v in odds.values()):continue
  yield e['id'],sport,x,y,period,odds[921],odds[923]
def run():
 signal.alarm(180)
 db=sqlite3.connect('fonshadow.db')
 db.execute('create table if not exists quotes(version integer,id integer,sport,side,other,period,p,q,received,primary key(version,id))')
 poly=sqlite3.connect('file:poly.db?mode=ro',uri=True)
 end=time.time()+int(sys.argv[1])
 with sync_playwright() as pw:
  b=pw.chromium.launch(headless=True,args=['--disable-dev-shm-usage','--renderer-process-limit=2'])
  ctx=b.new_context()
  ctx.route('**/*',lambda r:r.abort() if r.request.resource_type in ('image','media','font') else r.continue_())
  while time.time()<end:
   signal.alarm(180)
   page=ctx.new_page()
   try:
    with page.expect_response(lambda r:urlsplit(r.url).path=='/events/listBase' and r.status==200,timeout=40000) as ev:
     resp=page.goto('https://fonbet.by/live',wait_until='commit',timeout=20000)
     if resp and resp.status in (403,451,429):
      print('FON restricted',resp.status,flush=True)
      signal.alarm(0);page.close();time.sleep(max(0,end-time.time()));return
    r=ev.value
    d=r.json(); now=time.time()
    age=now-parsedate_to_datetime(r.headers['date']).timestamp()
    if not -2<=age<=15 or d.get('fromVersion')!=0:
     print('FON rejected age',round(age),flush=True)
    else:
     rows=list(parse(d));v=int(d['packetVersion'])
     before=db.total_changes
     with db:db.executemany('insert or ignore into quotes values(?,?,?,?,?,?,?,?,?)',[(v,*row,now) for row in rows])
     pool=roster(poly,now)
     print('FON shadow',v,'age',round(age,1),'new',db.total_changes-before,'sports',[sum(a[1]==s for a in rows) for s in ('esports','tennis','volleyball')],'periods',sum(a[4]!='match' for a in rows),'names',sum(bool(resolve(a[1],a[2],a[3],pool)) for a in rows),flush=True)
   except Exception as exc:print('FON issue',type(exc).__name__,flush=True)
   finally:
    if not page.is_closed():page.close()
   time.sleep(75)
if __name__=='__main__':run()
