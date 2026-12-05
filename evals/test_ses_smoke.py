import unittest
from unittest.mock import Mock

import evals.test_m3 as fixtures
from backend.adapters.alerts import SQLiteAlerts
from backend.adapters.database import transaction
from backend.adapters.email_delivery import SES, SQLiteDelivery
from backend.application.delivery import smoke_delivery
from backend.application.import_batch import import_batch
from backend.worker.dispatch import dispatch


class SESSmoke(unittest.TestCase):
    def setUp(self):
        fixtures.Milestone3.setUp(self)
        self.address='owner@example.test'
        self.db.execute("UPDATE app_settings SET ses_region='us-east-1',ses_sender=?",(self.address,))
        self.db.execute('INSERT INTO alert_recipients(email) VALUES (?)',(self.address,))
        import_batch(self.manifest,lambda:self.batch,self.store,self.scorer)
        self.identifier=self.db.execute('SELECT id FROM alert_emails').fetchone()[0]
        self.sender=Mock();self.sender.send.return_value='ses-fixture-id'
        self.delivery=SQLiteDelivery(self.db)

    def test_single_attempt_and_persisted_record(self):
        result=smoke_delivery(self.delivery,self.sender,self.identifier,self.address)
        self.assertEqual(result['provider_message_id'],'ses-fixture-id')
        row=self.db.execute('SELECT * FROM alert_emails WHERE id=?',(self.identifier,)).fetchone()
        self.assertEqual((row['status'],row['attempt_count'],row['provider_message_id']),('sent',1,'ses-fixture-id'))
        self.assertIsNotNone(row['sent_at'])
        with self.assertRaisesRegex(ValueError,'already attempted'):
            smoke_delivery(self.delivery,self.sender,self.identifier,self.address)
        self.assertEqual(self.sender.send.call_count,1)

    def test_uncertain_failure_not_retried_or_captured(self):
        self.sender.send.side_effect=TimeoutError('ambiguous')
        with self.assertRaises(TimeoutError):
            smoke_delivery(self.delivery,self.sender,self.identifier,self.address)
        with self.assertRaisesRegex(ValueError,'already attempted'):
            smoke_delivery(self.delivery,self.sender,self.identifier,self.address)
        self.assertEqual(dispatch(self.db,self.root/'capture'),0)
        self.assertEqual(self.sender.send.call_count,1)

    def test_recipient_and_region_rejected_before_reservation(self):
        for statement,value in (("UPDATE alert_emails SET recipient_snapshot_json=?",'["owner@example.test","other@example.test"]'),
                                ("UPDATE app_settings SET ses_region=?",'eu-west-1')):
            with transaction(self.db,write=True):
                self.db.execute(statement,(value,))
            with self.assertRaises(ValueError):
                smoke_delivery(self.delivery,self.sender,self.identifier,self.address)
        self.sender.send.assert_not_called()
        self.assertEqual(self.db.execute('SELECT attempt_count FROM alert_emails WHERE id=?',(self.identifier,)).fetchone()[0],0)

    def test_ses_envelope_has_one_recipient(self):
        client=Mock();client.send_email.return_value={'MessageId':'ses-fixture-id'}
        self.assertEqual(SES(client).send(self.address,{'subject':'test','body':'evidence'}),'ses-fixture-id')
        args=client.send_email.call_args.kwargs
        self.assertEqual(args['FromEmailAddress'],self.address)
        self.assertEqual(args['Destination'],{'ToAddresses':[self.address]})
