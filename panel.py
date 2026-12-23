from valuebank import replay,SQL
from tickets import history
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import os,json,time,sqlite3,hmac
from pathlib import Path
def read(file,query):
 try:
  db=sqlite3.connect('file:'+file+'.db?mode=ro',uri=True,timeout=2)
  try:return list(db.execute(query))
  finally:db.close()
 except sqlite3.Error:return []
def data():
 stats=read('venues','select site,bank,updated,summary from stats order by updated')
 windows=read('venues','select site,metrics from windows where cutoff=(select max(cutoff) from windows w where w.site=windows.site)')
 joint=read('portfolio',"select name,summary from scenarios where name like 'Marathon+Maxline-%' order by rowid")
 results=read('review','select site,id,t,checked,pm,external,status from results order by t desc limit 200')
 import shutil
 space=shutil.disk_usage('.')
 health={}
 for site,file,sql in [('Maxline','maxline','select ts from mxline order by rowid desc limit 1'),('Marathon','comparison','select ts from line order by rowid desc limit 1'),('Polymarket','poly','select received from quote_v4 order by rowid desc limit 1'),('Fonbet','fonshadow','select received from quotes order by rowid desc limit 1')]:
  health[site]=(read(file,sql) or [[None]])[0][0]
 for site,ts in read('guestlines',"select site,max(observed) from (select site,observed from snapshots order by rowid desc limit 5000) group by site"):health[site]=ts
 uptime={}
 for site,ok,total in read('venues',"select site,sum(case when json_extract(metrics,'$.age') between 0 and 180 then 1 else 0 end),count(*) from windows where cutoff>=strftime('%s','now')-43200 group by site"):
  uptime[site]=[ok,total]
 return dict(uptime=uptime,health=health,space=[space.free,space.total],value=replay(read('valuepaper',SQL)) if read('valuepaper',"select 1 from sqlite_master where name='trials'") else {},samples=read('valuepaper','select site,src,t,n from samples'),trades=history(read),now=time.time(),stats=[[s,b,t,json.loads(v)] for s,b,t,v in stats],windows={s:json.loads(v) for s,v in windows},joint={a.split('@')[0].split('-')[-1]:json.loads(v) for a,v in joint},results=results)
class Handler(BaseHTTPRequestHandler):
 timeout=8
 def log_message(self,*args):pass
 def do_GET(self):
  if self.path=='/':
   body=Path(__file__).with_name('panel.html').read_bytes();kind='text/html'
  elif self.path=='/stats':
   key=os.getenv('PANEL_KEY','')
   if not key or not hmac.compare_digest(self.headers.get('Authorization','').encode(),('Bearer '+key).encode()):
    self.send_error(401);return
   body=json.dumps(data()).encode();kind='application/json'
  else:self.send_error(404);return
  self.send_response(200)
  for k,v in [('Content-Type',kind+'; charset=utf-8'),('Cache-Control','private, no-store'),('Referrer-Policy','no-referrer'),('X-Content-Type-Options','nosniff'),('Content-Security-Policy',"default-src 'self'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; frame-ancestors 'none'; base-uri 'none'"),('Content-Length',str(len(body)))]:self.send_header(k,v)
  self.end_headers();self.wfile.write(body)
if __name__=='__main__':
 port=int(os.getenv('PORT','8080'));print('PANEL port',port,flush=True)
 __import__('http.server',fromlist=['HTTPServer']).HTTPServer(('0.0.0.0',port),Handler).serve_forever()
