import json
from decimal import Decimal as D, ROUND_DOWN
def tickets(raw,info,names):
 paid={(z[1],z[2]):z for z in raw if z[3]=='model_settlement'}
 out=[]
 for z in raw:
  if z[3]!='paper_pair':continue
  t,i,k,_,pm,bk=z[:6]
  p=paid.get((i,k))
  meta=names.get((k,i),{})
  fx=D(str(info['rate']))
  cost=D(str(pm))+D(str(bk))/fx
  r=dict(t=t,id=i,site=k,pm=pm,bk=bk,cost=str(cost),fx=str(fx),**meta)
  if len(z)>8:
   r['after']=z[8]
   r['before']={**z[8],'PM':str(D(z[8]['PM'])+D(pm)),k:str(D(z[8][k])+D(bk))}
  if p:
   if len(p)>7:r['final']=p[7]
   r['deltaPM']=str(D(p[4])-D(pm));r['deltaBK']=str(D(p[5])-D(bk))
   payout=D(str(p[4]))+D(str(p[5]))/fx
   r.update(closed=p[0],winner='Polymarket' if D(str(p[4])) else k,payout=str(payout),profit=str(p[6]),roi=str(100*D(str(p[6]))/cost))
  out.append(r)
 return out[::-1]
def history(read):
 names={}
 for k,path in [('Marathon','comparison'),('Maxline','maxline'),('Stake','guest_Stake'),('Shuffle','guest_Shuffle')]:
  for i,s,o,b,delay in read(path,"""select v.id,v.side,(select other from pairs where id=v.id and side=v.side limit 1),f.b,v.confirmed-v.first from verified v join filtered f on v.id=f.id and v.mode=f.mode and v.side=f.side and v.first=f.t where v.mode='dynamic' and f.source='live'"""):
   names[k,i]=dict(side=s,other=o,odds=b,delay=delay)
 reports={}
 for k,bank,m,l in read('venues','select site,bank,summary,ledger from stats order by updated'):
  reports[k+str(bank)]=tickets(json.loads(l),json.loads(m),names)
 for k,m,l in read('portfolio',"select name,summary,ledger from scenarios where name like 'Marathon+Maxline-%' order by rowid"):
  reports['joint'+k.split('@')[0].split('-')[-1]]=tickets(json.loads(l),json.loads(m),names)
 return reports
