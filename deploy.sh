#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
export AWS_PAGER=""
who=$(aws sts get-caller-identity --profile cloudguard --region ap-south-1 --query Arn --output text)
[[ "$who" =~ ^arn:aws:iam::[0-9]{12}:user/Cloudguard$ ]] || exit 1
echo "$who"
cfn(){ aws cloudformation "$@" --region "$region" --profile cloudguard; }
errors(){ cfn describe-stack-events --stack-name "$stack" --query 'StackEvents[?ResourceStatus==`CREATE_FAILED`].[LogicalResourceId,ResourceStatusReason]' --output table || true; }
stack_step(){
 local region=$1 stack=$2 file=cloudformation/$3.yml
 echo "$region / $stack"
 cfn validate-template --template-body "file://$file" --query Description
 local status name result
 local -a parameters=()
 if [[ "$stack" == cloudguard-api ]]; then
   parameters=(--parameters "ParameterKey=Api,ParameterValue=$api")
 fi
 if status=$(cfn describe-stacks --stack-name "$stack" --query 'Stacks[0].StackStatus' --output text 2>&1); then
   case "$status" in
    CREATE_COMPLETE|UPDATE_COMPLETE) echo "Existing stack skipped. Verify it separately.";return 0;;
    REVIEW_IN_PROGRESS) echo "Preparing a fresh change set for the unexecuted stack";;
    *) echo "Stop. Current stack status $status"; errors; exit 1;;
   esac
 elif [[ "$status" != *"does not exist"* ]]; then echo "$status"; exit 1; fi
 name="cg-create-$(date +%s)-$RANDOM"
 cfn create-change-set --stack-name "$stack" --change-set-name "$name" --change-set-type CREATE "${parameters[@]}" --capabilities CAPABILITY_NAMED_IAM --template-body "file://$file"
 if ! cfn wait change-set-create-complete --stack-name "$stack" --change-set-name "$name"; then
   cfn describe-change-set --stack-name "$stack" --change-set-name "$name" --query StatusReason
   exit 1
 fi
 cfn describe-change-set --stack-name "$stack" --change-set-name "$name" --query 'Changes[].ResourceChange.[Action,LogicalResourceId,ResourceType]' --output table
 read -r -p "Type $stack to execute or press Enter to stop: " result
 [[ "$result" == "$stack" ]] || exit 1
 cfn execute-change-set --stack-name "$stack" --change-set-name "$name"
 if ! cfn wait stack-create-complete --stack-name "$stack"; then errors; exit 1; fi
 echo "$stack CREATE_COMPLETE"
}
stack_step us-east-1 cloudguard-iam-forwarding iam-forwarding
stack_step ap-south-1 cloudguard-recovery remediation
python3 scripts/prepare.py --operator
api=$(aws cloudformation describe-stacks --stack-name cloudguard-recovery --query "Stacks[0].Outputs[?OutputKey=='ApiId'].OutputValue | [0]" --output text --region ap-south-1 --profile cloudguard)
[[ "$api" =~ ^[a-z0-9]+$ ]] || exit 1
echo "API ID $api. Create and attach CloudGuardV1Routes and CloudGuardV1Operator to Cloudguard."
read -r -p "Type ready after attaching both policies: " ready
[[ "$ready" == ready ]] || exit 1
stack_step ap-south-1 cloudguard-api api-gateway
echo "Verify live mode. Detach CloudGuardV1Deploy and CloudGuardV1Routes."
