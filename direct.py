from fees import rate
import asyncio as a,websockets,gzip,urllib.request,urllib.parse,json,re,time,sqlite3,sys
from datetime import datetime,timezone,timedelta
tags={64:'esports',864:'tennis',102883:'volleyball'}
def get(t):
    out=[]
    for offset in range(0,1000,100):
        url='https://gamma-api.polymarket.com/events'+"?"+urllib.parse.urlencode(dict(tag_id=t,closed='false',active='true',limit=100,offset=offset,end_date_min=(datetime.now(timezone.utc)-timedelta(hours=12)).strftime('%Y-%m-%dT00:00:00Z'),order='startTime',ascending='true'))
        r=urllib.request.urlopen(urllib.request.Request(url,headers={"Accept-Encoding":"gzip"}),timeout=30)
        batch=json.loads(gzip.decompress(r.read()) if r.headers.get("Content-Encoding")=="gzip" else r.read())
        out+=batch
        if len(batch)<100:break
    return out

def select(t,e):
    if not e.get('live') or e.get('ended') or e.get('closed'):return
    for m in e['markets']:
        if m.get('closed') or not m.get('acceptingOrders'):continue
        typ=m.get('sportsMarketType')
        label=m.get('groupItemTitle') or m['question']
        if typ=='moneyline': period='match'
        elif t==64 and typ=='child_moneyline':
            n=re.search(r'(?:Map|Game) (\d+) Winner',label,re.I)
            if not n:continue
            period='map'+n[1]
        elif t in (864,102883) and typ in ('tennis_first_set_winner','tennis_set_winner','volleyball_set_winner'):
            n=re.search(r'Set (\d+) Winner',label,re.I)
            if not n:continue
            period='set'+n[1]
        else:continue
        names=json.loads(m.get('outcomes') or '[]')
        ids=json.loads(m.get('clobTokenIds') or '[]')
        if len(set(names))!=2 or len(ids)!=2 or len(names)!=2 or any(x.lower() in ('yes','no','draw','tie') for x in names):continue
        for i,k in enumerate(ids):
            yield k,(tags[t],e['slug'],e.get('startTime'),str(m['id']),period,names[i],names[1-i])

def open_db(path):
    db=sqlite3.connect(path)
    db.executescript('''
    pragma journal_mode=WAL;
    create table if not exists depth(id text,side text,ts real,body text,primary key(id,side));
    create table if not exists tokens(token text primary key,sport text,event text,start text,market text,period text,side text,opponent text);
    create table if not exists quotes(received real,source_ms integer,token text,ask real,shares real,usd real);
    create table if not exists asset_v4(id integer primary key,token text unique);
    create table if not exists quote_v4(received real,source_ms integer,asset integer,ask real,shares real,usd real);
    create view if not exists quote_history_v4 as select * from quotes union all select q.received,q.source_ms,a.token,q.ask,q.shares,q.usd from quote_v4 q join asset_v4 a on a.id=q.asset;
    create index if not exists bytoken on quotes(token,received);
    ''')
    return db

async def stream(db,tokens,end):
    async with websockets.connect('wss://ws-subscriptions-clob.polymarket.com/ws/market',open_timeout=15,max_size=16777216) as ws:
        await ws.send(json.dumps(dict(type='market',assets_ids=list(tokens))))
        with db:db.execute('delete from depth')
        with db:db.executemany('insert or ignore into asset_v4(token) values(?)',[(k,) for k in tokens])
        ids={k:i for i,k in db.execute('select id,token from asset_v4') if k in tokens}
        levels={};last={};ping=time.time();flush=ping
        while time.time()<end:
            if time.time()-ping>=9:
                await ws.send('PING');ping=time.time()
            if time.time()-flush>1:db.commit();flush=time.time()
            try:raw=await a.wait_for(ws.recv(),1)
            except TimeoutError:continue
            if raw=='PONG':continue
            data=json.loads(raw)
            for msg in data if isinstance(data,list) else [data]:
                dirty=set()
                try:lag=time.time()-int(msg.get('timestamp'))/1000
                except (TypeError,ValueError):lag=None
                if msg.get('event_type')=='book':
                    k=msg['asset_id']
                    levels[k]={float(x['price']):float(x['size']) for x in msg['asks'] if float(x['size'])>0}
                    dirty.add(k)
                elif msg.get('event_type')=='price_change':
                    for c in msg['price_changes']:
                        k=c['asset_id']
                        if c['side']!='SELL' or k not in levels:continue
                        p,q=float(c['price']),float(c['size'])
                        if q:levels[k][p]=q
                        else:levels[k].pop(p,None)
                        dirty.add(k)
                for k in dirty:
                    if k not in tokens:continue
                    p=min(levels[k],default=None);q=levels[k].get(p,0)
                    info=tokens[k]
                    if lag is None or lag>15 or lag < -2:
                        db.execute('delete from depth where id=? and side=?',(info[1]+':'+info[4],info[5]))
                        continue
                    db.execute('insert or replace into depth values(?,?,?,?)',(info[1]+':'+info[4],info[5],time.time()-max(0,lag),json.dumps(sorted(levels[k].items()))))
                    if last.get(k)==(p,q):continue
                    last[k]=(p,q)
                    db.execute('insert into quote_v4 values(?,?,?,?,?,?)',(time.time(),msg.get('timestamp'),ids[k],p,q,(p or 0)*q))
    db.commit()

async def main():
    db=open_db('poly.db')
    import signal
    signal.alarm(420)
    stop=time.time()+int(sys.argv[1] if len(sys.argv)>1 else 86400)
    while time.time()<stop:
        try:
            signal.alarm(420)
            batches=await a.gather(*(a.to_thread(get,t) for t in tags),return_exceptions=True)
            tokens={};rates={}
            for t,events in zip(tags,batches):
                if isinstance(events,Exception):
                    print(tags[t],type(events).__name__);continue
                for e in events:
                    group=dict(select(t,e));tokens.update(group)
                    for m in e.get('markets',[]):rates[str(m['id'])]=rate(m)
            print(datetime.now(timezone.utc),len(tokens),'tokens',flush=True)
            with db: db.executemany('insert or replace into tokens values(?,?,?,?,?,?,?,?)',[(k,*v) for k,v in tokens.items()])
            with db:
                db.execute("create table if not exists live_rates(id text,rate real,ts real)")
                db.execute("delete from live_rates")
                db.executemany("insert into live_rates values(?,?,?)",[(i,rates[k],time.time()) for i,k in {(v[1]+':'+v[4],v[3]) for v in tokens.values()}])
            if tokens:await stream(db,tokens,min(stop,time.time()+180))
            else:await a.sleep(min(120,max(0,stop-time.time())))
        except Exception as exc:
            db.commit();print(type(exc).__name__,str(exc)[:160],flush=True);await a.sleep(10)
if __name__=='__main__':a.run(main())
