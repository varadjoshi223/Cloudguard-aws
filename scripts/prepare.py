"""Build local IAM documents. AWS calls only read identity and stack outputs."""
from pathlib import Path
import json, subprocess, sys, re
folder=Path(__file__).resolve().parents[1]/'iam'
folder.mkdir(exist_ok=True)
def query(*args):
    return subprocess.check_output(['aws',*args,'--profile','cloudguard','--region','ap-south-1','--no-cli-pager','--output','text'],text=True).strip()
def output(stack,key):
    return query('cloudformation','describe-stacks','--stack-name',stack,'--query',f"Stacks[0].Outputs[?OutputKey=='{key}'].OutputValue | [0]")
def statement(actions,resources,**conditions):
    data=dict(Effect='Allow',Action=actions.split(),Resource=resources)
    if conditions:data['Condition']=conditions
    return data
def write(name,sts):
    obj=dict(Version='2012-10-17',Statement=sts)
    assert len(json.dumps(obj,separators=(',',':')))<=6144
    p=folder/(name+'.json')
    p.write_text(json.dumps(obj,indent=2)+'\n')
    print(p)
identity=query('sts','get-caller-identity','--query','Arn')
if not re.fullmatch(r'arn:aws:iam::[0-9]{12}:user/Cloudguard',identity):
    sys.exit('Expected Cloudguard IAM user. Check your profile.')
account=identity.split(':')[4]
server=output('cloudguard-compute','InstanceId')
if not re.fullmatch(r'i-[0-9a-f]{8,17}',server):sys.exit('Check compute stack output')
print('Check account and server:',account,server)
iam=f'arn:aws:iam::{account}:'
def arn(service,path,region='ap-south-1'):
    return f'arn:aws:{service}:{region}:{account}:{path}'
events=iam+'role/CloudGuardV1Forward'
reader=iam+'role/CloudGuardV1Reader'
restart=iam+'role/CloudGuardV1Restart'
roles=[events,reader,restart]
table=arn('dynamodb','table/cloudguard-incidents')
logs=arn('logs','log-group:/aws/lambda/cloudguard-incident-reader')
function=arn('lambda','function:cloudguard-incident-reader')
rule=arn('events','rule/cloudguard-iam-forwarding','us-east-1')
docs=[arn('ssm','document/CloudGuard-'+n) for n in ['ApproveRestart','RestartContainer']]
def limit(role):return {'aws:PrincipalArn':role}
s=statement
if '--operator' in sys.argv:
    api=output('cloudguard-recovery','ApiId')
    if not re.fullmatch('[a-z0-9]+',api):sys.exit('Missing API ID')
    gateway='arn:aws:apigateway:ap-south-1::/apis/'+api
    write('CloudGuardV1Routes',[
        s('apigateway:GET',gateway),
        s('apigateway:GET apigateway:POST apigateway:DELETE',[gateway+'/'+p+end for p in ['routes','integrations','stages'] for end in ['','/*']])
    ])
    run=arn('ssm','automation-execution/*')
    write('CloudGuardV1Operator',[
        s('execute-api:Invoke',arn('execute-api',api+'/v1/GET/incidents')),
        s('cloudformation:DescribeStacks',arn('cloudformation','stack/cloudguard-api/*')),
        s('ssm:StartAutomationExecution',[arn('ssm','automation-definition/CloudGuard-ApproveRestart:*'),docs[0],run]),
        s('ssm:AddTagsToResource',run,StringEquals={'aws:RequestTag/Project':'CloudGuard'},**{'ForAllValues:StringEquals':{'aws:TagKeys':['Project']}}),
        s('ssm:GetAutomationExecution ssm:SendAutomationSignal',run,StringEquals={'aws:ResourceTag/Project':'CloudGuard'}),
        s('iam:PassRole',restart,StringEquals={'iam:PassedToService':'ssm.amazonaws.com'})])
    sys.exit()
