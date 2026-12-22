import boto3
import hashlib
import json
import time

from datetime import datetime


# --------------------------------------------------
# CONFIGURATION
# --------------------------------------------------

REGION = "Your AWS Region"

ACCOUNT = "Your account ID"

TABLE = boto3.resource(
    "dynamodb",
    region_name=REGION
).Table("cloudguard-incidents")

SNS = boto3.client(
    "sns",
    region_name=REGION
)

TOPIC = (
    f"arn:aws:sns:{REGION}:{ACCOUNT}:cloudguard-incidents"
)


# --------------------------------------------------
# EXTRACT ITEMS FROM CLOUDTRAIL REQUESTS
# --------------------------------------------------

def items(x):

    if isinstance(x, list):
        return x

    return (x or {}).get("items", [])


# --------------------------------------------------
# DETECT PUBLIC SSH ACCESS
# --------------------------------------------------

def public_ssh(p):

    rules = items(p.get("ipPermissions"))

    rules += [
        r.get("securityGroupRule", {})
        for r in items(p.get("securityGroupRuleSet"))
    ]

    for r in rules or [p]:

        proto = str(r.get("ipProtocol"))

        ssh = proto == "-1" or (
            proto in ("tcp", "6")
            and int(r.get("fromPort", -1))
            <= 22
            <= int(r.get("toPort", -1))
        )

        ranges = (
            [r]
            + items(r.get("ipRanges"))
            + items(r.get("ipv6Ranges"))
        )

        if ssh and any(
            x.get("cidrIp") == "0.0.0.0/0"
            or x.get("cidrIpv4") == "0.0.0.0/0"
            or x.get("cidrIpv6") == "::/0"
            for x in ranges
        ):
            return True

    return False


# --------------------------------------------------
# INCIDENT DETECTION
# --------------------------------------------------

def detect(e):

    d = e["detail"]

    p = d.get("requestParameters") or {}

    action = d.get("eventName", "")

    source = e["source"]

    # Ignore failed API requests

    if d.get("errorCode"):
        return

    # ----------------------------------------------
    # 1. CLOUDWATCH ALARMS
    # ----------------------------------------------

    if source == "aws.cloudwatch":

        name = d["alarmName"]

        if d["state"]["value"] == "ALARM":

            if name == "cloudguard-high-cpu":

                yield "HIGH_CPU", "MEDIUM", name

            elif name == "cloudguard-application-errors":

                yield "APPLICATION_ERRORS", "HIGH", name

    # ----------------------------------------------
    # 2. EC2 STOP DETECTION
    # ----------------------------------------------

    elif source == "aws.ec2" and action == "StopInstances":

        for x in items(p.get("instancesSet")):

            yield (
                "EC2_STOP_REQUEST",
                "HIGH",
                x["instanceId"]
            )

    # ----------------------------------------------
    # 3. SECURITY GROUP CHANGES
    # ----------------------------------------------

    elif source == "aws.ec2" and action in (

        "AuthorizeSecurityGroupIngress",
        "AuthorizeSecurityGroupEgress",
        "RevokeSecurityGroupIngress",
        "RevokeSecurityGroupEgress",
        "ModifySecurityGroupRules"

    ):

        group = (
            p.get("groupId")
            or p.get("groupName")
            or e["id"]
        )

        if (
            action == "AuthorizeSecurityGroupIngress"
            and public_ssh(p)
        ):

            yield "PUBLIC_SSH_RULE", "CRITICAL", group

        else:

            yield "SECURITY_GROUP_CHANGE", "MEDIUM", group

    # ----------------------------------------------
    # 4. IAM POLICY CHANGES
    # ----------------------------------------------

    elif source == "aws.iam" and "Policy" in action:

        target = next(

            (
                p[k]
                for k in (
                    "userName",
                    "roleName",
                    "groupName",
                    "policyArn",
                    "policyName"
                )
                if p.get(k)
            ),

            e["id"]
        )

        yield "IAM_POLICY_REVIEW", "HIGH", target

    # ----------------------------------------------
    # 5. S3 PUBLIC ACCESS CHANGES
    # ----------------------------------------------

    elif source == "aws.s3" and action in (

        "PutBucketPublicAccessBlock",
        "DeleteBucketPublicAccessBlock",
        "PutBucketPolicy",
        "DeleteBucketPolicy",
        "PutBucketAcl"

    ):

        yield (
            "S3_ACCESS_REVIEW",
            "HIGH",
            p.get("bucketName") or e["id"]
        )


