import time,os,sys,sqlite3,subprocess,shutil,signal
from pathlib import Path
src=Path(__file__).parent.resolve()
if not os.environ.get('PANEL_KEY'):sys.exit('Set PANEL_KEY first')
data=Path(os.environ.get('DATA_DIR',src/'data')).resolve()
data.mkdir(parents=True,exist_ok=True)
os.chdir(data)
with sqlite3.connect('day.db') as run:
 run.execute('create table if not exists run(start real)')
 run.execute('insert into run select ? where not exists(select 1 from run)',(time.time(),))
 end=run.execute('select start+2678400 from run').fetchone()[0]
from direct import open_db
poly=open_db('poly.db')
from marathon import connect,report
db=connect('comparison.db')
db.execute('create table if not exists line(ts real,url text,period text,a text,b text,p real,q real)')
procs={}
def halt(*args):
 for p in procs.values():
  if p.poll() is None:p.terminate()
 report(db)
 sys.exit(0)
signal.signal(signal.SIGTERM,halt)
scripts=['direct','scan','compare','result','maxline','mxresult','wallet','publiclines','venues','review','panel','valpaper','fonpaper']
if os.getenv('ODDS_API_IO_KEY'):
 scripts.extend(['winfeed','one_result'])
else:print('1win disabled: ODDS_API_IO_KEY missing')
t=0
import json
paused=False
while time.time()<end:
 usage=shutil.disk_usage(data)
 if usage.free<max(268435456,usage.total*.10):paused=True
 elif usage.free>max(335544320,usage.total*.13):paused=False
 if paused:
  for name,proc in procs.items():
   if name!='panel' and proc.poll() is None:proc.terminate()
 if time.time()>t:
  sizes={p.name:p.stat().st_size for p in Path(data).glob('*.db') if p.is_file()}
  print('RESOURCE v4',usage.free,usage.total,paused,sorted(sizes.items(),key=lambda z:-z[1])[:6],flush=True)
 for script in scripts:
  if paused and script!='panel':continue
  if script not in procs or procs[script].poll()!=None:
   if script in procs:print('RECOVERY',script,procs[script].returncode,flush=True)
   print('start',script)
   procs[script]=subprocess.Popen([sys.executable,'-u',str(src/(script+'.py')),str(int(end-time.time()))])
 if time.time()>t:
  print('heartbeat UTC',time.time(),'latest poly, bookmaker',poly.execute('select coalesce((select received from quote_v4 order by rowid desc limit 1),(select received from quotes order by rowid desc limit 1))').fetchone(),db.execute('select max(ts) from (select ts from line order by rowid desc limit 1000)').fetchone())
  report(db); t=time.time()+120
 time.sleep(min(15,max(0,end-time.time())))
halt()