write('CloudGuardV1Boundary',[
    s('events:PutEvents',arn('events','event-bus/default'),ArnEquals=limit(events)),
    s('dynamodb:Scan',table,ArnEquals=limit(reader)),
    s('logs:CreateLogStream logs:PutLogEvents',logs+':*',ArnEquals=limit(reader)),
    s('dynamodb:GetItem',table,ArnEquals=limit(restart)),
    s('ssm:SendCommand',[docs[1],arn('ec2','instance/'+server)],ArnEquals=limit(restart)),
    s('ssm:GetCommandInvocation ssm:ListCommandInvocations ssm:ListCommands','*',ArnEquals=limit(restart))])
stacks=[arn('cloudformation','stack/cloudguard-'+name+'/*',region) for name,region in [('iam-forwarding','us-east-1'),('api','ap-south-1'),('recovery','ap-south-1')]]
gateway='arn:aws:apigateway:ap-south-1::/apis'
write('CloudGuardV1Deploy',[
    s('cloudformation:ValidateTemplate cloudformation:GetTemplateSummary','*',StringEquals={'aws:RequestedRegion':['us-east-1','ap-south-1']}),
    s('cloudformation:DescribeStacks cloudformation:DescribeStackEvents cloudformation:DescribeChangeSet cloudformation:CreateChangeSet cloudformation:ExecuteChangeSet cloudformation:DeleteChangeSet cloudformation:ListStackResources cloudformation:DeleteStack cloudformation:GetTemplate',stacks,Null={'cloudformation:RoleArn':'true'}),
    s('iam:CreateRole',roles,ArnEquals={'iam:PermissionsBoundary':iam+'policy/CloudGuardV1Boundary'}),
    s('iam:GetRole iam:TagRole iam:UntagRole iam:DeleteRole iam:PutRolePolicy iam:GetRolePolicy iam:DeleteRolePolicy iam:ListRolePolicies iam:ListAttachedRolePolicies iam:ListRoleTags',roles),
    *[s('iam:PassRole',r,StringEquals={'iam:PassedToService':service+'.amazonaws.com'}) for r,service in zip(roles,['events','lambda','ssm'])],
    s('events:PutRule events:DescribeRule events:DeleteRule events:PutTargets events:RemoveTargets events:ListTargetsByRule events:TagResource events:UntagResource events:ListTagsForResource',rule),
    s('lambda:CreateFunction lambda:GetFunction lambda:GetFunctionConfiguration lambda:DeleteFunction lambda:ListTags lambda:TagResource lambda:UntagResource lambda:UpdateFunctionCode lambda:UpdateFunctionConfiguration lambda:GetPolicy lambda:AddPermission lambda:RemovePermission lambda:ListVersionsByFunction',function),
    s('logs:CreateLogGroup logs:DeleteLogGroup logs:PutRetentionPolicy logs:DeleteRetentionPolicy logs:TagResource logs:UntagResource logs:TagLogGroup logs:ListTagsLogGroup logs:ListTagsForResource',[logs,logs+':*']),
    s('logs:DescribeLogGroups','*',StringEquals={'aws:RequestedRegion':'ap-south-1'}),
    s('ssm:CreateDocument ssm:DescribeDocument ssm:GetDocument ssm:DeleteDocument ssm:ListDocumentVersions ssm:UpdateDocument ssm:UpdateDocumentDefaultVersion ssm:ListTagsForResource ssm:AddTagsToResource ssm:RemoveTagsFromResource',docs),
    s('apigateway:POST',gateway,StringEquals={'aws:RequestTag/Project':'CloudGuard'}),
    s('apigateway:GET',gateway+'/*',StringEquals={'aws:ResourceTag/Project':'CloudGuard'}),
    s('apigateway:DELETE',gateway+'/*',StringEquals={'aws:ResourceTag/Project':'CloudGuard'}),
    s('apigateway:GET','arn:aws:apigateway:ap-south-1::/tags/*')
])
