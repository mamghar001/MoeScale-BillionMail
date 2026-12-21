# Empirical Experiment Evidence (A/B Matrix)

All experiments were executed live on a single self-hosted Contabo VPS (`130.185.119.6`, `AS51167`, Ubuntu,
Postfix 3.8.6 + OpenDKIM 2.11.0) across two domains (`mail.commissionclientsgo.com` and `crimsonreelzone.com`)
and four independent inbox-placement platforms (GMass, Unspam, EmailToolHub, Mailreach).

---

## Phase A: Initial Infrastructure Fixes (`mail.commissionclientsgo.com` on GMass & Mailreach)

| Change Applied | Observed Effect |
|---|---|
| Default setup (IPv6 enabled, Contabo default HELO/PTR `vmi*.contaboserver.net`, `relaxed/simple` DKIM, bare From) | **0 / 15 Inbox (100% Spam)** on GMass |
| `smtp_address_preference = ipv4` + `smtp_helo_name` + Contabo PTR update (4-way FCrDNS) + OpenDKIM `Canonicalization relaxed/relaxed` + brand display name + transactional plain text | Jumped to **12 / 15 Primary Inbox** on GMass (including 10-year-old Gmail, personal Gmail, and Barracuda-filtered Google Workspace) |
| Mailreach Round 1: tracking code (`mlrch-...`) in **Subject** | **1.8 / 10** — only 5 / 28 Inbox (Google flagged hash string in Subject) |
| Mailreach Round 2: moved `mlrch-...` to **body footer only** | Google jumped to **8 / 14 Inbox** (5/8 Workspace, 3/6 Gmail); Microsoft remained 0/14 |

---

## Phase B: New Domain Audit & Controlled Isolation (`crimsonreelzone.com`)

### Baseline on Unspam (`it-Xoedi7eHth-382`)
Sent right after fixing inbound MX (`454` → `250`/`550`), Let's Encrypt TLS on port 25, and HTTPS 200 site,
but **before** fixing `-0000` Date TZ, 8-header OpenDKIM signing, brand-aligned sender, `Reply-To`, and DNS `-all`/`p=quarantine`:
- **Google Workspace:** Spam
- **Gmail:** Spam
- **Microsoft 365:** Spam (`compauth=pass reason=100`, `IPV:NLI`, `BCL:0`, `SCL:5`)
- **Outlook / Yahoo / AOL:** Spam
- **ProtonMail:** Inbox (`X-Pm-Spamscore: 0`) | **GMX:** Inbox
- **Zoho:** Deferred (`452 4.7.1`) due to two rapid sends in 9 minutes

### Controlled A/B Matrix on EmailToolHub (`https://inbox-checker.emailtoolhub.com/`)
*(Note: `pepapihsyd@gmail.com` was permanently out of Google storage quota and skipped from V6 onward.)*

| Exp | Sender | Headers / Server Change | Content | Gmail | Yahoo | Zoho | Yandex | AOL |
|---|---|---|---|---:|---:|---:|---:|---:|
| **V1** | `Allison Morris <allison.morris@>` | Plain `7bit`, `+0100` Date, 8-header DKIM, no `Reply-To`, `smtp_header_checks` ON | Casual 1-to-1 (identical subject) | **0 / 5** | 0 / 2 | **1 / 3** | 0 / 2 | 0 / 2 |
| **V3** | `Crimson Reel Support <support@>` | Plain `base64` (`MIMEText`), `Reply-To`, 8-header DKIM, `+0100` Date | Transactional (`Workspace update #...`, unique subject) | **5 / 5 (100%)** | 0 / 2 | 0 / 3 | 0 / 1 | 0 / 2 |
| **V5** | `Crimson Reel Team <support@>` | `multipart/alt` (`7bit`/`qp`, NO `base64`), `Reply-To` | Transactional (`Workspace update #...`, unique subject) | **5 / 5 (100%)** | 0 / 2 | 0 / 3 | 0 / 2 | 0 / 2 |
| **V6** | `Crimson Reel Ops <support@>` | Identical to V5, **`smtp_header_checks` OFF** (keeps `Received:`) | Transactional (`Workspace update #...`, unique subject) | **5 / 5 (100%)** | 0 / 2 | 0 / 3 | 0 / 2 | 0 / 2 |
| **V7** | `Daniel Brooks <hello@>` | Plain `7bit`, no `Reply-To`, `smtp_header_checks` OFF | Fake reply (`Re:` without `In-Reply-To`) | **0 / 5** | 0 / 2 | 0 / 3 | 0 / 2 | 0 / 2 |
| **V8** | `Crimson Reel Digest <info@>` | `multipart/alt`, `Reply-To`, **RFC 8058 `List-Unsubscribe` + One-Click** | Studio schedule (`Issue ...`, unique subject) | **5 / 5 (100%)** | 0 / 2 | 0 / 3 | 0 / 2 | 0 / 2 |
| **V9** | `Crimson Reel Status <support@>` | Post-DNS hardening (**HELO SPF `-all`, Root SPF `-all`, DMARC `p=quarantine`**) | Transactional (`Workspace update #...`, unique subject) | **5 / 5 (100%)** | 0 / 2 | 0 / 3 | 0 / 2 | 0 / 2 |

