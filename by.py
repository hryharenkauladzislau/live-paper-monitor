import os
from playwright.sync_api import sync_playwright
def start(p):
 b=p.chromium.launch(headless=True,args=['--disable-dev-shm-usage','--renderer-process-limit=3','--disable-gpu'])
 ctx=b.new_context(viewport={'width':1500,'height':1000})
 ctx.route('**/*',lambda r:r.abort() if r.request.resource_type in ('font','media','image') else r.continue_())
 return b,ctx.new_page()
