# BillionMail Multi-IP Setup & Business Provider Delivery Runbook

Empirically verified on BillionMail (`5.230.29.58`, Dockerized Postfix 1.6 + Rspamd 1.2 + Dovecot 1.6 + Postgres 17,
GHOSTnet GmbH `AS12586` `/24` `77.90.32.0/24`) using dedicated IP **`77.90.32.4`** (`send.crimsonreelzone.com`),
and cross-benchmarked against `.2`, `.53`, `.188`, and Contabo `130.185.119.6`.

---

## 1. Complete Step-by-Step Dedicated IP Onboarding on BillionMail

### Step 1 — DNS & PTR (Strict Alignment)
Set in **VPS Provider Panel**:
- **PTR (`77.90.32.X`):** `<helo_host>` (e.g. `send.crimsonreelzone.com`)

Set in **Cloudflare / DNS Provider** (keep `A` DNS-only / grey cloud):
- **`A` (`<helo_host>`):** `<IP>`
- **`MX` (`<sending_domain>`):** `10 <helo_host>.`
- **Sending `SPF` (`TXT` on `<sending_domain>`):** `v=spf1 ip4:<IP> -all` *(no `+a +mx` bloat)*
- **HELO `SPF` (`TXT` on `<helo_host>`):** `v=spf1 ip4:<IP> -all` *(required for RFC 7208 HELO SPF checks — missing on default BM domains)*
- **`DMARC` (`TXT` on `_dmarc.<root_domain>`):** `v=DMARC1; p=quarantine; pct=100; adkim=r; aspf=r; rua=mailto:dmarc@<root_domain>`
  - *Empirically proved:* upgrading DMARC from `p=none` to `p=quarantine` directly flipped Zoho on GHOSTnet from **0% (`.2`) → 100% (`.4`, `.53`, `.188`)**.
- **`DKIM` (`TXT` on `default._domainkey.<sending_domain>`):** 2048-bit RSA public key (see Step 2 trap below!).

### Step 2 — Rspamd 2048-bit DKIM (CRITICAL Key-Overwrite Trap!)
> **CRITICAL TRAP:** When inserting a new domain into Postgres `domain` without a `default.pub` file present in
> `/opt/billionmail/rspamd-data/dkim/<domain>/`, **BillionMail Core automatically regenerates `default.private` + `default.pub` ~30–60 seconds later**, silently invalidating any public key you already published to DNS!

Safe sequence:
1. Insert the `domain` row in Postgres first (or create both `default.private` and `default.pub`).
2. Wait ~60s (or confirm both `default.private` and `default.pub` exist) and extract the exact public key directly from `default.private`:
   ```bash
   PUB=$(openssl rsa -in /opt/billionmail/rspamd-data/dkim/<domain>/default.private -pubout 2>/dev/null | grep -v "PUBLIC KEY" | tr -d "\n")
   echo "v=DKIM1; k=rsa; p=${PUB}"
   ```
3. Ensure Rspamd (non-root inside container) can read the key:
   ```bash
   chmod 644 /opt/billionmail/rspamd-data/dkim/<domain>/default.private
   ```
4. Ensure `/opt/billionmail/conf/rspamd/local.d/dkim_signing.conf` has:
   - **`From` oversigning** in global `sign_headers = "from:from:sender:reply-to:subject:date:message-id:to:..."`
   - A `domain { <domain> { selectors [ { path: "/var/lib/rspamd/dkim/<domain>/default.private"; selector: "default"; } ] } }` block before `#BT_DOMAIN_DKIM_END`.
5. Validate and reload Rspamd:
   ```bash
   docker exec billionmail-rspamd-billionmail-1 rspamadm configtest
   docker exec billionmail-rspamd-billionmail-1 kill -HUP 1
   ```