### Final Business-Provider Benchmark on Mailreach (`mlrch-18968998489e692`)
Using the winning **V9** configuration (`Crimson Reel Support <support@crimsonreelzone.com>`, `multipart/alternative`
`7bit`/`quoted-printable`, `Reply-To`, `+0100` Date, 8-header OpenDKIM + `OversignHeaders From`, HELO SPF `-all`,
Root SPF `-all`, DMARC `p=quarantine`, tracking code in body footer only):

- **Overall Score:** **4.3 / 10** (up from **1.8 / 10** previously)
- **Gmail (Personal w/ smart features):** **6 / 6 (100% Inbox)**
- **Google Workspace (Business):** **6 / 8 (75% Inbox)** — including 3/4 Google Workspace *with smart features*
- **All Google Combined:** **12 / 14 (86% Inbox)**
- **Content Analysis:** 11 / 11 Passed
- **Setup Analysis:** SPF ✅ DKIM ✅ DMARC ✅ rDNS ✅ MX ✅ Domain Blacklist Clean ✅ Domain Age 6 months ✅ — flagged **1 IP blacklist** (verified via `verify_deliverability.sh` as **`dnsbl-3.uceprotect.net`**, UCEPROTECT Level 3 listing Contabo's entire `AS51167` ASN)
- **Microsoft Office 365 Business (0/8) & Hotmail/Outlook (0/6):** 0 / 14 Inbox

---

## Key Scientific Takeaways

1. **What provably flips Gmail & Google Workspace:**
   - 4-way FCrDNS + IPv4-only Postfix + `relaxed/relaxed` 8-header DKIM + valid inbound MX (`250`/`550`) + trusted Let's Encrypt TLS + HTTPS 200 domain site + enforced SPF/DMARC
   - Brand-aligned `From` display name + role address (`support@`/`info@`) + explicit DKIM-signed `Reply-To` + valid local timezone `Date` (`+0100`, never `-0000`) + unique subject per recipient + tracking code in footer only
2. **What provably hurts Gmail immediately:**
   - Fake `Re:` subjects without `In-Reply-To`/`References` (dropped 100% → 0%)
   - Identical broadcast subjects across recipients
   - Tracking hashes (`mlrch-...`, `it-...`) in the Subject line
   - `-0000` unknown timezone in `Date:`
   - Unaligned IPv6 delivery or `relaxed/simple` DKIM
3. **What had zero effect once core headers were right:**
   - `smtp_header_checks` stripping `Received:` headers (5/5 Gmail both ON and OFF)
   - Plain text vs clean minimal `multipart/alternative` (both 5/5 Gmail; prefer `multipart/alternative` with `7bit`/`quoted-printable` to avoid `base64` plain-text penalties)
4. **What Postfix/headers alone cannot overcome:**
   - Microsoft 365 (`SCL:5` with `compauth=pass reason=100`, `IPV:NLI`, `BCL:0`), Yahoo, AOL, Zoho, and Yandex enforce IP/ASN reputation + warmup history on budget VPS ranges (e.g. Contabo `AS51167`). Unlocking those providers requires either 2–4 weeks of real engagement warmup + Microsoft SNDS/JMRP or relaying through a clean Tier-1 IP/SMTP provider (Amazon SES, Postmark, SMTP2GO, Mailgun, or native Workspace/M365 mailboxes).


---

## 2026-12-21 BillionMail `sending.go` & Display-Name / Personalization A/B Suite (`5.230.29.58`)

All 4 runs sent minutes apart from the exact same IP (`5.230.29.58`), exact same sender (`all_replies@b2bprosperity.com`), and exact same Postfix + Rspamd to all 15 GMass seeds:

| Variant | Single Variable Changed vs. Control | Gmail (8) | Workspace (7) | **Total Inbox** | Delta |
|---|---|---:|---:|---:|---|
| **Control (`B2B Prosperity Control`)** | Brand `From`, Python MIME (`7bit` + `Reply-To` + `+0100`), unique `#ref` subject + personalized `To:` / body | **7/7** *(1 not polling)* | **7/7** | **100% (14/14)** | Baseline |
| **Test A (`B2B TestA MimeFP`)** | Switched **only** to `sending.go` wire format (`boundary="=_frontier_<nano>"`, `wrapFullHTML`, `quoted-printable` plain, no `Reply-To`, `+0000`) | **7/8** | **4/7** | **73% (11/15)** | **-27%** (Workspace `7/7 → 4/7`) |
| **Test C (`All Replies`, `#C...`)** | Changed **only** `From` display name to `All Replies` | **3/8** | **2/7** | **33% (5/15)** | **-67%** |
| **Test B (`B2B TestB Identical`)** | Changed **only** to identical static Subject (`Account update: verification complete`) + static `#48291` body + bare `To:` | **0/8** | **0/7** | **0% (0/15)** | **-100% killer** |

**Key Takeaways:**
- Identical static non-personalized subject+body blasted across seeds dropped a 100%-inboxing IP straight to **0/15 (100% Spam)**.
- Generic/catchall display name `"All Replies"` dropped placement **100% → 33%**.
- BillionMail `sending.go`'s shared MIME fingerprint (`=_frontier_<nano>` + `wrapFullHTML` + `quoted-printable` plain + missing `Reply-To`) cost **-27% overall / Workspace `7/7 → 4/7`**.


---

## 2026-12-21 Patched `sending.go` Live UI Verification (`5.230.29.58`, `all_replies@b2bprosperity.com`)

After deploying the 4-part `sending.go` patch (random `===============<18-hex>==` boundary, auto `Reply-To:`, `7bit` ASCII plain text, clean minimal HTML) + `docker restart billionmail-rspamd-billionmail-1` (`from:from:` active) + 14-name spintax Template #353:

- **GMass (15 Google seeds, direct from BillionMail UI):**
  - Before (`All Replies`, static copy, old `sending.go`): **2/14 Inbox (14%)** — 2/7 Gmail, **0/6 native Workspace**
  - After: **13/14 Inbox (93%)** — **7/7 Gmail (100%)**, **6/6 native Google Workspace (100%)**, 0/1 Barracuda (`test@chromecompete.com`)
- **Unspam (15 multi-ESP seeds, direct from BillionMail UI):**
  - Run 1 (`it-NMGwFWYld9-787`, pre-patch): **5/14 reported Inbox (36%)** — 0/6 Gmail, 0/1 Workspace
  - Run 2 (`it-uSD8E2PB9l-140`, patched `sending.go`, `it-` in Subject, single `from:`): **9/14 reported Inbox (64%)** — 4/6 Gmail, 0/1 Workspace
  - Run 3 (`it-uA3xvzLpCM-126`, patched `sending.go` + `from:from:` + `it-` in body footer): **11/14 reported Inbox (79% — 100% B2B!)** — **Google Workspace Inbox**, **Microsoft 365 Business Inbox (`SCL: 1`, `compauth=pass reason=100`)**, **Zoho Business Inbox**, **Zoho Consumer Inbox**, **5/6 Gmail Inbox**, **ProtonMail Inbox**, **GMX Inbox**, 0 blacklists.
