from pathlib import Path
import tempfile
from unittest import mock
import unittest

from remote_maven.notify import deliver
from remote_maven.store import Store


class NotificationTests(unittest.TestCase):
    def test_failed_notification_retries_without_rerunning_job(self):
        with tempfile.TemporaryDirectory() as temp:
            store=Store(Path(temp))
            job=store.submit('owner',{'request_id':'request','repository':'columbus','check_key':'verify',
                                      'callback':'thread','snapshot':{'digest':'original'}})[0]
            with store.transaction() as db:
                db.execute('INSERT INTO callbacks VALUES(?,?,?)',('owner','thread','https://example.com/private-token'))
            store.state(job,'passed',{'returncode':0})
            with mock.patch('urllib.request.urlopen',side_effect=OSError('offline')):
                deliver(store)
            self.assertEqual(store.get('owner',job)['state'],'passed')
            with store.transaction() as db:
                row=db.execute('SELECT * FROM notifications WHERE job=?',(job,)).fetchone()
                self.assertEqual(row['delivered'],0); self.assertEqual(row['attempts'],1)
                db.execute('UPDATE notifications SET due=0 WHERE job=?',(job,))
            response=mock.MagicMock(); response.__enter__.return_value.status=202
            with mock.patch('urllib.request.urlopen',return_value=response) as send:
                deliver(store); deliver(store)
                self.assertEqual(send.call_count,1)
                request=send.call_args.args[0]
                self.assertNotIn(b'private-token',request.data)
                self.assertEqual(request.get_header('User-agent'),'sStack-Remote-Maven/1')
            self.assertIsNone(store.claim())
