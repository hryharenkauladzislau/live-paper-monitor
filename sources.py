import os,re
def path(k):
 return 'onewin.db' if k=='1win' else 'feed_'+k.encode().hex()+'.db'
def book(msg):
 k=str(msg.get('bookie') or msg.get('bookmaker') or '').strip().casefold()
 if not re.fullmatch('[a-z0-9][a-z0-9 ._-]{0,60}',k) or 'polymarket' in k:return
 allowed=os.getenv('PAPER_BOOKS','*').casefold().split(',')
 if '*' in allowed or k in allowed:return k
