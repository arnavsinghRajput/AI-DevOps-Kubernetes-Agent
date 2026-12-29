#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
umask 077
export AGENT_UID="$(id -u)"
export KUBECONFIG_PATH="$HOME/.kube/ai-kubernetes-agent-kind.config"
context=kind-kubernetes-demo-cluster
ca=$(kubectl --context="$context" -n agent-investigation get configmap kube-root-ca.crt -o 'jsonpath={.data.ca\.crt}')
test -n "$ca"
encoded=$(printf '%s\n' "$ca" | base64 | tr -d '\n')
token=$(kubectl --context="$context" -n agent-investigation create token evidence-reader --duration=1h)
test -n "$token"
tmp=$(mktemp "$KUBECONFIG_PATH.XXXXXX")
trap 'rm -f "$tmp"' EXIT
cat > "$tmp" <<YAML
apiVersion: v1
kind: Config
clusters:
- name: kind
  cluster:
    server: https://kubernetes-demo-cluster-control-plane:6443
    certificate-authority-data: $encoded
users:
- name: reader
  user:
    token: $token
contexts:
- name: investigation
  context:
    cluster: kind
    user: reader
current-context: investigation
YAML
unset token
mv "$tmp" "$KUBECONFIG_PATH"
docker compose -f docker-compose.yml -f compose.cluster.yml -f compose.kind.yml up --build -d --wait --no-deps --force-recreate backend