# --------------------------------------------------
# MAIN LAMBDA HANDLER
# --------------------------------------------------

def lambda_handler(event, context):

    # Accept events from our AWS account

    if event["account"] != ACCOUNT:

        return []

    d = event["detail"]

    user = d.get("userIdentity") or {}

    actor = (
        user.get("arn")
        or user.get("userName")
        or user.get("invokedBy")
        or event["source"]
    )

    action = (
        d.get("eventName")
        or d.get("alarmName")
    )

    # Unique event identifier

    eid = d.get("eventID") or event["id"]

    # Fixed ten-minute incident window

    window = int(
        datetime.fromisoformat(
            event["time"]
        ).timestamp()
    ) // 600

    result = []

    # Process detected incidents

    for kind, severity, resource in detect(event):

        # Generate a consistent incident ID

        key = json.dumps([
            event["region"],
            kind,
            resource,
            actor,
            action,
            window
        ])

        iid = "INC-" + hashlib.sha256(
            key.encode()
        ).hexdigest()[:24]

        # Create incident record

        record = dict(

            incident_id=iid,

            incident_type=kind,

            severity=severity,

            resource_id=resource,

            actor=actor,

            action=action,

            region=event["region"],

            status="OPEN",

            first_seen=event["time"],

            first_event=eid,

            expires_at=int(time.time()) + 604800,

            occurrence_count=1,

            seen={eid},

            notified=False
        )

        pk = {
            "incident_id": iid
        }

        conflict = (
            TABLE.meta.client.exceptions
            .ConditionalCheckFailedException
        )

        # ------------------------------------------
        # STORE NEW INCIDENT
        # ------------------------------------------

        try:

            TABLE.put_item(

                Item=record,

                ConditionExpression=(
                    "attribute_not_exists(incident_id)"
                )
            )

        # ------------------------------------------
        # HANDLE DUPLICATE INCIDENTS
        # ------------------------------------------

        except conflict:

            old = TABLE.get_item(

                Key=pk,

                ConsistentRead=True

            )["Item"]

            # Another event in the same incident window

            if old["first_event"] != eid:

                try:

                    TABLE.update_item(

                        Key=pk,

                        UpdateExpression=(
                            "ADD occurrence_count :one, "
                            "seen :ids"
                        ),

                        ConditionExpression=(
                            "attribute_exists(incident_id) "
                            "AND NOT contains(seen, :id)"
                        ),

                        ExpressionAttributeValues={
                            ":one": 1,
                            ":ids": {eid},
                            ":id": eid
                        }
                    )

                except conflict:

                    # Event already counted

                    pass

                result.append([
                    iid,
                    "GROUPED_OR_DUPLICATE"
                ])

                continue

            # Skip an already notified duplicate

            if old["notified"]:

                result.append([
                    iid,
                    "DUPLICATE"
                ])

                continue

        # ------------------------------------------
        # PREPARE EMAIL MESSAGE
        # ------------------------------------------

        message = "\n".join(

            f"{k}: {v}"

            for k, v in record.items()

            if k not in (
                "seen",
                "notified",
                "expires_at",
                "occurrence_count"
            )
        )

        # ------------------------------------------
        # PUBLISH SNS NOTIFICATION
        # ------------------------------------------

        SNS.publish(

            TopicArn=TOPIC,

            Subject=(
                f"[CloudGuard] {severity} - {kind}"
            ),

            Message=message
        )

        # Mark notification as successfully published

        TABLE.update_item(

            Key=pk,

            UpdateExpression="SET notified = :yes",

            ExpressionAttributeValues={
                ":yes": True
            }
        )

        result.append([
            iid,
            "PUBLISHED"
        ])

    return result
