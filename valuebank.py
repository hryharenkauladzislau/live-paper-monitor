from decimal import Decimal as D, ROUND_HALF_UP
from collections import Counter
import heapq,time
def replay(rows,now=None):
 now=time.time() if now is None else now
 result={}
 for site in ('Maxline','Marathon'):
  cash=10000;pending=[];used=set();history=[];skips=0;counts=Counter()
  def release(t):
   nonlocal cash
   while pending and pending[0][0]<=t:
    end,j,pay,won=heapq.heappop(pending)
    cash+=pay
    history[j].update(closed=end,won=won,net=(pay-500)/100,payout=pay/100,after=cash/100)
  for k,src,i,x,y,t,o,p,e,win,seen in sorted(rows,key=lambda a:(a[5],a[2],a[1])):
   if k!=site or t>now or i in used or x==y or o<=1 or (seen and seen<=t):continue
   release(t)
   used.add(i)
   if cash<500:skips+=1;continue
   cash-=500;counts[src]+=1
   j=len(history)
   history.append(dict(id=i,src=src,side=x,other=y,t=t,odd=o,free=cash/100))
   done=win in (x,y) and seen is not None
   pay=int((500*D(str(o))).quantize(D('1'),rounding=ROUND_HALF_UP)) if x==win else 0
   heapq.heappush(pending,(seen if done else float('inf'),j,pay,x==win))
  release(now)
  n=len(history)-len(pending);wins=sum(a.get('won',False) for a in history)
  locked=500*len(pending)
  result[site]=dict(wins=wins,losses=n-wins,settled=n,open=len(pending),wr=round(wins*100/n,2) if n else None,free=cash/100,locked=locked/100,profit=(cash+locked-10000)/100,skipped=skips,counts=dict(counts),history=history[::-1])
 return result
SQL='select site,src,id,side,other,t,odd,prob,edge,win,seen from trials left join outcomes using(id)'
