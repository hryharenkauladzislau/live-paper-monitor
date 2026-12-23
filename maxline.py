import names as nm
import os,re,time,sqlite3,json
from bs4 import BeautifulSoup
from by import sync_playwright,start
from winfeed import join,m,norm,setup,init,schema,verify,apply,observe
sports={'esports':'eSports','tennis':'tennis','volleyball':'volleyball'}
base='https://maxline.by'
def price(btn):
 if btn is None or btn.has_attr('disabled') or btn.get('data-disabled')=='true' or btn.select_one('[class*="LockIcon"]'):return
 v=btn.get_text(' ',strip=True).split()[-1:] 
 if v and re.fullmatch(r'\d+[.,]\d+',v[0]):
  p=float(v[0].replace(',','.'))
  if 1<p<10000:return p
def listed(html,sport):
 s=BeautifulSoup(html,'html.parser')
 for row in s.select('div[class^="_eventRow_"]'):
  a=row.select_one('a[data-analytics^="sport_event:"]')
  if not a:continue
  url=a.get('href','')
  if not re.fullmatch('/live/'+sports[sport]+r'/\d+/\d+',url):continue
  parts=a.get('data-full-text',a.get_text(strip=True)).strip(' ●').split(' - ')
  if len(parts)!=2 or not all(parts):continue
  group=row.select_one('div[class^="_columnGroup_"]')
  prices=None
  if group:
   buttons=group.select('button')
   if len(buttons)==2 or (len(buttons)==3 and buttons[1].get_text(strip=True)=='—' and not buttons[1].has_attr('data-analytics')):
    p,q=price(buttons[0]),price(buttons[-1])
    if p and q:prices=(p,q)
  yield url,parts[0],parts[1],prices
def detail(html,x,y):
 s=BeautifulSoup(html,'html.parser')
 for h in s.select('button[data-analytics^="sport_subevent_toggle:"]'):
  title=' '.join(h.stripped_strings)
  match=re.fullmatch(r'1[ХX]2\s*\((\d+)-(?:я|й)\s+(карта|сет|партия)\)',title,re.I)
  if not match:continue
  buttons=h.parent.select('button[class*="_marketButton_"]')
  if len(buttons)!=2:continue
  vals={}
  for btn in buttons:
   name=btn.select_one('span[class^="_name_"]')
   if name and name.text.startswith('Победа '):vals[norm(name.text[7:])]=price(btn)
  if vals.get(norm(x)) and vals.get(norm(y)) and norm(x)!=norm(y):
   yield ('map' if match[2].lower()=='карта' else 'set')+match[1],vals[norm(x)],vals[norm(y)]
def dismiss(page):
 button=page.locator('button[data-analytics="registration_action:close"]').first
 if button.is_visible():button.click(timeout=1000)
def run():
 m.B='maxline'
 db=m.connect('maxline.db');init(db);schema(db);setup(db)
 db.execute('create table if not exists mxline(ts real,url text,sport text,a text,b text,period text,p real,q real)')
 poly=sqlite3.connect('file:poly.db?mode=ro',uri=True)
 end=time.time()+int(__import__('sys').argv[1])
 import signal
 def stuck(*args):
  print('MAXLINE watchdog: no complete cycle in 120 seconds',flush=True)
  os._exit(75)
 signal.signal(signal.SIGALRM,stuck)
 signal.alarm(120)
 with sync_playwright() as pw:
  b,root=start(pw);pages={};details={};retry={};last=0;visited={}
  while time.time()<end:
   for sport,slug in sports.items():
    if sport in pages or time.time()<retry.get(sport,0):continue
    page=root.context.new_page()
    try:
     response=page.goto(base+'/live/'+slug,wait_until='commit',timeout=15000)
     if not response or response.status>=400:
      print('MAX HTTP',sport,response.status if response else None,flush=True)
      retry[sport]=end if response and response.status in (403,451) else time.time()+300
      page.close();continue
     pages[sport]=page;retry[sport]=time.time()+300
    except Exception as exc:
     print('MAX page',sport,type(exc).__name__);page.close();retry[sport]=time.time()+180
   now=time.time();roster=nm.roster(poly,now);teams={};cache={};want=set();stats={}
   if not poly.execute("select 1 from sqlite_master where name='live_rates'").fetchone():time.sleep(3);continue
   names={(sport,norm(x),norm(y)) for sport,x,y in poly.execute("select sport,side,opponent from tokens join live_rates a on event||':'||period=a.id where a.ts>?",(now-300,))}
   for sport,page in list(pages.items()):
    try:
     if page.is_closed():pages.pop(sport);retry[sport]=0;continue
     dismiss(page)
     rows=page.locator('div[class^="_eventRow_"]').evaluate_all("els=>els.map(e=>e.outerHTML).join('')")
     entries=list(listed(rows,sport));stats[sport]=[len(entries),sum(bool(z[-1]) for z in entries)]
     if now>retry[sport]:
      page.close();pages.pop(sport);continue
     for url,x,y,prices in entries:
      teams[url]=(sport,x,y);cache[url]={}
      if prices:cache[url]['match']=(*prices,now)
      if nm.resolve(sport,x,y,roster):
       want.add(url)
       if url in details:
        d=details[url];dismiss(d)
        if d.url.split('?')[0]!=base+url:continue
        cards=d.locator('div[class^="_card_"]').evaluate_all("els=>els.map(e=>e.outerHTML).join('')")
        for period,p,q in detail(cards,x,y):cache[url][period]=(p,q,now)
    except Exception as exc:
     print('MAX parse',sport,type(exc).__name__,flush=True)
     pages.pop(sport,None);retry[sport]=now+15
     if not page.is_closed():page.close()
   t=time.time()
   if t-now>5:
    print('MAXLINE stale cycle',round(t-now,2),flush=True)
    time.sleep(1)
    continue
   events=join(poly,cache,teams,t,'maxline')
   with db:
    db.executemany('insert into mxline values(?,?,?,?,?,?,?,?)',[(now,url,*teams[url],period,p,q) for url,markets in cache.items() for period,(p,q,_) in markets.items()])
   rates=dict(poly.execute('select id,max(rate) from live_rates where ts>? group by id having count(*)=1',(t-300,)))
   if events or db.execute('select 1 from filtered where active limit 1').fetchone() or db.execute('select 1 from pending limit 1').fetchone():
    m.record(db,events,t)
    with db:
     apply(db,events,t,rates,'live');observe(db,poly,events,t,rates);verify(db,poly,events,t,rates)
   if t-last>25:
    nm.audit('Maxline',teams.values(),roster)
    print('POLYNAMES',sorted({(s,*sorted((x,y))) for s,e,x,y in roster})[:32],flush=True)
    print('MAXLINE events/priced',stats,'names',len(want),'maps/sets',sum(k!='match' for ms in cache.values() for k in ms),'matched',[e['id'] for e in events],flush=True);last=t
   for url in nm.rotation(details,want,2,visited,t,retry):
    if retry.get(url,0)>t:continue
    dp=root.context.new_page();retry[url]=t+180
    try:
     resp=dp.goto(base+url,wait_until='commit',timeout=8000)
     if resp and resp.status==200:details[url]=dp;retry.pop(url,None)
     else:dp.close()
    except Exception:dp.close()
   signal.alarm(120)
   time.sleep(3)
if __name__=='__main__':run()