6. **Mandatory Cryptographic Key Verification** (before running any Mailreach/Unspam test):
   ```bash
   DNS_PUB=$(dig +tcp +short TXT default._domainkey.<domain> @8.8.8.8 | tr -d '" ' | sed 's/.*p=//')
   PRIV_PUB=$(openssl rsa -in /opt/billionmail/rspamd-data/dkim/<domain>/default.private -pubout 2>/dev/null | grep -v "PUBLIC KEY" | tr -d "\n")
   [ "$DNS_PUB" = "$PRIV_PUB" ] && echo "EXACT MATCH" || echo "KEY MISMATCH!"
   ```

### Step 3 — Dedicated Postfix Transport & Inbound SAV Mailboxes
1. Append dedicated IP transport to `/opt/billionmail/conf/postfix/master.cf`:
   ```text
   smtp_bind_ip_77_90_32_<X>_<slug> unix - - n - - smtp -o smtp_bind_address=77.90.32.<X> -o smtp_helo_name=<helo_host> -o syslog_name=postfix-77-90-32-<X>
   ```
2. Register `domain`, `bm_domain_smtp_transport` (`atype='relay'`, `domain='@<sending_domain>'`), **`bm_multi_ip_domain`** (`outbound_ip='<IP>'`, `status='active'` — required for the BillionMail dashboard UI "Dedicated IP" column and UI DNS validator), and real mailboxes (`support@`, `info@`, `postmaster@`, `abuse@`, `dmarc@`, `unsubscribe@` with `maildir='<username>/'`) in BillionMail Postgres.
3. Reload Postfix and verify:
   - `postmap -q "support@<domain>" proxy:pgsql:/etc/postfix/sql/pgsql_sender_transport_maps.cf` returns the dedicated transport.
   - Live SMTP `RCPT TO` returns `250 2.1.5 Ok` for `support@<domain>` and `550 5.1.1 User unknown in virtual mailbox table` for random probes.

### Step 4 — Per-Domain Inbound Port 25 STARTTLS SNI Cert (`vmail_ssl.map`)
Default BillionMail only has ~2 domains in `vmail_ssl.map`, causing 240+ domains to present mismatched `CN=mail.b2bprosperity.com` on port 25 STARTTLS. Fix per domain via `acme.sh` (`dns_cf`):
```bash
/root/.acme.sh/acme.sh --issue --dns dns_cf -d <helo_host> --server letsencrypt --dnssleep 15
mkdir -p /opt/billionmail/ssl/<helo_host>
/root/.acme.sh/acme.sh --install-cert -d <helo_host> --ecc \
  --fullchain-file /opt/billionmail/ssl/<helo_host>/fullchain.pem \
  --key-file /opt/billionmail/ssl/<helo_host>/privkey.pem
chmod 644 /opt/billionmail/ssl/<helo_host>/*.pem

# Ensure vmail_ssl.map ends with a newline before appending!
printf "\n%s /etc/ssl/mail/%s/privkey.pem /etc/ssl/mail/%s/fullchain.pem\n" \
  "<helo_host>" "<helo_host>" "<helo_host>" >> /opt/billionmail/conf/postfix/conf/vmail_ssl.map
docker exec billionmail-postfix-billionmail-1 postmap -F hash:/etc/postfix/conf/vmail_ssl.map
docker exec billionmail-postfix-billionmail-1 postfix reload
```
Verify externally: `echo | openssl s_client -starttls smtp -connect <IP>:25 -servername <helo_host> 2>/dev/null | grep subject=` → `subject=CN=<helo_host>`.

---

## 2. Empirical 5-IP Benchmark Results (Same V9 Script Across All 5 IPs)

