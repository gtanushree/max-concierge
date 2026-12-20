# Hosting the demo

Everything runs in one container on a small AWS server: the site, the sample store, the API and the voice worker.
Caddy sits in front of it and handles HTTPS.

| What | Set up as |
| --- | --- |
| Server | EC2 `t4g.small` (2 GB), Amazon Linux 2023, with `server-setup.sh` as user data |
| Firewall | Ports 80 and 443 only. No SSH; use Session Manager. |
| Keys and password | Secrets Manager, `max-concierge/env`: one JSON object of the settings in the main README |
| Permissions | An instance role that can read that one secret and pull that one image |
| Image | An ECR repository called `max-concierge` |
| Domain | An A record for the server's address. Set the same name as `DOMAIN` in `server-setup.sh`. |

## Publish a change

From the top folder of the repository. The restart takes under a minute, and everyone's sample data starts over.

```bash
export AWS_REGION=ap-south-1
export REGISTRY=$(aws sts get-caller-identity --query Account --output text).dkr.ecr.$AWS_REGION.amazonaws.com

aws ecr get-login-password | docker login --username AWS --password-stdin $REGISTRY
docker build --platform linux/arm64 -t $REGISTRY/max-concierge:latest .
docker push $REGISTRY/max-concierge:latest
aws ssm send-command --instance-ids <instance id> --document-name AWS-RunShellScript --parameters 'commands=["max-up"]'
```

After changing only the secret, such as a new key or password, run just the last command.
