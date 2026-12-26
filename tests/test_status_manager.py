import unittest
from unittest.mock import patch
from app.services.status_manager import StatusManager
from app.services.hbbs_online import field, query


class HbbsTests(unittest.TestCase):
    def test_endpoint(self):
        self.assertEqual(StatusManager("example.org").port, 21115)
        self.assertEqual(StatusManager("example.org:22116").port, 22115)
        with self.assertRaises(ValueError):
            StatusManager("example.org:1")

    @patch("app.services.status_manager.query")
    def test_batches(self, fetch):
        fetch.side_effect = lambda h,p,o,ids,timeout: dict.fromkeys(ids,True)
        m = StatusManager("example.org")
        m.set_peer_ids(list(map(str,range(130)))+["1 2","12","bad",""])
        m._poll_once()
        self.assertEqual([len(c.args[3]) for c in fetch.call_args_list],[128,2])
        self.assertTrue(m.get_cached_status("1 2"))
        self.assertIsNone(m.get_cached_status("bad"))

    @patch("app.services.status_manager.query")
    def test_changes_and_timeout(self, fetch):
        fetch.side_effect = [{"1":True},{"1":False},TimeoutError()]
        m = StatusManager("host")
        m.set_peer_ids(["1"])
        for expected in (True,False,None):
            m._poll_once()
            self.assertIs(m.get_cached_status("1"),expected)

    @patch("app.services.status_manager.query")
    def test_removed(self, fetch):
        m = StatusManager("host")
        m.set_peer_ids(["1"])
        def change(*args, **kw):
            m.set_peer_ids(["2"])
            return {"1": True}
        fetch.side_effect = change
        m._poll_once()
        self.assertIsNone(m.get_cached_status("1"))

    @patch("app.services.hbbs_online.socket.create_connection")
    def test_split(self, c):
        payload = field(24,field(1,bytes([128,128])))
        sock = c.return_value.__enter__.return_value
        sock.recv.side_effect = [bytes([len(payload)*4])]+[bytes([v]) for v in payload]
        self.assertEqual(list(query("host",21115,"",list("123456789")).values()),[True]+[False]*7+[True])

    @patch("app.services.hbbs_online.socket.create_connection")
    def test_bad_frame(self,c):
        c.return_value.__enter__.return_value.recv.return_value=b""
        with self.assertRaises(OSError):
            query("host",21115,"",["2"])
