import os,sys,time,signal,sqlite3
from pathlib import Path
from by import start,sync_playwright

def last_price():
    try:
        db=sqlite3.connect('file:comparison.db?mode=ro',uri=True,timeout=1)
        try:
            row=db.execute('select ts from line where p>1 and q>1 order by rowid desc limit 1').fetchone()
            return row[0] if row else 0
        finally:
            db.close()
    except sqlite3.Error:
        return None

def run():
    signal.alarm(120)
    born=time.time()
    until=born+int(sys.argv[1])
    pages={}; retry={}; empty={}; log=0
    with sync_playwright() as pw:
        browser,first=start(pw)
        ctx=first.context
        while time.time()<until:
            if not browser.is_connected():
                print('MARATHON v3 disconnected',flush=True)
                return
            counts={}
            for sport in ('esports','tennis','volleyball'):
                if time.time()<retry.get(sport,0):continue
                page=pages.get(sport)
                try:
                    if page is None or page.is_closed():
                        page=ctx.new_page()
                        pages[sport]=page
                        url='https://www.marathonbet.by/'+('su' if sport=='esports' else 'en')+'/live/'+sport
                        response=page.goto(url,wait_until='commit',timeout=12000)
                        if response and response.status>=400:
                            print('MARATHON HTTP',sport,response.status,flush=True)
                            retry[sport]=time.time()+300
                            pages.pop(sport).close()
                            continue
                        empty[sport]=time.time()
                    n=page.locator('[data-test="ev-line"]').count()
                    counts[sport]=n
                    if n:empty[sport]=time.time()
                    elif time.time()-empty[sport]>120:
                        pages.pop(sport).close()
                        continue
                    body=page.content()
                    tmp=Path(sport+'.tmp')
                    tmp.write_text(body)
                    tmp.replace(sport+'.html')
                except Exception as exc:
                    print('MARATHON page',sport,type(exc).__name__,flush=True)
                    if type(exc).__name__=='TargetClosedError' or not browser.is_connected():
                        print('MARATHON v3 replacing closed context',flush=True)
                        return
                    retry[sport]=time.time()+10
                    old=pages.pop(sport,None)
                    if old:
                        try:old.close()
                        except Exception:pass
            now=time.time()
            if now>=log:
                last=last_price()
                print('MARATHON rows',counts,'price_age',round(now-last) if last else None,flush=True)
                if now-max(last or 0,born)>180 and not all(retry.get(k,0)>now+10 for k in {"esports","tennis","volleyball"}):
                    print('MARATHON stale, recycling browser',flush=True)
                    return
                log=now+20
            signal.alarm(90)
            time.sleep(2)

if __name__=='__main__':run()
