#!/usr/bin/env bash
# Build the app with the testnet config (no secrets) and deploy it to the
# Vercel project "constella-app" from a durable directory outside the repo.
# ./deploy.sh preview  -> a preview URL (no production change)
set -euo pipefail
cd "$(dirname "$0")"
npm run -s build
D="$HOME/.cache/constella-app-deploy"
mkdir -p "$D"
find "$D" -mindepth 1 -maxdepth 1 ! -name .vercel -exec rm -rf {} +
cp -r dist/* "$D/" && cp vercel.json "$D/"
# One domain (4 Dec 2026): the landing page is "/", the product is served for /app/* (vercel.json rewrites).
mv "$D/index.html" "$D/app.html"
grep -q "__CONTACT_EMAIL__" ../prototypes/landing/index.html && { echo "refusing: the launch-list privacy line still needs a contact email (__CONTACT_EMAIL__)"; exit 1; }
cp ../prototypes/landing/index.html "$D/index.html"
mkdir -p "$D/logos" && cp ../prototypes/landing/logos/*.svg ../prototypes/landing/logos/*.png "$D/logos/"
grep -q '"LOCAL_ONLY_secrets"' "$D/config.json" && { echo "refusing: config has secrets"; exit 1; }
cd "$D"
[ -d .vercel ] || vercel link --yes --project constella-app >/dev/null
if [ "${1:-}" = "preview" ]; then vercel deploy --yes; else vercel deploy --prod --yes; fi
rm -f .env.local   # vercel link writes an OIDC token here
