#!/usr/bin/env bash
# Run from the kit root in an authorized educational lab. No side effects by default.
set -euo pipefail
cd "$(dirname "$0")/.."
mode=${1:-check}
export AWS_DEFAULT_REGION=us-east-1 AWS_REGION=us-east-1 AWS_PAGER=""
if [[ $mode == check ]]; then
  python3 -m infra.prepare
  echo 'Offline check passed. No AWS call.'
  exit 0
fi
case "$mode" in batch|lambda|ha|task|reviewers) ;; *) echo "Unknown mode" >&2; exit 2;; esac
[[ ${INCLUDED_LAB:-} == confirmed ]] || { echo "Confirm covered services and IAM permissions with the lab first." >&2; exit 2; }
[[ ${LAB_ACCOUNT:-} =~ ^[0-9]{12}$ ]] && [[ $(aws sts get-caller-identity --query Account --output text) == "$LAB_ACCOUNT" ]] || exit 2
if [[ $mode == ha ]]; then
  python3 -c 'import ipaddress,os; n=ipaddress.ip_network(os.environ["OPERATOR"]); assert n.version==4 and n.prefixlen==32 and n.network_address.is_global'
fi
if [[ $mode == task ]]; then docker version >/dev/null; fi
if [[ $mode == reviewers ]]; then
  [[ ${TEAM_IAM:-} == approved && ${FG_DATA_STACK:-} =~ ^fg-[0-9a-f]{10}-data$ ]] || exit 2
  [[ $(aws cloudformation describe-stacks --stack-name "$FG_DATA_STACK" --query "Stacks[0].Tags[?Key=='Project'].Value | [0]" --output text) == Fieldgate ]] || exit 2
  bucket=$(aws cloudformation describe-stacks --stack-name "$FG_DATA_STACK" --query "Stacks[0].Outputs[?OutputKey=='Bucket'].OutputValue | [0]" --output text)
  aws cloudformation deploy --stack-name "$FG_DATA_STACK-reviewers" --template-file infra/reviewers.yaml --capabilities CAPABILITY_IAM --parameter-overrides Bucket="$bucket"
  exit 0
fi
python3 -m infra.prepare
work=.local/fieldgate
input=$(cat "$work/input.sha")
worker=$(cat "$work/worker.sha")
name=fg-$(python3 -c 'import secrets;print(secrets.token_hex(5))')
vault=$name-data
e=.local/$name
mkdir -p "$e"
printf 'Evidence: %s\nStacks: %s and %s\n' "$e" "$vault" "$name"
out(){ aws cloudformation describe-stacks --stack-name "$1" --query "Stacks[0].Outputs[?OutputKey=='$2'].OutputValue | [0]" --output text; }
stack(){ aws cloudformation deploy --no-fail-on-empty-changeset --stack-name "$1" --template-file "infra/$2.yaml" --capabilities CAPABILITY_IAM --tags Project=Fieldgate --parameter-overrides "${@:3}"; }
containers=off
if [[ $mode == task ]]; then containers=on; fi
stack "$vault" storage Containers="$containers"
bucket=$(out "$vault" Bucket)
printf '%s\n' "$bucket" > "$e/bucket.txt"
for path in raw processed code; do
  aws s3 cp --recursive "$work/$path" "s3://$bucket/$path/" --sse AES256 --storage-class STANDARD --only-show-errors
done
aws s3api get-public-access-block --bucket "$bucket" > "$e/privacy.json"
aws s3api get-bucket-versioning --bucket "$bucket" > "$e/versioning.json"
args=(Bucket="$bucket" InputHash="$input")
case $mode in
 lambda)
  stack "$name" lambda "${args[@]}"
  fn=$(out "$name" Function)
  aws lambda invoke --function-name "$fn" --log-type Tail "$e/receipt.json" > "$e/invoke.json"
  python3 -c 'import json,sys;assert json.load(open(sys.argv[1]))["rows"]==6000' "$e/receipt.json"
  aws logs tail "$(out "$name" LogGroup)" --since 10m > "$e/application.log"
  aws cloudwatch get-dashboard --dashboard-name "$name-scores" > "$e/dashboard.json"
  aws cloudwatch describe-alarms --alarm-name-prefix "$name-" > "$e/alarms.json"
  ;;
 batch|task|ha)
  image=""
  if [[ $mode == task ]]; then
    repo=$(out "$vault" ImageRepo)
    registry=${repo%%/*}
    image=$repo:score
    docker build --platform linux/amd64 -f infra/Task.Dockerfile -t "$image" .
    aws ecr get-login-password | docker login --username AWS --password-stdin "$registry"
    docker push "$image"
    docker logout "$registry"
    printf '%s\n' "$image" > "$e/image.txt"
  fi
  args+=(WorkerHash="$worker" Mode="$mode")
  if [[ -n ${KEY_NAME:-} ]]; then args+=(Key="$KEY_NAME"); fi
  if [[ $mode == ha ]]; then args+=(Operator="$OPERATOR"); fi
  if [[ $mode == task ]]; then args+=(Image="$image"); fi
  stack "$name" compute "${args[@]}"
  if [[ $mode == batch ]]; then
    instance=$(out "$name" Instance)
    aws ec2 wait instance-stopped --instance-ids "$instance"
    aws ec2 describe-instances --instance-ids "$instance" > "$e/instance.json"
    aws ec2 describe-volumes --filters "Name=attachment.instance-id,Values=$instance" > "$e/volumes.json"
    aws ec2 get-console-output --instance-id "$instance" --latest > "$e/console.json"
  elif [[ $mode == task ]]; then
    cluster=$(out "$name" Cluster)
    net="awsvpcConfiguration={subnets=[$(out "$name" PublicA)],securityGroups=[$(out "$name" WorkerSG)],assignPublicIp=ENABLED}"
    arn=$(aws ecs run-task --launch-type FARGATE --cluster "$cluster" --task-definition "$(out "$name" Definition)" --network-configuration "$net" --query 'tasks[0].taskArn' --output text)
    aws ecs wait tasks-stopped --cluster "$cluster" --tasks "$arn"
    aws ecs describe-tasks --cluster "$cluster" --tasks "$arn" > "$e/task.json"
    python3 -c 'import sys,json;assert json.load(open(sys.argv[1]))["tasks"][0]["containers"][0]["exitCode"]==0' "$e/task.json"
  else
    echo "Read-only scores from the approved /32 only: $(out "$name" Endpoint)"
    echo "To exercise this fleet from that address run: bash infra/load.sh $name"
  fi
  ;;
esac
aws cloudformation describe-stack-resources --stack-name "$name" > "$e/resources.json"
aws s3 ls "s3://$bucket/" --recursive > "$e/objects.txt"
if [[ $mode != reviewers ]]; then
  aws s3 cp "s3://$bucket/results/" "$e/results/" --recursive --only-show-errors
  python3 -m infra.validate "$e/results" "$mode"
fi
echo "Save private evidence now. Remove both stacks and bucket versions when done as described in CLOUD_LAB.md."
