from contextlib import contextmanager
import json
from pathlib import Path
from unittest.mock import Mock
from urllib.parse import quote_plus

import pyarrow as pa
import pyarrow.parquet as pq

import evals.test_m1_import as fixtures
from backend.adapters.aws_ingestion import ArchiveLocation, S3Archive, notification
from backend.adapters.database import connect, transaction
from backend.worker.queue import process_delivery, VisibilityLease


class AWSIngestion(fixtures.ImportCases):
    def setUp(self):
        super().setUp()
        self.location=ArchiveLocation('test','processed/logan/','raw/logsynth/')
        self.key='processed/logan/run=one/batch=one/_SUCCESS.json'
        manifest=dict(bucket='test',source='web',run='one',cluster='prod',namespace='api',node='node',pod='pod-a',container='web',
            inputs=[dict(key='raw/logsynth/A',etag='1')],parquet_rows={'templates.parquet':1,'log_entries.parquet':2})
        self.objects={self.key:json.dumps(manifest).encode()}
        fixture_dir=self.directory/'s3-fixtures'
        fixture_dir.mkdir()
        for name,columns in (
            ('templates.parquet',dict(template_id=[7],template=['HTTP 503'],occurrence_count=[2])),
            ('log_entries.parquet',dict(template_id=[7,7],entry_id=[1,2],timestamp=[60,61],file_source=[None,None],original_text=['HTTP 503','HTTP 503']))):
            path=fixture_dir/name
            pq.write_table(pa.table(columns),path)
            self.objects[self.key.rsplit('/',1)[0]+'/'+name]=path.read_bytes()
        self.downloaded=[]
        def download(bucket,key,path):
            self.downloaded.append(Path(path))
            Path(path).write_bytes(self.objects[key])
        self.s3=Mock()
        self.s3.download_file.side_effect=download
        self.archive=S3Archive(self.s3,self.location)
        self.queue=Mock()
        def deleted(**kwargs):
            self.assertFalse(self.db.in_transaction)
            with connect() as observer:
                self.assertGreater(observer.execute('SELECT count(*) FROM log_batches').fetchone()[0],0)
        self.queue.delete_message.side_effect=deleted

    def message(self,key=None):
        record=dict(eventSource='aws:s3',eventName='ObjectCreated:Put',s3={'bucket':{'name':'test'},'object':{'key':quote_plus(key or self.key)}})
        return dict(MessageId='delivery',ReceiptHandle='receipt',Body=json.dumps({'Records':[record]}))

    def process(self,message=None,store=None):
        return process_delivery(message or self.message(),self.queue,'queue',self.archive,store or self.store,self.scorer)

    def test_commit_before_ack_replay_and_template_reuse_WORKER_01(self):
        self.process()
        self.assertEqual((self.store.totals()['events'],self.scorer.calls),(2,1))
        self.assertTrue(all(not path.exists() for path in self.downloaded))
        self.downloaded.clear()
        self.process()
        self.assertEqual((self.store.totals()['events'],self.scorer.calls),(2,1))
        self.assertEqual(len(self.downloaded),1) # manifest only, checkpoint skips Parquet
        other=self.key.replace('batch=one','batch=two')
        data=json.loads(self.objects[self.key]);data['inputs'][0]['key']='raw/logsynth/B'
        self.objects[other]=json.dumps(data).encode()
        for name in ('templates.parquet','log_entries.parquet'):
            self.objects[other.rsplit('/',1)[0]+'/'+name]=self.objects[self.key.rsplit('/',1)[0]+'/'+name]
        self.process(self.message(other))
        self.assertEqual((self.store.totals()['events'],self.scorer.calls),(4,1))
        self.assertEqual(self.db.execute('SELECT count(DISTINCT assessment_id) FROM batch_templates').fetchone()[0],1)

    def test_commit_failure_and_lost_ack(self):
        original=self.store.transaction
        @contextmanager
        def fail_commit():
            with transaction(self.db,write=True):
                yield
                raise RuntimeError('Injected commit failure')
        self.store.transaction=fail_commit
        with self.assertRaisesRegex(RuntimeError,'commit failure'):
            self.process()
        self.queue.delete_message.assert_not_called()
        self.assertEqual(self.store.totals()['events'],0)
        self.store.transaction=original
        self.queue.delete_message.side_effect=RuntimeError('Lost acknowledgement')
        with self.assertRaisesRegex(RuntimeError,'Lost acknowledgement'):
            self.process()
        calls=self.scorer.calls
        self.queue.delete_message.side_effect=None
        self.process()
        self.assertEqual(self.store.totals()['events'],2)
        self.assertEqual(self.scorer.calls,calls)

    def test_envelope_test_event_and_rejections(self):
        self.queue.delete_message.side_effect=None
        test=dict(MessageId='test',ReceiptHandle='r',Body=json.dumps({'Event':'s3:TestEvent','Bucket':'test'}))
        self.assertTrue(self.process(test)['test_event'])
        self.s3.download_file.assert_not_called()
        for body in ('bad','[]','{"Records":[]}',json.dumps({'Event':'s3:TestEvent','Bucket':'foreign'}),
                     self.message('unapproved/batch=one/_SUCCESS.json')['Body']):
            self.queue.reset_mock()
            with self.assertRaises((ValueError,KeyError,TypeError)):
                self.process(dict(MessageId='bad',ReceiptHandle='r',Body=body))
            self.queue.delete_message.assert_not_called()
        self.s3.download_file.assert_not_called()
        body=json.loads(self.message()['Body']);bad=json.loads(self.message()['Body'])['Records'][0]
        bad['s3']['bucket']['name']='foreign';body['Records'].append(bad)
        with self.assertRaises(ValueError):
            self.process(dict(MessageId='bad',ReceiptHandle='r',Body=json.dumps(body)))
        self.s3.download_file.assert_not_called()

    def test_read_and_raw_location_failure(self):
        data=json.loads(self.objects[self.key]);data['inputs'][0]['key']='other/A'
        self.objects[self.key]=json.dumps(data).encode()
        with self.assertRaisesRegex(ValueError,'Raw input'):
            self.process()
        self.queue.delete_message.assert_not_called()
        self.assertEqual(self.store.totals()['events'],0)
        self.assertTrue(all(not path.exists() for path in self.downloaded))
        data['inputs'][0]['key']='raw/logsynth/A';self.objects[self.key]=json.dumps(data).encode()
        del self.objects[self.key.rsplit('/',1)[0]+'/log_entries.parquet']
        with self.assertRaises(KeyError):
            self.process()
        self.queue.delete_message.assert_not_called()
        self.assertEqual(self.scorer.calls,0)

    def test_visibility_renewal_failure(self):
        lease=VisibilityLease(self.queue,'queue','receipt',30)
        lease.stop=Mock();lease.stop.wait.side_effect=[False,True]
        self.queue.change_message_visibility.side_effect=RuntimeError('network')
        lease.renew()
        self.assertIsInstance(lease.error,RuntimeError)
