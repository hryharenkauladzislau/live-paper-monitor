import os,json,time,sqlite3,sys,math
from urllib.request import urlopen
from urllib.parse import urlencode
from datetime import datetime
P,B='polymarket','marathonbet'
def stamp(t):
    return datetime.fromisoformat(t.replace('Z','+00:00')).timestamp()

def signals(e,now):
    if stamp(e['commence_time'])>now: return
    names={e['home_team'],e['away_team']}
    books={b['key']:m for b in e['bookmakers'] for m in b['markets'] if m['key']=='h2h'}
    if not {P,B}<=books.keys(): return
    prices={}
    for book in (P,B):
        m=books[book]
        ts=stamp(m['last_update'])
        if ts<stamp(e['commence_time']) or not 0<=now-ts<=90: return
        prices[book]={o['name']:o for o in m['outcomes']}
        if set(prices[book])!=names or len(names)!=2: return
    for side in sorted(names):
        other,=names-{side}
        x,y=prices[P][side],prices[B][other]
        p,b=x['price'],y['price']
        if p is not None and b is not None and min(p,b)>1 and 1/p+1/b<1-1e-12:
            yield (e['id'],side,other,p,b,x.get('bet_limit'),y.get('bet_limit'),books[P]['last_update'],books[B]['last_update'])

def connect(path):
    db=sqlite3.connect(path,timeout=15)
    db.execute("pragma journal_mode=WAL")
    db.executescript('''
    create table if not exists snapshots(t real,body text);
    create table if not exists pairs(id text,side text,other text,p real,b real,lp real,lb real,tp text,tb text,sport text,t real,active int,winner text,unique(id,side,tp,tb));
    ''')
    return db

def record(db,events,now):
    seen=set()
    with db:
        db.execute('insert into snapshots values(?,?)',(now,json.dumps(events,ensure_ascii=False,separators=(',',':'))))
        for e in events:
            for row in signals(e,now):
                key=row[:2]
                seen.add(key)
                if not db.execute('select 1 from pairs where active and id=? and side=?',key).fetchone():
                    db.execute('insert or ignore into pairs values(?,?,?,?,?,?,?,?,?,?,?,1,null)',(*row,e['sport_key'],now))
        for key in list(db.execute('select id,side from pairs where active')):
            if key not in seen and any(e["id"]==key[0] for e in events):
                db.execute('update pairs set active=0 where id=? and side=?',key)
    print('started by schedule',sum(stamp(e['commence_time'])<=now for e in events),'active signals',len(seen))

def grade(db,results):
    with db:
        for e in results:
            if not e.get('completed') or not e.get('scores'): continue
            scores={s['name']:float(s['score']) for s in e['scores']}
            if len(scores)!=2 or len(set(scores.values()))!=2: continue
            db.execute('update pairs set winner=?,active=0 where id=? and side in (?,?) and other in (?,?)',
                       (max(scores,key=scores.get),e['id'],*scores,*scores))

def report(db):
    print('RAW episodes',db.execute('select count(*) from pairs').fetchone()[0])
    for mode in ('fixed','balanced'):
        eligible=n=w=pos=0
        total=0
        for side,p,b,lp,lb,winner in db.execute('select side,p,b,lp,lb,winner from pairs'):
            u=100 if mode=='fixed' else round(200*b/(p+b),2)
            v=round(200-u,2)
            if lp is None or lp<u or (lb is not None and lb<v): continue
            eligible+=1
            if winner is None: continue
            n+=1
            w+=side==winner
            profit=round((u*p if side==winner else v*b)-200,2)
            pos+=profit>0
            total+=profit
        pct=lambda x: round(100*x/n,2) if n else None
        print("RAW",mode,dict(eligible=eligible,settled=n,poly_pct=pct(w),marathon_pct=pct(n-w),positive_pct=pct(pos),gross_usd=round(total,2),roi_pct=pct(total/200)))