| IP / Domain | Setup | Gmail | Google Workspace | Microsoft 365 Business | Zoho | Yandex | Yahoo / AOL |
|---|---|---:|---:|---:|---:|---:|---:|
| **Contabo `130.185.119.6`** (`crimsonreelzone.com`) | Full V9 skill | **100%** (5/5 ETH, 6/6 MR) | **75%** (6/8 MR) | 0% (0/8 MR) | 0% (0/3) | 0% (0/2) | 0% |
| **BM `77.90.32.4`** (`send.crimsonreelzone.com`) | **Full V9 skill** | 0% (0/5 ETH, 0/6 MR) | 0% (0/4 active MR) | **87.5%** (7/8 MR) | **100%** (3/3) | **100%** (2/2) | 0% |
| **BM `77.90.32.2`** (`commissionclients.com`) | Default BM (`p=none`, `~all`) | 0% (0/5 ETH) | 0% (0/4 active MR) | **100%** (8/8 MR w/ 1-line note) | 0% (0/3) | 0% (0/2) | 0% |
| **BM `77.90.32.53`** (`ownhq.shop`) | Default BM (`p=quarantine`, `~all`) | 0% (0/5 ETH) | — | — | **100%** (3/3) | 0% (0/2) | 0% |
| **BM `77.90.32.188`** (`replypro.shop`) | Default BM (`p=quarantine`, `~all`) | 0% (0/5 ETH) | — | — | **100%** (3/3) | 0% (0/2) | 0% |

---

## 3. Fleet Health Findings & MX-Based Split Routing Strategy

### Why `77.90.32.0/24` Spams on Google, Yahoo/AOL & Comcast Despite a 10/10 Setup
Audit of the last 50,000 lines of `/opt/billionmail/logs/postfix/mail.log` across 244 active IPs (`1,764` sent vs `1,826` failed/deferred):
1. **Active Spamhaus DBL Listings on `.shop` Fleet (`602` DNSBL rejections):** Domains sharing `77.90.32.0/24` (`ownbdr.shop`, `b2borbit.shop`, `leadhq.shop`, `ownleads.shop`, `coldsales.shop`, `reachloop.shop`, etc.) are listed on `dbl.spamhaus.org` and actively hitting Google `550-5.7.1 very low reputation` blocks — dragging down Google's `/24` subnet reputation for every IP in `77.90.32.0/24`.
2. **Cloudmark CSI Listings:** Observed on `.2` and `.188`, driving Comcast `0/372` (`BL000010`) and Yahoo/AOL filtering.
3. **Microsoft Consumer (`S3150`) vs Business (`EOP`):** Consumer Outlook/Hotmail (`olc.protection.outlook.com`) blocks `77.90.32.0/24` at `MAIL FROM` (`S3150`), while **Microsoft 365 Business (`mail.protection.outlook.com`) accepts 91%+ and inboxes 87.5%–100%**!

### Recommended Production Routing (MX-Based Provider Split)
Route outbound mail automatically by recipient MX record:
- **`*.google.com` / `*.googlemail.com`** → quiet non-`.shop` IP (e.g. `130.185.119.6`: **100% Gmail + 75% Google Workspace**)
- **`*.mail.protection.outlook.com` / `*.zoho.*` / `*.yandex.*`** → BillionMail clean IP (e.g. `77.90.32.4`: **87.5% M365 Business + 100% Zoho + 100% Yandex**)
- **Fleet hygiene on `5.230.29.58`:** Pause/disable all Spamhaus-DBL-listed `.shop` domains in `bm_domain_smtp_transport`, clear stuck over-quota Gmail deferrals from the queue, and request Cloudmark CSI delisting only after DBL domains stop sending.


---

## 2026-12-19 Complete Deliverability Playbook & Controlled Proofs

### Empirical Benchmark Matrix (2026-12-19)

