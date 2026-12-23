from names import resolve
def ok(x,y,s='esports',other='4Pirates'):
 return resolve(s,x,other,[(s,'a',other,y)])
assert ok('Team Buster','Buster') and ok('Shadowkek Team','Team Shadowkek')
assert ok('Natus Vincere','NAVI')
assert ok('Kuroda Keita','Keita Kuroda','tennis')
assert ok('Kuroda, Keita','Keita Kuroda','tennis')
assert not ok('Spirit Academy','Team Spirit')
assert not ok('Spirit U21','Team Spirit')
assert not ok('Spirit (W)','Spirit','volleyball')
assert not ok('K. Kuroda','Keita Kuroda','tennis')
assert not resolve('esports','Buster','Navi',[('esports','a','Buster','Navi'),('esports','b','Team Buster','Navi')])
from names import PAIRS
teams=[('tennis',str(i),l,r) for i,(l,r) in enumerate(list(PAIRS.values())[::2])]
for (x,y),(l,r) in PAIRS.items():
 assert resolve('tennis',x,y,teams)[1:]==(l,r)
assert not resolve('tennis','Курода К','Гшиль А',teams)
assert not resolve('tennis','Курода К','Такахаши Х',teams+ [('tennis','another','Keita Kuroda','Hikaru Takahashi')])
t=[('tennis','fresh','Ivan Petrov','Anna Ivanova')]
assert resolve('tennis','Иванова А','Петров И.',t)==('fresh','Anna Ivanova','Ivan Petrov')
assert not resolve('tennis','Иванова А','Петров С',t)
assert not resolve('tennis','Иванова А','Петров И',t+[('tennis','dup','Igor Petrov','Anna Ivanova')])
assert not resolve('tennis','Иванова А / Иванова К','Петров И',t)
