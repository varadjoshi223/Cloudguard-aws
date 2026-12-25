import json, os, sys, unittest, time
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch, MagicMock
import yaml

root = Path(__file__).resolve().parents[1]
def template(name):
    return yaml.load((root/'cloudformation'/(name+'.yml')).read_text(), Loader=yaml.BaseLoader)['Resources']

api = template('api-gateway')
code = api['Reader']['Properties']['Code']['ZipFile']
sample = json.loads((root/'dashboard/demo.json').read_text())['items']

class CloudGuard(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, TABLE='test', INSTANCE='i-test', GROUP='sg-demo')
        env.start()
        self.addCleanup(env.stop)
        self.mod = {}
        self.engine = {}
        with patch.dict(sys.modules, boto3=MagicMock()):
            exec(code,self.mod)
            exec((root/'reference/lambda_function.py').read_text(),self.engine)
        self.ctx = MagicMock(invoked_function_arn='arn:aws:lambda:ap-south-1:123456789012:function:demo')
        self.ctx.get_remaining_time_in_millis.return_value=18000

    def link(self, **changes):
        alarm = dict(sample[0])
        alarm.pop('possible_cause')
        return self.mod['correlate']([alarm, dict(sample[1],**changes)])[0].get('possible_cause')

    def test_link(self):
        self.assertEqual(self.link()['seconds_before'],360)

    def test_other_group(self):
        self.assertIsNone(self.link(resource_id='sg-unrelated'))

    def test_wrong_region(self):
        self.assertIsNone(self.link(region='us-east-1'))

    def test_wrong_time(self):
        for t in ['10:36:59','10:52:00','11:00:00']:
            self.assertIsNone(self.link(first_seen='2026-12-22T'+t+'Z'))

    def test_scan(self):
        scan=self.mod['table'].scan
        scan.side_effect=[{'Items':[dict(sample[0],expires_at=1)], 'LastEvaluatedKey':{'incident_id':'next'}},
                          {'Items':[dict(sample[1],seen={'secret'},occurrence_count=Decimal(3))]}]
        with patch.object(time,'sleep'):
            result=json.loads(self.mod['handler']({},self.ctx)['body'])
        self.assertEqual(result,{'items':[dict(sample[1],occurrence_count=3)],'partial':False})
        self.assertEqual(scan.call_args.kwargs['ExclusiveStartKey'],{'incident_id':'next'})

    def test_partial(self):
        self.ctx.get_remaining_time_in_millis.return_value=3000
        self.mod['table'].scan.return_value={'Items':[],'LastEvaluatedKey':{'incident_id':'next'}}
        self.assertTrue(json.loads(self.mod['handler']({},self.ctx)['body'])['partial'])

    def test_api(self):
        self.assertEqual(api['Route']['Properties']['AuthorizationType'],'AWS_IAM')
        self.assertEqual(api['Route']['Properties']['RouteKey'],'GET /incidents')

    def test_forward(self):
        rule=template('iam-forwarding')['IAMForwardingRule']['Properties']
        self.assertIn('ap-south-1',rule['Targets'][0]['Arn'])
        for action in rule['EventPattern']['detail']['eventName']:
            event=dict(source='aws.iam',id='test',detail={'eventName':action})
            self.assertEqual(list(self.engine['detect'](event))[0][0],'IAM_POLICY_REVIEW')

    def test_no_foreign_account(self):
        self.assertEqual(self.engine['lambda_handler']({'account':'999999999999'},self.ctx),[])

    def test_duplicate(self):
        class Duplicate(Exception): pass
        table=self.engine['TABLE']
        table.meta.client.exceptions.ConditionalCheckFailedException=Duplicate
        table.put_item.side_effect=Duplicate
        table.get_item.return_value={'Item':dict(first_event='unique',notified=True)}
        self.assertEqual(self.engine['store_incident'](dict(incident_id='test',first_event='unique')),'DUPLICATE')

    def test_approval(self):
        r=template('remediation')
        steps=r['Recovery']['Properties']['Content']['mainSteps']
        self.assertEqual([s['action'] for s in steps],['aws:assertAwsResourceProperty','aws:approve','aws:runCommand'])
        self.assertTrue(all(s['onFailure']=='Abort' for s in steps))
        self.assertEqual(steps[0]['inputs']['DesiredValues'],['APPLICATION_ERRORS'])
        self.assertEqual(steps[2]['inputs']['InstanceIds'],['cloudguard-compute-InstanceId'])
        command=r['RestartCommand']['Properties']['Content']['mainSteps'][0]['inputs']['runCommand'][0]
        self.assertNotIn('{{',command)
        self.assertIn('cloudguard-app',command)
