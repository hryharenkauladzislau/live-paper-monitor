from bs4 import BeautifulSoup
import re,sqlite3,time,os
def parse(body):
 for row in BeautifulSoup(body,'html.parser').select('[data-test="ev-line"]'):
  link=row.select_one('a[href*="/event/"]')
  if not link:continue
  url=link['href'].split('?')[0]
  names=[x.get_text(strip=True) for x in row.select('[data-test="team"] strong')]
  if len(names)!=2:continue
  found=False
  for market in row.select('[data-test^="marketgroup--"]'):
   if market['data-test']!='marketgroup--mtch_r':continue
   titles=[x.text for x in market.select('[data-test="title"]')]
   prices=[x.text for x in market.select('[data-test="Coeff"] [data-test="price"]')]
   if titles==['1','2'] and len(prices)==len(names)==2 and all(re.fullmatch(r'\d+\.\d+',x) for x in prices):
    found=True
    yield url,market['data-test'],*names,*map(float,prices)
  if not found:yield url,'details',*names,None,None
if __name__=='__main__':
 for key in ['esports','volleyball','tennis']:
  if os.path.exists(key+'.html'):
   rows=list(parse(open(key+'.html').read()))
   print(key,len(rows),rows[:2])
