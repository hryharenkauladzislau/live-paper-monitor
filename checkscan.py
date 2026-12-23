import scan,sys
from unittest.mock import MagicMock
sys.argv=['scan','300']
scan.signal.alarm=lambda _:None
for connected in [True,False]:
 b=MagicMock()
 b.is_connected.return_value=connected
 first=MagicMock()
 first.context.new_page.side_effect=type('TargetClosedError',(Exception,),{})()
 scan.start=lambda p:(b,first)
 scan.sync_playwright=MagicMock()
 scan.time.sleep=lambda t:sys.exit(1)
 scan.run()
 assert first.context.new_page.call_count==int(connected)