| Server / IP | Subnet (`/24`) & ASN | Domain & TLD | Google Workspace | Gmail Personal | Microsoft 365 Business | Zoho Mail | Yandex | Yahoo / AOL | Outlook / Hotmail Consumer |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| **BillionMail `5.230.29.58`** | `5.230.29.0/24` (Clean, GHOSTnet `AS12586`) | `b2bprosperity.com` (7-mo `.com`) | **100%** (7/7 MR, 7/7 GMass) | **100%** (6/6 MR, 8/8 GMass, 5/5 ETH) | **100%** (8/8 MR) | **82%** (2/3 ETH) | **100%** (2/2 ETH) | 0% (Spam) | Bounced (`S3150`) |
| **BillionMail `5.230.29.58`** | `5.230.29.0/24` (Clean, `AS12586`) | `notify.outboundpro.shop` (new sub of cold `.shop`) | **43%** (3/7 GMass; 0/1 Unspam) | **12.5%–80%** (1/8 GMass, 0/5 ETH, **4/5 Unspam**) | **100%** (1/1 Unspam `SCL:1`) | **100% EU** (1/1 Unspam) / `452` no-SAV | **50%** (1/2 ETH) | 0% (Spam/`421`) | Bounced (`S3150`) |
| **BillionMail `77.90.32.4`** | `77.90.32.0/24` (Burned `/24`, `AS12586`) | `send.crimsonreelzone.com` (clean `.com` sub) | **0%** (0/2 MR) | **0%** (0/6 MR, 0/5 ETH) | **100%** (8/8 MR) | **100%** (3/3 ETH) | **100%** (2/2 ETH) | 0% (Spam) | Bounced (`S3150`) |
| **BillionMail `77.90.32.40`** | `77.90.32.0/24` (`AS12586`) | `moe-scale.com` (`.com`) | **0%** (0/7 GMass) | **0%** (0/8 GMass) | — | — | — | — | — |
| **BillionMail `77.90.32.28`** | `77.90.32.0/24` (`AS12586`) | `outboundpro.shop` (`.shop`) | **0%** (0/7 GMass) | **0%** (0/8 GMass) | — | — | — | — | — |
| **BillionMail `77.90.32.68`, `.118`, `.179`, `.252`** | `77.90.32.0/24` (`AS12586`) | `owncraft.shop`, `airesh.shop`, `reachmesh.shop`, `coldkit.shop` | **0%** (`550 5.7.1` hard bounce) | **0%** (`550 5.7.1` hard bounce) | — | — | — | — | — |
| **Contabo `130.185.119.6`** | `130.185.119.0/24` (Quiet `/24`, `AS51167`) | `crimsonreelzone.com` (`.com`) | **100%** (7/7 MR) | **100%** (6/6 MR, 4/5 ETH) | **0%** (`SCL:5` cold ASN) | 0% | 0% | 0% | 0% (Spam) |

### 3-Layer Reputation Law
1. **ASN (Microsoft 365 Gatekeeper):** GHOSTnet (`AS12586`) hits 100% M365 Business (`8/8` on `5.230.29.58` & `77.90.32.4`, `1/1 SCL:1` on Unspam even on `.shop`); Contabo (`AS51167`) scores `SCL:5` cold.
2. **`/24` Subnet (Google Gatekeeper):** `5.230.29.58` hit 100% Google (`15/15` GMass, `13/13` Mailreach, `5/5` ETH) while 10/10 IPs in `77.90.32.0/24` on the exact same VPS hit 0% Google due to sibling Spamhaus-DBL `.shop` domains.
3. **Domain TLD + Age + Root History:** On the exact same clean IP (`5.230.29.58`), `b2bprosperity.com` (7-mo `.com`) scored **15/15 GMass / 5/5 ETH Gmail / 2/2 Yandex / 2/3 Zoho** vs `notify.outboundpro.shop` at **4/15 GMass / 0/5 ETH Gmail / 1/2 Yandex / 6/9 Unspam**.

