# AWS scoring results in eu-north-1

On 17 December 2026, EC2 and Lambda independently recomputed the metrics for 15 archived runs in Stockholm. Each checked the same 6,000 observations against the reference summaries. The earlier CloudShell experiment in us-east-1 generated the AWS model responses.

![Deployment in Stockholm](diagrams/stockholm.png)

## What the operator verified

The operator ran `python3 -m infra.status` in CloudShell using revision 909ddc8. The supplied terminal output reported four complete CloudFormation stacks, one compute stack and one storage stack per engine. Each private, versioned S3 bucket contained a verified result and its receipt. The checker compared the result hash with the log, verified the input manifest digest and matched every method summary. Both jobs evaluated the same records. Counting them twice would inflate the sample size.

| Check | Observation |
|---|---|
| Batch job | Private t3.micro, eu-north-1a, AMI ami-0f4ee4755de7eb299, stopped after scoring |
| Storage and identity | Encrypted 10 GiB gp3 volume, EC2 instance profile and no public instance address |
| Network | Four subnets spanning eu-north-1a and eu-north-1b |
| Lambda | One verified scoring result and one matching application log event |
| CloudWatch | Two dashboard widgets and one alarm. Alarm firing was not tested. |

## How the deployment works

The EC2 job processes one archived run at a time without loading model weights. This kept the workload small enough for a t3.micro. The launch template in infra/compute.yaml uses Amazon Linux 2023, standard CPU credits, IMDSv2 and a user-data script. The script checks the worker digest and shuts down after computation. No key pair was supplied and no SSH access was needed. Public subnets use the internet gateway. Private subnets use an S3 gateway endpoint. The worker security group permits HTTPS egress with no inbound access in batch mode. The Lambda stack has its own role, log group and error alarm. Its two dashboard widgets track invocations, errors and duration.

## Recheck without provisioning

In the existing CloudShell checkout, run `cd ~/fieldgate && python3 -m infra.status`. Show EC2 in the stopped state and open the Lambda CloudWatch dashboard in Stockholm. For a live demonstration, invoke the existing scoring function with an empty JSON object and check the new receipt, logs and dashboard. This writes another result and uses credits. Do not deploy another batch. Preserve the resources through the presentation.

The resource inventory comes from operator-supplied console text. Network routes, permissions and bootstrap details come from the deployed templates. The private ZIP files have not been independently inspected. The status check does not establish new model accuracy, high availability, a scaling event, alarm activation or final costs.
