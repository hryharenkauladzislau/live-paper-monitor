from valuebank import replay
def sample(i,src='Polymarket',w='A',end=100):
 return ('Maxline',src,str(i),'A','B',i,2.1,0.5,0.024,w,end)
r=replay([sample(1),sample(1,'Stake'),sample(2,w='B'),sample(3,w=None,end=None)],110)['Maxline']
assert (r['free'],r['profit'],r['wr'],r['open'])==(95.5,.5,50,1),r
assert replay([],110)['Maxline']['wr']==None
r=replay([sample(i) for i in range(22)],50)['Maxline']
assert (r['open'],r['free'],r['skipped'])==(20,0,2)
r=replay([sample(i) for i in range(21)]+[sample(101,end=120)],110)['Maxline']
assert r['settled']==20 and r['open']==1 and r['skipped']==1
