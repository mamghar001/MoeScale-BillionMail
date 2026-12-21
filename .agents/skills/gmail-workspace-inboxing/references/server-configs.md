# Server & DNS Reference Configurations

Replace `<DOMAIN>` (e.g. `crimsonreelzone.com`), `<MAIL_HOST>` (e.g. `mail.crimsonreelzone.com`),
`<VPS_IP>` (e.g. `130.185.119.6`), and `<SELECTOR>` (e.g. `default`) with your values.

---

## 1. DNS Records (Cloudflare / DNS Provider + VPS Panel)

| Location | Type | Name | Content |
|---|---|---|---|
| VPS Provider Panel | `PTR` | `<VPS_IP>` | `<MAIL_HOST>` |
| DNS Provider | `A` | `@` | `<VPS_IP>` |
| DNS Provider | `A` | `mail` | `<VPS_IP>` |
| DNS Provider | `MX` | `@` | `10 <MAIL_HOST>.` |
| DNS Provider | `TXT` | `@` | `v=spf1 ip4:<VPS_IP> -all` |
| DNS Provider | `TXT` | `mail` | `v=spf1 ip4:<VPS_IP> -all` |
| DNS Provider | `TXT` | `<SELECTOR>._domainkey` | `v=DKIM1; h=sha256; k=rsa; p=<2048-BIT-PUBKEY>` |
| DNS Provider | `TXT` | `_dmarc` | `v=DMARC1; p=quarantine; pct=100; adkim=r; aspf=r; rua=mailto:dmarc@<DOMAIN>` |

> Confirm there is **no `AAAA` record** on `@` or `mail` unless Postfix explicitly uses IPv6 and SPF includes `ip6:`.

---

## 2. Postfix Configuration (`/etc/postfix/main.cf`)

Apply via `postconf -e`:

```bash
postconf -e "myhostname = <MAIL_HOST>"
postconf -e "myorigin = <DOMAIN>"
postconf -e "smtp_helo_name = <MAIL_HOST>"
postconf -e "mydestination = \$myhostname, localhost.localdomain, localhost"

# Mandatory IPv4-only to prevent IPv6 SPF failures on Google
postconf -e "inet_protocols = ipv4"
postconf -e "smtp_address_preference = ipv4"

# Inbound Sender Address Verification (250 OK for real addresses, 550 5.1.1 for random probes)
postconf -e "virtual_alias_domains = <DOMAIN>"
postconf -e "virtual_alias_maps = hash:/etc/postfix/virtual"

# Outbound TLS (achieves TLS 1.3 to Google/Workspace)
postconf -e "smtp_tls_security_level = may"
postconf -e "smtp_tls_protocols = >=TLSv1.2"
postconf -e "smtp_tls_ciphers = medium"
postconf -e "smtp_tls_CApath = /etc/ssl/certs"
postconf -e "smtp_tls_loglevel = 1"

# Inbound TLS (use Let's Encrypt cert, NEVER ssl-cert-snakeoil.pem)
postconf -e "smtpd_tls_security_level = may"
postconf -e "smtpd_tls_protocols = >=TLSv1.2"
postconf -e "smtpd_tls_ciphers = medium"
postconf -e "smtpd_tls_loglevel = 1"
postconf -e "smtpd_tls_cert_file = /etc/postfix/tls/<MAIL_HOST>.crt"
postconf -e "smtpd_tls_key_file = /etc/postfix/tls/<MAIL_HOST>.key"

# OpenDKIM Milter
postconf -e "smtpd_milters = inet:localhost:8891"
postconf -e "non_smtpd_milters = inet:localhost:8891"
postconf -e "milter_default_action = accept"
postconf -e "milter_protocol = 6"

systemctl reload postfix
```

### `/etc/postfix/virtual` (CRITICAL: target MUST be `root@localhost`, never bare `root`)

```text
support@<DOMAIN>      root@localhost
info@<DOMAIN>         root@localhost
hello@<DOMAIN>        root@localhost
contact@<DOMAIN>      root@localhost
postmaster@<DOMAIN>   root@localhost
abuse@<DOMAIN>        root@localhost
dmarc@<DOMAIN>        root@localhost
unsubscribe@<DOMAIN>  root@localhost
```

