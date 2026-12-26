#!/bin/bash
# Ask AWS directly whether anything from this project is left. Read-only. Every line should end with "none".
export AWS_PROFILE="${AWS_PROFILE:-cdc}" AWS_REGION=us-east-1 AWS_PAGER="" AWS_MAX_ATTEMPTS=3
found=$(mktemp)
c() {
  local answer
  if ! answer=$(eval "$2" 2>&1); then answer="CHECK FAILED"; fi
  answer=$(echo "$answer" | tr '\t\n' '  ' | sed -E 's/[0-9]{12}/ACCOUNT/g; s/ +$//')
  if [ -z "$answer" ] || [ "$answer" = "None" ]; then answer="none"; else echo x >>"$found"; fi
  printf '%-20s %s\n' "$1" "$answer"
}
c databases "aws rds describe-db-instances --query 'DBInstances[].DBInstanceIdentifier' --output text" &
c database-snapshots "aws rds describe-db-snapshots --snapshot-type manual --query 'DBSnapshots[].DBSnapshotIdentifier' --output text" &
c dms-instances "aws dms describe-replication-instances --query 'ReplicationInstances[].ReplicationInstanceIdentifier' --output text" &
c dms-tasks "aws dms describe-replication-tasks --query 'ReplicationTasks[].ReplicationTaskIdentifier' --output text" &
c streams "aws kinesis list-streams --query 'StreamNames' --output text" &
c firehose "aws firehose list-delivery-streams --query 'DeliveryStreamNames' --output text" &
c lambdas "aws lambda list-functions --query 'Functions[?starts_with(FunctionName,\`shop\`)].FunctionName' --output text" &
c secrets "aws secretsmanager list-secrets --query 'SecretList[?starts_with(Name,\`shop\`)].Name' --output text" &
c alarms "aws cloudwatch describe-alarms --alarm-name-prefix shop- --query 'MetricAlarms[].AlarmName' --output text" &
c schedules "aws scheduler list-schedules --name-prefix shop --query 'Schedules[].Name' --output text" &
c networks "aws ec2 describe-vpcs --filters Name=is-default,Values=false --query 'Vpcs[].VpcId' --output text" &
c public-addresses "aws ec2 describe-addresses --query 'Addresses[].PublicIp' --output text | sed 's/[0-9.]\{7,\}/one/g'" &
c buckets "aws s3api list-buckets --query 'Buckets[?starts_with(Name,\`shop-lake\`)].Name' --output text" &
c glue-databases "aws glue get-databases --query 'DatabaseList[?starts_with(Name,\`shop_\`)].Name' --output text" &
c athena-workgroups "aws athena list-work-groups --query 'WorkGroups[?starts_with(Name,\`shop\`)].Name' --output text" &
c topics "aws sns list-topics --query 'Topics[?contains(TopicArn,\`shop-alerts\`)].TopicArn' --output text" &
c roles "aws iam list-roles --query 'Roles[?starts_with(RoleName,\`shop-\`)||starts_with(RoleName,\`dms-\`)].RoleName' --output text" &
c log-groups "aws logs describe-log-groups --query 'logGroups[?contains(logGroupName,\`shop\`)].logGroupName' --output text" &
wait
[ -s "$found" ] && { rm "$found"; echo "Something is left"; exit 1; }
rm "$found"; echo "Nothing is left"
