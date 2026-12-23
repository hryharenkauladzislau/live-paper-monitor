from sizing import *
from marathon import connect
from filtering import init,apply
from direct import open_db
from datetime import datetime,timezone
t=1797880010
stamp=datetime.fromtimestamp(t,timezone.utc).isoformat()
db=connect(':memory:');init(db);schema(db)
poly=open_db(':memory:')
m='cs:test'
poly.execute('insert into depth values(?,?,?,?)',(m,'a',t,'[[0.4,30],[0.41,500]]'))
events=[dict(id=m,home_team='a',away_team='b',commence_time=stamp,bookmakers=[dict(key=k,markets=[dict(key='h2h',last_update=stamp,outcomes=[dict(name='a',price=x,bet_limit=12),dict(name='b',price=y)])]) for k,x,y in [('polymarket',2.5,1.4),('marathonbet',1.7,2)]])]
for n in (0,8,16):
 ev=events if n<16 else []
 apply(db,ev,t+n,{m:.05},'live')
 observe(db,poly,ev,t+n,{m:.05})
assert db.execute('select count(*),sum(active) from filtered').fetchone()==(1,0)
assert db.execute('select samples,last_seen-t from observed').fetchone()==(2,8)
assert db.execute('select levels from fills').fetchone()==(2,)
assert not size([[.78,500]],4.7,.05)
assert not size([[.3,50]],2,None)
assert not size([[.3,1]],2,.05)
assert size([[.4,20]],2,.05)[0]==8
daily(db)
