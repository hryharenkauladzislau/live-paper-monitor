import re,unicodedata
from verify import norm
def key(sport,s):
 s=unicodedata.normalize('NFKC',s).casefold().strip().replace('ł','l').replace('đ','d').replace('ı','i')
 if sport=='tennis' and not re.search(r'[/&+]',s):
  parts=re.findall(r"[^\W_]+",s)
  if len(parts)==2 and min(map(len,parts))>=2:
   return tuple(sorted(norm(p) for p in parts))
 if sport=='esports':
  s=re.sub(r'^team\s+(.+)$',r'\1',s)
  s=re.sub(r'\s+team$','',s)
  s=re.sub(r'\be[ -]sports\b','esports',s)
 if sport=='volleyball':
  s=re.sub(r'\s*\((?:ж|w|women)\)$',' women',s)
 return norm(s)
def resolve(sport,x,y,roster):
 if sport=="tennis":x,y=PAIRS.get((norm(x),norm(y)),(x,y))
 a,b=key(sport,x),key(sport,y)
 if not a or not b or a==b:return
 hits=set()
 for sp,event,l,r in roster:
  if sport!=sp:continue
  c,d=key(sp,l),key(sp,r)
  if (a,b)==(c,d):hits.add((event,l,r))
  if (a,b)==(d,c):hits.add((event,r,l))
 if len(hits)==1:return hits.pop()
 if not hits and sport=="tennis":return translit_pair(x,y,roster)
def roster(poly,t):
 return list(poly.execute("select distinct sport,event,side,opponent from tokens join live_rates a on event||':'||period=a.id where a.ts>?",(t-300,)))
def audit(source,raw,teams):
 for sport in sorted({s for s,x,y in raw}):
  group={(x,y) for s,x,y in raw if s==sport}
  exact=0;added=[];missing=[]
  for x,y in sorted(group):
   z=resolve(sport,x,y,teams)
   if not z:missing.append((x,y))
   elif (norm(x),norm(y))==(norm(z[1]),norm(z[2])):exact+=1
   else:added.append((x,y,z[1],z[2]))
  print('NAMES',source,sport,len(group),exact,len(added),len(missing),added[:3],missing[:16],flush=True)

# These abbreviations are valid only as an opposing pair in a unique live singles event.
PAIRS={}
for row in """Арифуллина А|Павликовска З|Arina Arifullina|Zuzanna Pawlikowska
Бакс Ф|Райан-Зиганн С|Florent Bax|Sam Ryan Ziegann
Жьяну Ф-К|Муякич А|Filip Cristian Jianu|Alen Mujakic
Карцева А|Бьянки А|Anna Kartseva|Anja Bianchi
Мюллер Кэлвин|Фитриади М-Р|Calvin Mueller|M Rifqi Fitriadi
Реге А|Беднарж З|Alyssa Reguer|Zuzanna Bednarz
Сиедат Ф|Юлдашева С|Franziska Sziedat|Sevil Yuldasheva
Такахата Р|Сусанто Э|Riku Takahata|Anthony Susanto
Чирич А|Афанасьев А|Aleksa Ciric|Artjoms Afanasjevs
Чырпанлы Д|Йорук И|Defne Cirpanli|Ilay Yoruk
Аксини Э|Стрыкова Ю-А|Elysa Axinie|Justyna Anna Strykova
Бьянки А|Срибна Я|Anja Bianchi|Yaroslava Sribna
Глушкова А|Господинова М|Andreya Glushkova|Monika Gospodinova
Гшиль А|Угель Л|Alexander Gschiel|Luca Ugel
Зайдель Э|Кухаренко П|Ella Seidel|Polina Kuharenko
Сотебьер Я|Гасанов Р|Jannik Soetebier|Raffael Gasanov
Такахаши Х|Курода К|Hikaru Takahashi|Keita Kuroda
Туна А К|Ди Вита Р|Aril Kayra Tuna|Riccardo DI VITA
Фуфыгин М|Каравелли М|Mikhail Fufygin|Matteo Caravelli
Честовалиев С|Афанасьев А|Samuil Chestovaliev|Artjoms Afanasjevs""".splitlines():
 x,y,l,r=row.split('|')
 PAIRS[norm(x),norm(y)]=(l,r)
 PAIRS[norm(y),norm(x)]=(r,l)

_RU=dict(zip('абвгдеёжзийклмнопрстуфхцчшщъыьэюя','a b v g d e yo zh z i y k l m n o p r s t u f kh ts ch sh shch _ y _ e yu ya'.split()))
def initials(raw):
 m=re.fullmatch(r'([а-яё]{4,}(?:[- ][а-яё]{3,})*)\s+([а-яё](?:[. -]+[а-яё])?)\.?',raw.strip().casefold())
 if not m:return
 surname=''.join(_RU.get(c,'') for c in m[1]).replace('_','')
 return surname,tuple(_RU[c][0] for c in m[2] if c in _RU)
def player(sig,full):
 if not sig or re.search(r'[/&+()]',full):return False
 if full.count(',')==1:
  last,first=full.split(',')
  full=first+' '+last
 words=[norm(z) for z in re.split(r'[\s-]+',full.strip()) if z]
 last,letters=sig
 return len(words)>len(letters) and all(words) and tuple(w[0] for w in words[:len(letters)])==letters and ''.join(words[len(letters):])==last
def translit_pair(x,y,teams):
 a,b=initials(x),initials(y)
 if not a or not b or a==b:return
 hits=set()
 for sp,event,l,r in teams:
  if sp!='tennis':continue
  for u,v in [(l,r),(r,l)]:
   if player(a,u) and player(b,v):hits.add((event,u,v))
 if len(hits)==1:return hits.pop()

def rotation(pages,wanted,limit,seen,now,cooldown):
 for url in list(pages):
  if url not in wanted or pages[url].is_closed():
   page=pages.pop(url)
   if not page.is_closed():page.close()
 for url in list(seen):
  if url not in wanted:seen.pop(url)
 waiting=sorted((u for u in wanted-set(pages) if cooldown.get(u,0)<=now),key=lambda u:(seen.get(u,0),u))
 if waiting and len(pages)>=limit:
  oldest=min(pages,key=lambda u:seen.get(u,0))
  if now-seen.get(oldest,0)>=60:
   pages.pop(oldest).close()
 for url in waiting[:max(0,limit-len(pages))]:
  seen[url]=now
  yield url