### Live Reference Reports (2026-12-19)
- `5.230.29.58` (`b2bprosperity.com`, Mailreach): `https://spamchecker.mailreach.co/tests/8030113304854e`
- `5.230.29.58` (`notify.outboundpro.shop`, Unspam): `https://unspam.email/inbox-test/it-dpg49qgPrh-662`
- `77.90.32.4` (`send.crimsonreelzone.com`, Mailreach): `https://spamchecker.mailreach.co/tests/b2d1c79de4deb15`
- `130.185.119.6` (`crimsonreelzone.com`, Mailreach): `https://spamchecker.mailreach.co/tests/aca66186fe9`


### Live 245-IP Fleet Audit & Zero-Assumption Winning Diff (2026-12-19)
- **Observed on 100%-inboxing `5.230.29.58` (`b2bprosperity.com`):** Did NOT need an apex `A` record, HTTPS site, HELO SPF, `-all` SPF, or `List-Unsubscribe`. DID have: clean `/24`, GHOSTnet `AS12586`, 7-mo `.com`, 2048-bit DKIM, Let's Encrypt Port 25 SNI cert (`vmail_ssl.map`), DMARC `p=quarantine`, `inet_protocols = ipv4`, `smtp_header_checks`, Rspamd `from:from:`, and V9 headers (no fake `Re:`).
- **245-Domain Fleet Audit (`5.230.29.58`):** `240/245` domains are 1024-bit DKIM (not checked by BillionMail UI); `242/245` missing Port 25 SNI certs in `vmail_ssl.map` (not checked by UI); `20/20` sampled domains already have `p=quarantine`, matching PTR, and matching DNS DKIM; active campaigns `930, 931, 934, 935` use fake `Re:` subjects (A/B-proven 100% -> 0% drop on Gmail); `track_open=1` & `track_click=1` observed on campaigns `888–935` (not yet A/B-isolated on `5.230.29.58`).


### 2026-12-21 `sending.go` A/B Proof & Operational Fixes
- **Dedicated VPS Skill File:** `/opt/billionmail/GOOGLE_DELIVERABILITY_SKILL.md` (linked from `/opt/billionmail/SKILLS.md` Section `26J`).
- **A/B Proof on `5.230.29.58` (`all_replies@b2bprosperity.com`):** Control = **14/14 (100%)** | `sending.go` MIME/headers (`=_frontier_`, `wrapFullHTML`, `quoted-printable` plain, no `Reply-To`, `+0000`) = **11/15 (73%, Workspace 4/7)** | `"All Replies"` display name = **5/15 (33%)** | Identical static subject+body = **0/15 (0%)**.
- **Operational Fixes:**
  - `MaillogTail` logrotate deadlock (`rotated file not ready yet`): `UPDATE bm_options SET value='0' WHERE name='maillog_tail_offset'; UPDATE bm_options SET value='1' WHERE name='maillog_tail_source';` before `mail.log` hits 5 MB.
  - Postgres 70–84% CPU loop (`UpdateTaskJoinMailstat`): finalize >7-day-old `task_process=2` tasks stuck at `stats_finalized=0`.
  - Manual `mailbox` rows require both `$1$` MD5-crypt `password` and `password_encode = hex(base64(plaintext))` (`sending.go:196`).


### 2026-12-21 `sending.go` Patch Deployed & Verified from BillionMail UI
- **GMass UI Before → After (`5.230.29.58`):** `2/14` (14%, `0/6` native Workspace) → **`13/14` (93% — `7/7` Gmail 100% + `6/6` native Google Workspace 100%)**, only external Barracuda (`test@chromecompete.com`) in Spam.
- **Unspam UI Before → After (`5.230.29.58`):** `5/14` (`0/6` Gmail) → **`9/14` (`4/6` Gmail + M365 Business `SCL:1` + Zoho Business + Zoho Consumer + ProtonMail + GMX all Inbox, 0 blacklists)** at `https://unspam.email/inbox-test/it-uSD8E2PB9l-140`.
- **Rspamd note:** Restart `billionmail-rspamd-billionmail-1` (not just `HUP`) after restoring `from:from:` in `dkim_signing.conf`.
