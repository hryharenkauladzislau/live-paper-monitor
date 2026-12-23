import sqlite3,duration
from review import check,dota
db=sqlite3.connect(':memory:');duration.init(db)
for t,r in [(1,0),(4,7),(7,8),(10,3),(13,0),(16,8),(19,None),(22,9),(40,9)]:
 duration.tick(db,t,{('m','x'):(2,0.4,r,'test')} if r!=None else {})
s=duration.report(db,41)
assert s['0']['median']==[6,12] and s['7']['median']==[3,9] and s['0']['states']=={'ended':1,'missing':1,'gap':1,'live':1},s
m=dict(id=1,closed=True,outcomes=['x','y'],outcomePrices=['0','1'])
assert check(m,1,['x','y'])==('resolved','y')
assert check(dict(m,outcomePrices=[.5,.5]),1,['x','y'])[1]==None
assert check(dict(m,closed=False),1,['x','y'])[1]==None
g=dict(match_id=1,radiant_name='A',dire_name='B',series_id=1,series_type=1,start_time=500,duration=1200,radiant_win=True)
assert dota([g],'B','A',500,'map1')=='A'
assert not dota([g],'B','A',500,'match')
assert dota([g,dict(g,match_id=2,start_time=2200)],'B','A',500,'match')=='A'
assert not dota([g,dict(g,match_id=2,series_id=2)],'B','A',500,'map1')
