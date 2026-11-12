import tempfile
import threading
import unittest
from unittest.mock import patch
from pathlib import Path
from server import make_server
from check_service import check


class ServiceHealthTests(unittest.TestCase):
 def test_live_and_closed_port(self):
  with tempfile.TemporaryDirectory() as d:
   server=make_server(Path(d),0);port=server.server_port
   thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
   try:
    result=check(port);self.assertEqual(result['status'],'ready');self.assertEqual(result['sessions'],0)
   finally:server.shutdown();server.server_close();thread.join()
   self.assertIn(check(port)['status'],('not_listening','connection_failed'))
 def test_refused_is_distinct_from_timeout(self):
  with patch('check_service.socket.create_connection',side_effect=ConnectionRefusedError()):
   self.assertEqual(check()['status'],'not_listening')
  with patch('check_service.socket.create_connection',side_effect=TimeoutError()):
   self.assertEqual(check()['status'],'connection_failed')


if __name__=='__main__':unittest.main()
