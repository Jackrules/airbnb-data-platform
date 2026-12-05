#!/usr/bin/env bash
# Delete everything create_stack.sh made (run at the end of the project to stop using lab credit).
# Deletes the database permanently, with no final snapshot. Asks before doing anything.
set -uo pipefail
export AWS_DEFAULT_REGION=${AWS_REGION:-us-east-1}
ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
BUCKET=${BUCKET:-airbnb-platform-$ACCOUNT}
read -r -p "Delete the airbnb-app server, the airbnb-dw database (no snapshot) and bucket $BUCKET? Type yes: " ok
[ "$ok" = "yes" ] || { echo "nothing deleted"; exit 1; }

IID=$(aws ec2 describe-instances --filters Name=tag:Name,Values=airbnb-app \
      Name=instance-state-name,Values=pending,running,stopping,stopped \
      --query 'Reservations[0].Instances[0].InstanceId' --output text)
for alloc in $(aws ec2 describe-addresses --filters Name=tag:project,Values=airbnb-platform --query 'Addresses[].AllocationId' --output text); do
  assoc=$(aws ec2 describe-addresses --allocation-ids "$alloc" --query 'Addresses[0].AssociationId' --output text)
  [ "$assoc" != "None" ] && aws ec2 disassociate-address --association-id "$assoc"
  aws ec2 release-address --allocation-id "$alloc" && echo "released Elastic IP $alloc"
done
if [ "$IID" != "None" ]; then
  aws ec2 terminate-instances --instance-ids "$IID" >/dev/null && echo "terminating $IID"
  aws ec2 wait instance-terminated --instance-ids "$IID"
fi
aws rds delete-db-instance --db-instance-identifier airbnb-dw --skip-final-snapshot --delete-automated-backups >/dev/null \
  && echo "deleting database airbnb-dw" && aws rds wait db-instance-deleted --db-instance-identifier airbnb-dw
for g in airbnb-db-sg airbnb-app-sg; do
  id=$(aws ec2 describe-security-groups --filters Name=group-name,Values=$g --query 'SecurityGroups[0].GroupId' --output text)
  [ "$id" != "None" ] && aws ec2 delete-security-group --group-id "$id" && echo "deleted $g"
done
aws s3 rb "s3://$BUCKET" --force && echo "deleted bucket $BUCKET"
