#!/bin/bash
# First start of the demo server (Amazon Linux 2023, arm64). Runs once, as EC2 user data.
set -euxo pipefail
DOMAIN=maxconcierge.tanushree.me
dnf install -y docker
fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
echo '/swapfile none swap sw 0 0' >> /etc/fstab
systemctl enable --now docker
mkdir -p /opt/max/caddy
cat > /opt/max/Caddyfile <<CADDY
$DOMAIN {
	header Strict-Transport-Security "max-age=31536000"
	reverse_proxy max:8000 {
		flush_interval -1
	}
}
CADDY
cat > /usr/local/bin/max-up <<'UP'
#!/bin/bash
# Fetches the latest settings and image, then restarts the demo. Everyone's sample data starts over.
set -euo pipefail
REGION=ap-south-1
REGISTRY=$(aws sts get-caller-identity --query Account --output text).dkr.ecr.$REGION.amazonaws.com
umask 077
aws secretsmanager get-secret-value --region $REGION --secret-id max-concierge/env --query SecretString --output text \
  | python3 -c 'import json,sys; [print(f"{k}={v}") for k, v in json.load(sys.stdin).items()]' > /opt/max/env
aws ecr get-login-password --region $REGION | docker login --username AWS --password-stdin $REGISTRY
docker pull $REGISTRY/max-concierge:latest
docker network inspect max >/dev/null 2>&1 || docker network create max
docker rm -f max 2>/dev/null || true
docker run -d --name max --network max --restart unless-stopped --env-file /opt/max/env \
  --log-opt max-size=10m --log-opt max-file=3 $REGISTRY/max-concierge:latest
docker inspect caddy >/dev/null 2>&1 || docker run -d --name caddy --network max --restart unless-stopped \
  -p 80:80 -p 443:443 -v /opt/max/Caddyfile:/etc/caddy/Caddyfile:ro -v /opt/max/caddy:/data caddy:2
docker image prune -f
UP
chmod 755 /usr/local/bin/max-up
/usr/local/bin/max-up
