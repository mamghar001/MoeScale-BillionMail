#!/usr/bin/env bash
# Pre-flight deliverability verifier for self-hosted Postfix + OpenDKIM.
# Usage: verify_deliverability.sh <domain> <mail_host> <vps_ip> [dkim_selector]
set -euo pipefail

if [ "$#" -lt 3 ]; then
  echo "Usage: $0 <domain> <mail_host> <vps_ip> [dkim_selector]" >&2
  exit 1
fi

DOMAIN="$1"
MAIL_HOST="$2"
VPS_IP="$3"
SELECTOR="${4:-default}"
PASS=0
WARN=0
FAIL=0

ok()   { echo "  [PASS] $*"; PASS=$((PASS+1)); }
warn() { echo "  [WARN] $*"; WARN=$((WARN+1)); }
fail() { echo "  [FAIL] $*"; FAIL=$((FAIL+1)); }

echo "=== Deliverability Pre-Flight: $DOMAIN ($MAIL_HOST / $VPS_IP) ==="

# 1. PTR (rDNS)
PTR=$(dig +short -x "$VPS_IP" @8.8.8.8 | sed 's/\.$//')
if [ "$PTR" = "$MAIL_HOST" ]; then
  ok "PTR ($VPS_IP -> $PTR)"
else
  fail "PTR mismatch: expected $MAIL_HOST, got '${PTR:-EMPTY}'"
fi

# 2. A records (FCrDNS)
A_MAIL=$(dig +short A "$MAIL_HOST" @8.8.8.8 | head -n 1)
A_ROOT=$(dig +short A "$DOMAIN" @8.8.8.8 | head -n 1)
[ "$A_MAIL" = "$VPS_IP" ] && ok "A ($MAIL_HOST -> $A_MAIL)" || fail "A ($MAIL_HOST) expected $VPS_IP, got '${A_MAIL:-EMPTY}'"
[ -n "$A_ROOT" ] && ok "A ($DOMAIN -> $A_ROOT)" || warn "No root A record on $DOMAIN"

# 3. MX record
MX=$(dig +short MX "$DOMAIN" @8.8.8.8 | tr '\n' ' ')
[ -n "$MX" ] && ok "MX ($DOMAIN -> $MX)" || fail "Missing MX record on $DOMAIN"

# 4. Root SPF & HELO SPF
SPF_ROOT=$(dig +short TXT "$DOMAIN" @8.8.8.8 | grep -i "v=spf1" || true)
SPF_HELO=$(dig +short TXT "$MAIL_HOST" @8.8.8.8 | grep -i "v=spf1" || true)
if echo "$SPF_ROOT" | grep -q "ip4:$VPS_IP"; then
  ok "Root SPF ($DOMAIN): $SPF_ROOT"
else
  fail "Root SPF missing ip4:$VPS_IP on $DOMAIN (got: ${SPF_ROOT:-EMPTY})"
fi
if echo "$SPF_HELO" | grep -q "ip4:$VPS_IP"; then
  ok "HELO SPF ($MAIL_HOST): $SPF_HELO"
else
  warn "HELO SPF missing on $MAIL_HOST — add TXT: v=spf1 ip4:$VPS_IP -all"
fi

# 5. DKIM
DKIM=$(dig +short TXT "${SELECTOR}._domainkey.${DOMAIN}" @8.8.8.8 | grep -i "v=DKIM1" || true)
[ -n "$DKIM" ] && ok "DKIM (${SELECTOR}._domainkey.${DOMAIN}) published" || fail "Missing DKIM TXT at ${SELECTOR}._domainkey.${DOMAIN}"

# 6. DMARC
DMARC=$(dig +short TXT "_dmarc.${DOMAIN}" @8.8.8.8 | grep -i "v=DMARC1" || true)
if [ -z "$DMARC" ]; then
  fail "Missing DMARC TXT at _dmarc.${DOMAIN}"
elif echo "$DMARC" | grep -qi "p=none"; then
  warn "DMARC is p=none (consider p=quarantine once auth passes): $DMARC"
else
  ok "DMARC enforced: $DMARC"
fi

# 7. HTTPS Website check
HTTP_CODE=$(curl -s -o /dev/null -w "%{http_code}" --max-time 8 "https://${DOMAIN}/" || echo "000")
if [ "$HTTP_CODE" = "200" ]; then
  ok "HTTPS website https://${DOMAIN}/ -> HTTP $HTTP_CODE"
else
  warn "HTTPS website https://${DOMAIN}/ -> HTTP $HTTP_CODE (expected 200)"
fi

# 8. STARTTLS certificate check on port 25
TLS_INFO=$(echo | openssl s_client -starttls smtp -connect "${MAIL_HOST}:25" -servername "$MAIL_HOST" 2>/dev/null | grep -E "subject=|issuer=" | tr '\n' ' ' || true)
if echo "$TLS_INFO" | grep -qi "snakeoil"; then
  fail "Port 25 STARTTLS is serving self-signed snakeoil cert: $TLS_INFO"
elif echo "$TLS_INFO" | grep -qi "CN=${MAIL_HOST}"; then
  ok "Port 25 STARTTLS cert matches $MAIL_HOST ($TLS_INFO)"
else
  warn "Could not verify port 25 STARTTLS cert (outbound port 25 may be blocked locally): ${TLS_INFO:-no response}"
fi

# 9. Major IP RBLs (non-Spamhaus public-resolver-safe checks)
REV=$(echo "$VPS_IP" | awk -F. '{print $4"."$3"."$2"."$1}')
LISTED=0
for bl in b.barracudacentral.org bl.spamcop.net dnsbl-1.uceprotect.net dnsbl-2.uceprotect.net dnsbl-3.uceprotect.net psbl.surriel.com bl.mailspike.net cbl.abuseat.org; do
  res=$(dig +short "${REV}.${bl}" @8.8.8.8)
  if [ -n "$res" ] && ! echo "$res" | grep -q "^127\.255\."; then
    warn "IP listed on $bl ($res)"
    LISTED=$((LISTED+1))
  fi
done
[ "$LISTED" -eq 0 ] && ok "Clean on checked IP RBLs (Barracuda, SpamCop, UCEPROTECT L1-L3, PSBL, Mailspike, CBL)"

echo "=== Summary: $PASS passed, $WARN warnings, $FAIL failed ==="
[ "$FAIL" -eq 0 ]