Compile and reload:
```bash
postmap /etc/postfix/virtual
systemctl reload postfix
```

Test inbound verification live (valid must return `250 2.1.5 Ok`, random must return `550 5.1.1`):
```bash
python3 - << 'PY'
import smtplib
s = smtplib.SMTP("127.0.0.1", 25, timeout=10)
s.ehlo("verify.example.com")
s.mail("verify@example.com")
print("Valid:", s.rcpt("support@<DOMAIN>"))
print("Random:", s.rcpt("nonexistent-probe-999@<DOMAIN>"))
s.quit()
PY
```

---

## 3. OpenDKIM Configuration (`/etc/opendkim.conf`)

```ini
Syslog                  yes
SyslogSuccess           yes
LogWhy                  yes
UMask                   002
Mode                    sv
Canonicalization        relaxed/relaxed
Domain                  <DOMAIN>
Selector                <SELECTOR>
KeyFile                 /etc/opendkim/keys/<DOMAIN>/<SELECTOR>.private
Socket                  inet:8891@localhost
PidFile                 /var/run/opendkim/opendkim.pid
UserID                  opendkim:opendkim
TrustAnchorFile         /usr/share/dns/root.key
InternalHosts           /etc/opendkim/TrustedHosts
SignHeaders             From,To,Subject,Date,Message-ID,Reply-To,MIME-Version,Content-Type
OversignHeaders         From
```

### `/etc/opendkim/TrustedHosts`

```text
127.0.0.1
localhost
::1
<DOMAIN>
<MAIL_HOST>
```

Restart and confirm:
```bash
systemctl restart opendkim
systemctl is-active opendkim
```

---

## 4. Caddy HTTPS Site + Let's Encrypt Cert Sync for Postfix

Append to `/etc/caddy/Caddyfile` so `<DOMAIN>` serves `HTTP/2 200 OK` and Caddy manages Let's Encrypt
certificates for `<MAIL_HOST>`:

```caddyfile
<DOMAIN> {
	header Content-Type "text/html; charset=utf-8"
	respond "<!DOCTYPE html><html lang=\"en\"><head><meta charset=\"utf-8\"><title>Brand Name</title></head><body style=\"font-family:system-ui,sans-serif;max-width:640px;margin:4rem auto;padding:0 1rem;color:#222\"><h1>Brand Name</h1><p>Digital communications.</p><p>Contact: <a href=\"mailto:support@<DOMAIN>\">support@<DOMAIN></a></p></body></html>" 200
}

<MAIL_HOST> {
	header Content-Type "text/plain; charset=utf-8"
	respond "<MAIL_HOST>" 200
}
```

Reload Caddy and sync the issued certificate into Postfix (add a monthly cron/systemd timer to re-copy on renewal):

```bash
caddy validate --config /etc/caddy/Caddyfile
systemctl reload caddy
sleep 5

CERT=$(find /var/lib/caddy/.local/share/caddy/certificates -name "<MAIL_HOST>.crt" | head -n 1)
KEY=$(find /var/lib/caddy/.local/share/caddy/certificates -name "<MAIL_HOST>.key" | head -n 1)
mkdir -p /etc/postfix/tls
cp "$CERT" /etc/postfix/tls/<MAIL_HOST>.crt
cp "$KEY" /etc/postfix/tls/<MAIL_HOST>.key
chown root:postfix /etc/postfix/tls/<MAIL_HOST>.*
chmod 644 /etc/postfix/tls/<MAIL_HOST>.crt
chmod 640 /etc/postfix/tls/<MAIL_HOST>.key
systemctl reload postfix
```

---

## 5. Useful Server Inspection Commands

```bash
# Inspect active non-default Postfix settings
postconf -n

# Verify outbound DKIM signing confirmation in logs
journalctl -u opendkim -n 20 --no-pager

# Verify delivery statuses (sent / deferred / bounced)
journalctl -u postfix* -n 60 --no-pager | grep -E "status=|reject"

# Check mail queue and purge stuck dead-mailbox retries
postqueue -p
# postsuper -d <QUEUE_ID>
```
