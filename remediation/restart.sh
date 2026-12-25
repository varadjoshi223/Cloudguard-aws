#!/usr/bin/env bash
set -euo pipefail
ssm() { aws ssm "$@" --profile cloudguard --region ap-south-1 --no-cli-pager; }
case "${1:-}" in
  request)
    [[ ${2:-} =~ ^INC-[0-9a-f]{24}$ ]] || { echo "Supply the full incident ID"; exit 1; }
    ssm start-automation-execution --document-name CloudGuard-ApproveRestart \
      --parameters "Incident=$2" --tags Key=Project,Value=CloudGuard \
      --query AutomationExecutionId --output text
    ;;
  status|approve|reject)
    id="${2:?Supply execution ID}"
    ssm get-automation-execution --automation-execution-id "$id" \
      --query 'AutomationExecution.{Document:DocumentName,State:AutomationExecutionStatus,Incident:Parameters.Incident,Steps:StepExecutions[*].[StepName,StepStatus,FailureMessage]}' --output json
    if [[ $1 != status ]]; then
      doc=$(ssm get-automation-execution --automation-execution-id "$id" --query AutomationExecution.DocumentName --output text)
      [[ $doc == CloudGuard-ApproveRestart ]] || exit 1
      read -r -p "Type $1 to confirm this decision: " answer
      [[ $answer == "$1" ]] || exit 1
      type=Reject
      if [[ $1 == approve ]]; then type=Approve; fi
      ssm send-automation-signal --automation-execution-id "$id" --signal-type "$type"
    fi
    ;;
  *) echo "Use request INC-... or status|approve|reject EXECUTION_ID"; exit 1 ;;
esac
