import json
def collect(db,site,end):
 start=end-900
 result={}
 if site in ('Stake','Shuffle'):
  result['priced'],last=db.execute('select count(*),max(t) from (select sport,side,other,max(observed) t from g.snapshots where site=? and observed>=? and observed<? group by sport,side,other)',(site,start,end)).fetchone()
  if db.execute("select 1 from g.sqlite_master where name='health'").fetchone():
   result['checks']={sport+':'+status:n for sport,status,n in db.execute('select sport,status,count(*) from g.health where site=? and t>=? and t<? group by sport,status',(site,start,end))}
 elif site in ('Maxline','Marathon'):
  table='mxline' if site=='Maxline' else 'line'
  result['priced'],last=db.execute('select count(*),max(t) from (select url,period,max(ts) t from '+table+' where ts>=? and ts<? and p>1 and q>1 group by url,period)',(start,end)).fetchone()
 else:return
 result['age']=round(end-last) if last else None
 markets={e['id'] for body, in db.execute("select body from snapshots where t>=? and t<? and body!='[]'",(start,end)) for e in json.loads(body) if all(any(o.get('price') for o in b['markets'][0]['outcomes']) for b in e['bookmakers'])}
 result['events']=len({i.rsplit(':',1)[0] for i in markets})
 result['markets']=len(markets)
 result['signals']=db.execute('select count(distinct id) from pairs where t>=? and t<?',(start,end)).fetchone()[0]
 result['verified']=db.execute("select count(distinct v.id) from verified v join bothbooks b on v.id=b.id and v.mode=b.mode where v.mode='dynamic' and v.confirmed>=? and v.confirmed<?",(start,end)).fetchone()[0]
 return result
