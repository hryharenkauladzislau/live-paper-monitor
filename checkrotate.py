from names import rotation
class Page:
 def __init__(self):self.closed=False
 def is_closed(self):return self.closed
 def close(self):self.closed=True
pages={};seen={};want=set('abcdef')
for t in range(1000,1300,5):
 for k in rotation(pages,want,2,seen,t,{'c':1100}):
  assert k!='c' or t>=1100
  pages[k]=Page()
 assert len(pages)==2
assert set(seen)==want
list(rotation(pages,set(),2,seen,1301,{}))
assert not pages
