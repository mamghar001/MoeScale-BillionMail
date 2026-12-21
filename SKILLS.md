# BillionMail Noez GRE Tunnel - Complete AI Agent Knowledge Base

> **⚠️ CRITICAL: READ THIS ENTIRE FILE BEFORE MODIFYING ANYTHING**
> 
> This document contains ALL knowledge gained from 20+ hours of debugging the Noez GRE tunnel integration. Missing any section will likely cause you to repeat our mistakes.

---

## 📋 TABLE OF CONTENTS

1. [Project Overview](#1-project-overview)
2. [Complete Architecture](#2-complete-architecture)
3. [All Project Files](#3-all-project-files)
4. [Configuration Deep Dive](#4-configuration-deep-dive)
5. [Complete Setup Process](#5-complete-setup-process)
6. [ALL Bugs & Solutions (Chronological)](#6-all-bugs--solutions-chronological)
7. [Mailbox Creation Tool](#7-mailbox-creation-tool)
8. [Troubleshooting Decision Trees](#8-troubleshooting-decision-trees)
9. [Emergency Recovery Procedures](#9-emergency-recovery-procedures)
10. [Testing & Verification](#10-testing--verification)
11. [Integration Points](#11-integration-points)
12. [Command Reference](#12-command-reference)
13. [Common Pitfalls](#13-common-pitfalls)
14. [Noez Blacklist Fix Deep Dive](./NOEZ_BLACKLIST_FIX.md)
15. [Dynamic Sending & Jitter Plan](./DYNAMIC_SENDING_PLAN.md)
16. [How to Rebuild & Redeploy Backend Code](#16-how-to-rebuild--redeploy-backend-code)
17. [How to Create & Schedule Outbound Campaigns](#17-how-to-create--schedule-outbound-campaigns)
18. [Deliverability Protection & Dynamic Limits](#18-deliverability-protection--dynamic-limits)
19. [Advanced Template Syntax & Spintax Mandates](#19-advanced-template-syntax--spintax-mandates)
20. [Telegram Bot Daemon & Daily Cron Audits](#20-telegram-bot-daemon--daily-cron-audits)
21. [Mailbox Migration & Rebuild Procedures](#21-mailbox-migration--rebuild-procedures)
22. [Automated Deliverability & Authentication Testing (aboutmy.email)](#22-automated-deliverability--authentication-testing-aboutmyemail)

---

## 1. PROJECT OVERVIEW

### What This Project Does

Integrates **Noez GRE tunnel service** with **BillionMail** to allow sending emails from dedicated Noez IPs through a GRE tunnel.

### Why GRE Tunnel?

- Noez provides clean IP addresses for email sending
- GRE tunnel routes traffic through Noez network
- Container binds to Noez IPs for source IP control
- Postfix uses specific IPs per domain

### Components Involved

1. **Host VPS** - Runs Docker, GRE tunnel, iptables rules
2. **GRE Tunnel** - Connects to Noez (gre1 interface)
3. **Docker Container** - BillionMail Postfix
4. **Noez Network** - Provides clean IP reputation
5. **Cloudflare** - DNS management (optional)

---

## 2. COMPLETE ARCHITECTURE

### Network Flow (Detailed)

```
OUTBOUND EMAIL FLOW:
====================

1. User sends email via BillionMail UI
   ↓
2. BillionMail core → Postfix container
   (via internal Docker network 172.66.1.x)
   ↓
3. Postfix determines transport based on sender domain
   - Looks up domain in bm_domain_smtp_transport table
   - Finds: @domain.com → smtp_bind_ip_5_230_168_10
   ↓
4. Postfix uses transport with smtp_bind_address
   - Binds to 5.230.168.10 on container lo interface
   ↓
5. Packet leaves container via eth0 (172.66.2.100)
   - Container routing: from 5.230.168.10 → table 100
   - Table 100 default via 172.66.2.1 (Docker bridge)
   ↓
6. Host receives packet on Docker bridge (br-825cda742c28)
   - Host sees source IP: 5.230.168.10
   - iptables SNAT not needed (source is already correct)
   ↓
7. Host routing: from 5.230.168.10 → table 20
   - Table 20: default via 192.168.31.1 dev gre1
   ↓
8. Packet enters GRE tunnel
   - Encapsulated in GRE header
   - Sent to Noez endpoint (5.230.205.35)
   ↓
9. Noez network routes to destination
   - Destination sees source: 5.230.168.10
   ↓
10. Email delivered ✓


REPLY/INBOUND FLOW:
===================

1. Remote server replies to 5.230.168.10
   ↓
2. Noez network receives reply
   ↓
3. GRE tunnel delivers to host
   - Host sees packet for 5.230.168.10
   ↓
4. CRITICAL: Host routing decision
   
   WRONG (causes failure):
   - ip route show table local → local 5.230.168.10 dev gre1
   - Host thinks IP is LOCAL, processes packet itself
   - Packet never reaches container!
   
   CORRECT (what we need):
   - ip route show → 5.230.168.10 dev br-825cda742c28
   - Host forwards packet to Docker bridge
   ↓
5. Docker bridge delivers to container
   - Container receives reply on eth0
   - Routing delivers to application
   ↓
6. Postfix receives reply ✓
```

### Component Relationships

```
┌─────────────────────────────────────────────────────────────────────────┐
│                              HOST VPS                                    │
│                                                                          │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │                     GRE TUNNEL (gre1)                            │   │
│  │  ┌─────────────────────────────────────────────────────────┐   │   │
│  │  │ IPs bound to interface:                                  │   │   │
│  │  │   • 192.168.31.2/30 (tunnel local)                      │   │   │
│  │  │   • 5.230.168.0/32 (Noez IP 1)                          │   │   │
│  │  │   • 5.230.168.1/32 (Noez IP 2)                          │   │   │
│  │  │   • 5.230.168.2/32 (Noez IP 3)                          │   │   │
│  │  │   • 5.230.168.10/32 (Noez IP 4)                         │   │   │
│  │  │   • 5.230.168.11/32 (Noez IP 5)                         │   │   │
│  │  │   • 5.230.168.12/32 (Noez IP 6)                         │   │   │
│  │  └─────────────────────────────────────────────────────────┘   │   │
│  │  Tunnel endpoint: 5.230.205.35                                  │   │
│  └─────────────────────────────────────────────────────────────────┘   │
│                              │                                           │
│                              │ GRE tunnel interface                      │
│                              │                                           │
│  ┌───────────────────────────┼───────────────────────────────────────┐ │
│  │                           │    HOST NETWORKING                     │ │
│  │  ┌──────────────────────┴─────────────────────────────────────┐  │ │
│  │  │ Routing Tables:                                              │  │ │
│  │  │   • Main table: default via VPS gateway                     │  │ │
│  │  │   • Table 20: default via 192.168.31.1 (for Noez IPs)       │  │ │
│  │  │   • ip rule: from 5.230.168.x lookup 20                     │  │ │
│  │  └─────────────────────────────────────────────────────────────┘  │ │
│  │                                                                     │ │
│  │  ┌─────────────────────────────────────────────────────────────┐   │ │
│  │  │ iptables Rules:                                              │   │ │
│  │  │   • FORWARD: ACCEPT for 5.230.168.x (both directions)       │   │ │
│  │  │   • NAT: Not needed for source (already correct)            │   │ │
│  │  └─────────────────────────────────────────────────────────────┘   │ │
│  └───────────────────────────────────────────────────────────────────┘ │
│                              │                                           │
│                              │ Docker bridge                             │
│                              │ (br-825cda742c28)                        │
│                              │                                           │
│  ┌───────────────────────────┴───────────────────────────────────────┐ │
│  │                         DOCKER CONTAINER                           │ │
│  │              (billionmail-postfix-billionmail-1)                   │ │
│  │                                                                    │ │
│  │  ┌──────────────────────────────────────────────────────────────┐ │ │
│  │  │ Container Interfaces:                                         │ │ │
│  │  │   • eth0: 172.66.2.100/24 (Docker network)                   │ │ │
│  │  │   • eth1: 172.66.1.100/24 (BillionMail internal)             │ │ │
│  │  │   • lo: 127.0.0.1 + Noez IPs as aliases                      │ │ │
│  │  │          - 5.230.168.0/32                                     │ │ │
│  │  │          - 5.230.168.1/32                                     │ │ │
│  │  │          - 5.230.168.2/32                                     │ │ │
│  │  │          - 5.230.168.10/32                                    │ │ │
│  │  │          - 5.230.168.11/32                                    │ │ │
│  │  │          - 5.230.168.12/32                                    │ │ │
│  │  └──────────────────────────────────────────────────────────────┘ │ │
│  │                                                                     │ │
│  │  ┌──────────────────────────────────────────────────────────────┐  │ │
│  │  │ Container Routing:                                            │  │ │
│  │  │   • ip rule: from 5.230.168.x lookup 100                     │  │ │
│  │  │   • table 100: default via 172.66.2.1                        │  │ │
│  │  └──────────────────────────────────────────────────────────────┘  │ │
│  │                                                                     │ │
│  │  ┌──────────────────────────────────────────────────────────────┐  │ │
│  │  │ Postfix Configuration:                                        │  │ │
│  │  │   master.cf:                                                 │  │ │
│  │  │     smtp_bind_ip_5_230_168_0 unix - - n - - smtp            │  │ │
│  │  │       -o smtp_bind_address=5.230.168.0                       │  │ │
│  │  │     smtp_bind_ip_5_230_168_1 unix - - n - - smtp            │  │ │
│  │  │       -o smtp_bind_address=5.230.168.1                       │  │ │
│  │  │     ...                                                      │  │ │
│  │  │                                                              │  │ │
│  │  │   Database:                                                  │  │ │
│  │  │     bm_domain_smtp_transport:                                │  │ │
│  │  │       @domain1.com → smtp_bind_ip_5_230_168_0               │  │ │
│  │  │       @domain2.com → smtp_bind_ip_5_230_168_1               │  │ │
│  │  └──────────────────────────────────────────────────────────────┘  │ │
│  └────────────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────────────┘
```

---

## 3. ALL PROJECT FILES

### Core Noez Files (User Focused)

| File | Purpose | Who Edits | Who Runs |
|------|---------|-----------|----------|
| `noez_setup.sh` | **MAIN SCRIPT** - Does everything | Never | Admin (sudo) |
| `noez_setup.env` | **PRIVATE CONFIG** - IPs, tokens | Admin | Sourced by main script |
| `noez_setup.env.example` | Template for noez_setup.env | AI dev | Reference only |
| `NOEZ_SETUP.md` | User documentation | AI dev | Reference only |
| `setup_noez_ips.sh` | Boot helper (auto-generated) | Never | systemd (auto) |
| `SKILLS.md` | This file - AI knowledge base | AI dev | AI agents must read |

### BillionMail Core Files (Integration Points)

| File | Purpose | Modified By |
|------|---------|-------------|
| `conf/postfix/master.cf` | Postfix transports | noez_setup.sh |
| `conf/postfix/main.cf` | Main Postfix config | BillionMail install |
| `docker-compose.yml` | Container orchestration | BillionMail install |
| `.env` | DB credentials | BillionMail install |
| `data/postgresql/` | Database files | Runtime |
| `logs/postfix/mail.log` | Email logs | Runtime |

### Auto-Generated/Runtime Files

| File | Purpose | Created By |
|------|---------|------------|
| `/etc/systemd/system/noez-ips.service` | Boot service | noez_setup.sh |
| `postfix-data/pid/unix.smtp_bind_ip_*` | Transport sockets | Postfix runtime |
| `core-data/session/billion-mail/` | Telegram sessions | BillionMail runtime |

---

## 4. CONFIGURATION DEEP DIVE

### noez_setup.env - All Options Explained

```bash
# =============================================================================
# REQUIRED FIELDS (Must be filled)
# =============================================================================

# NOEZ_IP
# The specific Noez IP you want to use for this domain
# Format: x.x.x.x
# Get from: Noez control panel
# Example: NOEZ_IP="5.230.168.0"
NOEZ_IP=""

# HOST_IP  
# Your VPS public IP address (the one Noez creates GRE tunnel to)
# Format: x.x.x.x
# Get from: curl ifconfig.me or VPS dashboard
# Example: HOST_IP="85.121.241.162"
HOST_IP=""

# NOEZ_GRE_REMOTE
# Noez GRE tunnel endpoint IP
# Format: x.x.x.x
# Get from: Noez control panel (GRE tunnel section)
# Example: NOEZ_GRE_REMOTE="5.230.205.35"
NOEZ_GRE_REMOTE=""

# DOMAIN
# The domain you'll send emails from
# Format: domain.com
# Must: Have DNS managed by you (Cloudflare recommended)
# Example: DOMAIN="mydomain.com"
DOMAIN=""

# ALL_NOEZ_IPS
# ALL Noez IPs you own (space-separated)
# Used by: systemd service for auto-setup on boot
# Format: "ip1 ip2 ip3 ..."
# Example: ALL_NOEZ_IPS="5.230.168.0 5.230.168.1 5.230.168.2"
ALL_NOEZ_IPS=""

# =============================================================================
# OPTIONAL FIELDS (But highly recommended)
# =============================================================================

# CF_API_TOKEN
# Cloudflare API token for automatic DNS
# Permissions needed: Zone:Read, DNS:Edit
# Get from: https://dash.cloudflare.com/profile/api-tokens
# If empty: Manual DNS setup required
CF_API_TOKEN=""

# CF_ZONE_ID
# Cloudflare Zone ID (auto-detected if empty)
# Get from: Cloudflare domain overview page (bottom right)
CF_ZONE_ID=""

# =============================================================================
# ADVANCED FIELDS (Usually auto-detected)
# =============================================================================

# CONTAINER_NAME
# Docker container name for Postfix
# Default: billionmail-postfix-billionmail-1
# Only change if: Custom Docker setup
CONTAINER_NAME="billionmail-postfix-billionmail-1"

# DOCKER_SUBNET
# Docker network subnet
# Default: 172.66.2.0/24
# Auto-detected from: ip route | grep 172.66
DOCKER_SUBNET="172.66.2.0/24"

# GRE_LOCAL
# Local IP for GRE tunnel (your side)
# Default: 192.168.31.2
# Only change if: Noez provides different
GRE_LOCAL="192.168.31.2"

# GRE_REMOTE
# Remote IP for GRE tunnel (Noez side)
# Default: 192.168.31.1
# Only change if: Noez provides different
GRE_REMOTE="192.168.31.1"
```

### Configuration Validation Rules

```bash
# All REQUIRED fields must be non-empty
# IP addresses must be valid IPv4
# DOMAIN must not include protocol (no https://)
# ALL_NOEZ_IPS must include NOEZ_IP
```

---

## 5. COMPLETE SETUP PROCESS

### Phase 1: Validation (noez_setup.sh)

```bash
1. Check running as root
2. Load .env file
3. Validate NOEZ_IP, HOST_IP, NOEZ_GRE_REMOTE, DOMAIN
4. If interactive: prompt for missing values
5. If non-interactive: fail with error
6. Show configuration summary
7. Get user confirmation
```

### Phase 2: Docker Bridge Detection

```bash
1. Get container network info from Docker
2. Try to find bridge interface:
   a. Look for network with "b2bscale" or "net-" in name
   b. Extract IP from container networks
   c. Find bridge from routing table
3. Fallback: Try common bridge names (br-*, br-billionmail, docker0)
4. Set DOCKER_BRIDGE, DOCKER_BRIDGE_GW, CONTAINER_NET_NS_IP
5. Fail if cannot detect
```

### Phase 3: GRE Tunnel Setup

```bash
1. Check if gre1 exists
2. If exists and has our IP: skip
3. If exists but different: ask to recreate
4. Create tunnel:
   ip tunnel add gre1 mode gre local $HOST_IP remote $NOEZ_GRE_REMOTE ttl 255
5. Add addresses:
   ip addr add $GRE_LOCAL/30 dev gre1
   ip addr add $NOEZ_IP/32 dev gre1
6. Bring up:
   ip link set gre1 up
7. Add routing policy:
   ip rule add from $NOEZ_IP table 20 prio 200
   ip route add default via $GRE_REMOTE dev gre1 table 20
8. Test: ping -I $NOEZ_IP 8.8.8.8
```

### Phase 4: Cloudflare DNS Setup

```bash
1. Skip if CF_API_TOKEN not set
2. Find Zone ID (if not provided)
3. Delete old SPF records (cleanup duplicates)
4. Delete old DMARC records (cleanup duplicates)
5. Create/Update A record: mail.DOMAIN → HOST_IP
6. Create SPF: v=spf1 ip4:NOEZ_IP ~all
7. Create DMARC: v=DMARC1; p=quarantine; rua=mailto:dmarc@DOMAIN
8. Report results
```

### Phase 5: BillionMail Domain Setup

```bash
1. Check if domain exists in 'domain' table
2. If not: INSERT INTO domain (...)
3. Add/update bm_multi_ip_domain entry
4. Show domain in BillionMail UI
```

### Phase 6: Container Networking

```bash
1. Get container PID
2. Add IP to container loopback:
   nsenter -t $PID -n ip addr add $NOEZ_IP/32 dev lo
3. Add container routing:
   nsenter -t $PID -n ip rule add from $NOEZ_IP table 100
   nsenter -t $PID -n ip route add default via $DOCKER_BRIDGE_GW table 100
```

### Phase 7: Host Routing

```bash
1. Add forwarding rules:
   iptables -I FORWARD -s $NOEZ_IP -j ACCEPT
   iptables -I FORWARD -d $NOEZ_IP -j ACCEPT

2. CRITICAL: Fix local route issue
   # Delete local route (prevents host from intercepting replies)
   ip route del table local $NOEZ_IP dev gre1
   
   # Add route via bridge to container
   ip route add $NOEZ_IP dev $DOCKER_BRIDGE

3. Flush route cache
```

### Phase 8: Postfix Configuration

```bash
1. Check if transport exists in master.cf
2. If exists without smtp_bind_address:
   - Add: -o smtp_bind_address=$NOEZ_IP
3. If not exists:
   - Append transport with smtp_bind_address
4. Update database:
   INSERT/UPDATE bm_domain_smtp_transport
5. Restart Postfix container (not reload - need restart for new transports)
6. Wait 3 seconds
```

### Phase 9: Systemd Service Setup

```bash
1. Create /opt/billionmail/setup_noez_ips.sh
2. Create /etc/systemd/system/noez-ips.service
3. systemctl daemon-reload
4. systemctl enable noez-ips.service
5. systemctl start noez-ips.service
```

### Phase 10: Testing

```bash
1. Test container internet connectivity:
   nsenter -t $PID -n ping -c 3 8.8.8.8

2. Test DNS resolution:
   nsenter -t $PID -n nslookup google.com

3. Report results
```

---

## 6. ALL BUGS & SOLUTIONS (CHRONOLOGICAL)

### Bug #1: Wrong Source IP (CRITICAL)

**Date Discovered:** 2026-03-30
**Severity:** CRITICAL - Emails sent from wrong IP

**Symptom:**
```
Mail-tester shows:
"Your IP address 5.230.168.12 is associated with the domain 11.0-255.168.230.5.in-addr.arpa.
Nevertheless your message appears to be sent from mail.b2bscale.xyz"
```

**Root Cause:**
Postfix transport created WITHOUT `smtp_bind_address` option. Postfix uses default IP.

**How to Detect:**
```bash
grep "smtp_bind_ip" conf/postfix/master.cf
```

**Problem Output:**
```
smtp_bind_ip_5_230_168_10 unix - - n - - smtp
# No -o smtp_bind_address line!
```

**Solution:**
```bash
# Add the bind address to transport
sed -i '/^smtp_bind_ip_5_230_168_10 unix/a\  -o smtp_bind_address=5.230.168.10' conf/postfix/master.cf

# Verify
grep -A1 "smtp_bind_ip_5_230_168_10" conf/postfix/master.cf
# Should show:
# smtp_bind_ip_5_230_168_10 unix - - n - - smtp
#   -o smtp_bind_address=5.230.168.10

# Restart Postfix
docker restart billionmail-postfix-billionmail-1
```

**Code Fix Applied:**
Modified `setup_postfix()` to always include `-o smtp_bind_address=$NOEZ_IP`

---

### Bug #2: No Reply Packets (CRITICAL)

**Date Discovered:** 2026-03-30
**Severity:** CRITICAL - No bidirectional connectivity

**Symptom:**
```
Container can send ping but gets no replies:
--- 8.8.8.8 ping statistics ---
2 packets transmitted, 0 received, 100% packet loss
```

**Root Cause:**
When adding IP to GRE tunnel, kernel creates LOCAL route:
```
local 5.230.168.10 dev gre1 scope host
```

Host thinks IP belongs to itself, intercepts reply packets, drops them (no process listening).

**How to Detect:**
```bash
ip route show table local | grep 5.230.168.10
# Shows: local 5.230.168.10 dev gre1 scope host ← BAD!

# Should be:
ip route | grep 5.230.168.10
# Shows: 5.230.168.10 dev br-825cda742c28 scope link ← GOOD!
```

**Solution:**
```bash
# Delete local route
ip route del table local 5.230.168.10 dev gre1

# Add route to container via bridge
ip route add 5.230.168.10 dev br-825cda742c28

# Verify
ip route get 5.230.168.10
# Should show: 5.230.168.10 dev br-825cda742c28 src 172.66.2.1
```

**Code Fix Applied:**
Added to `setup_host_routing()`:
```bash
ip route del table local $NOEZ_IP dev gre1 2>/dev/null || true
ip route add $NOEZ_IP dev $DOCKER_BRIDGE 2>/dev/null || true
```

---

### Bug #3: Docker Bridge Detection Failure

**Date Discovered:** 2026-03-30
**Severity:** HIGH - Script fails on fresh install

**Symptom:**
```
Could not detect Docker bridge!
Please set DOCKER_BRIDGE manually in noez_setup.env
```

**Root Cause:**
Container has TWO networks:
- 172.66.2.100 (b2bscale network - for Noez)
- 172.66.1.100 (billionmail network - internal)

Script only looked for specific names, didn't handle multiple networks.

**How to Detect:**
```bash
# Check container networks
docker inspect billionmail-postfix-billionmail-1 --format='{{range $k,$v := .NetworkSettings.Networks}}{{$k}}:{{$v.IPAddress}} {{end}}'
# Output: billionmail_billionmail-net-b2bscale:172.66.2.100 billionmail_billionmail-network:172.66.1.100
```

**Solution:**
Rewrote `detect_docker_bridge()` to:
1. Look for network with "b2bscale" or "net-" in name
2. Extract IP from that network
3. Find bridge from routing table
4. Fallback to trying common bridge names

---

### Bug #4: IP Not Added to GRE Tunnel on 'add' Command

**Date Discovered:** 2026-03-30
**Severity:** MEDIUM - Adding new IP/domain fails

**Symptom:**
```
Running: noez_setup.sh add 5.230.168.12 newdomain.com
Email sends from wrong IP or fails
```

**Root Cause:**
`add_new_ip()` function skipped adding IP to GRE tunnel - only added to container.

**Solution:**
Modified `add_new_ip()` to call GRE tunnel setup first.

---

### Bug #5: Systemd Service Missing Host Routing

**Date Discovered:** 2026-03-30
**Severity:** MEDIUM - Reboot breaks connectivity

**Symptom:**
After VPS reboot, emails fail until manually running setup script.

**Root Cause:**
`setup_systemd_service()` created script that only added IPs to container, didn't fix host routes.

**Solution:**
Rewrote generated `setup_noez_ips.sh` to:
1. Detect bridge automatically
2. Delete local routes
3. Add routes via bridge
4. Re-add container IPs

---

### Bug #6: iptables Mangle Rules Conflicting

**Date Discovered:** 2026-03-30
**Severity:** MEDIUM - Packet marking conflicts

**Symptom:**
Complex iptables rules not working, packets bypassing SNAT.

**Root Cause:**
Tried to use packet marking (mark 0x64) + SNAT by mark + Docker MASQUERADE rules.
Too complex, rules in wrong order.

**Solution:**
Simplified to source-based SNAT only:
```bash
# Deleted complex mangle rules
# Deleted mark-based SNAT
# Kept simple source-based forwarding
iptables -I FORWARD -s $NOEZ_IP -j ACCEPT
iptables -I FORWARD -d $NOEZ_IP -j ACCEPT
```

---

### Bug #7: Postfix Hostname 'localhost' Warning

**Date Discovered:** 2026-04-03
**Severity:** MEDIUM - Affects SMTP EHLO and causes installer warnings

**Symptom:**
```
⚠️ Postfix hostname is 'localhost' (expected 'yourdomain.com')
```

**Root Cause:**
The internal BillionMail installer resets `myhostname` in `conf/postfix/main.cf` to `localhost` or a generic value during initialization.

**How to Detect:**
```bash
grep "^myhostname =" conf/postfix/main.cf
```

**Solution:**
```bash
# Update main.cf with the correct domain
sed -i "s/^myhostname = .*/myhostname = yourdomain.com/" conf/postfix/main.cf

# Restart Postfix
docker restart billionmail-postfix-billionmail-1
```

**Code Fix Applied:**
Added to `enforce_sql_passwords()` in the one-command installer to automatically align `myhostname` with `$MAIN_DOMAIN` during the final stabilization phase.

---

### Bug #8: Split-Brain Password Auth Failure (CRITICAL)

**Date Discovered:** 2026-04-03
**Severity:** CRITICAL - All SMTP sending fails

**Symptom:**
```
Postfix logs show:
"FATAL: password authentication failed for user 'billionmail'"
"451 4.3.0 <recipient>: Temporary lookup failure"
```

**Root Cause:**
The BillionMail internal installer overwrites some Postfix SQL map files (e.g., `pgsql_sender_transport_maps.cf`) with hardcoded or mismatched passwords, while others retain the correct `.env` password. This creates a "split-brain" state where only some lookups fail.

**How to Detect:**
```bash
grep "^password =" conf/postfix/sql/pgsql_*.cf
# Compare if all passwords match the DBPASS in your .env file
```

**Solution:**
```bash
# Force-sync ALL SQL map files
DBPASS=$(grep '^DBPASS=' .env | cut -d'=' -f2)
find conf/postfix/sql/ -name 'pgsql_*.cf' -exec sed -i "s/^password = .*/password = $DBPASS/" {} +

# Restart Postfix
docker restart billionmail-postfix-billionmail-1
```

**Code Fix Applied:**
Implemented a `Final Stabilization` sweep in `one-command-install.sh` that iterates through ALL Postfix and Groupware SQL configuration files to enforce password consistency before finishing the installation.

---

### Bug #9: SQL Schema Mismatch - bm_multi_ip_domain (CRITICAL)

**Date Discovered:** 2026-04-08
**Severity:** CRITICAL - Domains not showing IPs in dashboard

**Symptom:**
```
- IPs not showing in BillionMail domain dashboard
- Domain appears in UI but without IP assignment
- Emails bounce or fail to send
- Script runs without error but domain setup incomplete
```

**Root Cause:**
BillionMail v4.9.0 changed `bm_multi_ip_domain` table schema from 3 columns to 12 columns:

**OLD Schema (v4.8.x and earlier):**
```sql
domain | ip | in_use
```

**NEW Schema (v4.9.0+):**
```sql
domain | outbound_ip | network_name | subnet | postfix_ip | aliases | smtp_server_name | active | create_time | update_time | status
```

**How to Detect:**
```bash
# Check table schema
docker exec -i billionmail-postfix-billionmail-1 psql -U billionmail -d billionmail -c "\d bm_multi_ip_domain"

# Check if insert failed silently
docker exec -i billionmail-postfix-billionmail-1 psql -U billionmail -d billionmail -c "SELECT * FROM bm_multi_ip_domain WHERE domain='yourdomain.com'"
```

**Solution:**
```bash
# Use correct SQL with all 12 columns
docker exec -i billionmail-postfix-billionmail-1 psql -U billionmail -d billionmail -c \
    "INSERT INTO bm_multi_ip_domain (domain, outbound_ip, network_name, subnet, postfix_ip, aliases, smtp_server_name, active, create_time, update_time, status) 
     VALUES ('domain.com', '5.230.168.X', 'noez', '5.230.0.0/16', '5.230.168.X', '', 'mail', 1, $(date +%s), $(date +%s), 'active') 
     ON CONFLICT (domain, outbound_ip) DO UPDATE SET 
        outbound_ip='5.230.168.X', 
        postfix_ip='5.230.168.X',
        network_name='noez',
        subnet='5.230.0.0/16',
        update_time=$(date +%s), 
        status='active';"
```

**Code Fix Applied:**
Modified `add_domain_to_billionmail()` in `noez_setup.sh` to use the new 12-column schema with proper `ON CONFLICT` clause.

---

### Bug #10: Double DKIM Signatures - Invalid DKIM (CRITICAL)

**Date Discovered:** 2026-04-08
**Severity:** CRITICAL - DKIM validation fails

**Symptom:**
```
Mail-tester shows:
"DKIM_INVALID - DKIM or DK signature exists, but is not valid"
"You have more than one DKIM signature in your message"

DKIM checks show TWO signatures:
- d=growthwithai.store; s=default
- d=growthwithai.store; s=short
```

**Root Cause:**
BillionMail generates TWO DKIM selectors by default:
- `default` - Full 2048-bit key (392 characters)
- `short` - Shorter key for compatibility

When both are configured in `dkim_signing.conf`, rspamd signs with BOTH, but DNS only has one record. The extra signature fails validation.

**How to Detect:**
```bash
# Check how many selectors per domain
cat conf/rspamd/local.d/dkim_signing.conf | grep -A10 "yourdomain.com"

# If you see TWO "path:" entries under selectors[], that's the problem
```

**Solution:**
```bash
# Edit dkim_signing.conf and remove the "short" selector
# Keep only "default" selector for each domain

# Or programmatically remove short selectors:
sed -i '/path: ".*short.private";/,/selector: "short";/d' conf/rspamd/local.d/dkim_signing.conf

# Restart rspamd
docker restart billionmail-rspamd-billionmail-1
```

**Code Fix Applied:**
Modified rspamd `dkim_signing.conf` to only use `default` selector (removed all `short` entries).

---

### Bug #11: Truncated DKIM Keys in DNS (CRITICAL)

**Date Discovered:** 2026-04-08
**Severity:** CRITICAL - DKIM validation fails

**Symptom:**
```
Mail-tester shows:
"DKIM_INVALID - DKIM or DK signature exists, but is not valid"

DNS record shows partial key:
"v=DKIM1; k=rsa; p=MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAxtTFjoAJqCJs7O8HhW+YjWia0bkgR/jhuc8q3tJV6XeXzj+bS9jH442BlYfi20ZTsnc8wq6zfWBGcmXxvJtfyELF9DEA50O5enp2Wano3SVBJVjqX8CtacSacfE4CTMDmqfQ4l3PSXhZWtN5sOkoXDOTxxGDsHQ4C7pwW31PuRSqPIJAsAw7T41jh6GmvPbe3"
```

**Root Cause:**
DKIM public keys in rspamd are stored in multi-line format (split across lines for DNS record formatting). The extraction function only grabbed the first line.

**DKIM Key File Format:**
```
default._domainkey IN TXT ( "v=DKIM1; k=rsa; "
	"p=MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAxtTFjoAJqCJs7O8HhW+YjWia0bkgR/jhuc8q3tJV6XeXzj+bS9jH442BlYfi20ZTsnc8wq6zfWBGcmXxvJtfyELF9DEA50O5enp2Wano3SVBJVjqX8CtacSacfE4CTMDmqfQ4l3PSXhZWtN5sOkoXDOTxxGDsHQ4C7pwW31PuRSqPIJAsAw7T41jh6GmvPbe3"
	"n4TPcwsd2F3FMRMj"
) ;
```

The old extraction only got:
- `MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAxtTFjoAJqCJs7O8HhW+YjWia0bkgR/jhuc8q3tJV6XeXzj+bS9jH442BlYfi20ZTsnc8wq6zfWBGcmXxvJtfyELF9DEA50O5enp2Wano3SVBJVjqX8CtacSacfE4CTMDmqfQ4l3PSXhZWtN5sOkoXDOTxxGDsHQ4C7pwW31PuRSqPIJAsAw7T41jh6GmvPbe3` (253 chars)

Should be:
- `MIIBIjANBgkqhkiG9w0BAQEFAAOCAQ8AMIIBCgKCAQEAxtTFjoAJqCJs7O8HhW+YjWia0bkgR/jhuc8q3tJV6XeXzj+bS9jH442BlYfi20ZTsnc8wq6zfWBGcmXxvJtfyELF9DEA50O5enp2Wano3SVBJVjqX8CtacSacfE4CTMDmqfQ4l3PSXhZWtN5sOkoXDOTxxGDsHQ4C7pwW31PuRSqPIJAsAw7T41jh6GmvPbe3n4TPcwsd2F3FMRMj` (392 chars)

**How to Detect:**
```bash
# Check DKIM key length
docker exec billionmail-rspamd-billionmail-1 cat /var/lib/rspamd/dkim/yourdomain.com/default.pub | grep -o 'p=[^"]*' | sed 's/p=//' | tr -d '\n' | wc -c
# Should be 392 characters
# If 253, it's truncated!
```

**Solution:**
```bash
# Use Python to extract full multi-line key
docker exec billionmail-rspamd-billionmail-1 cat /var/lib/rspamd/dkim/yourdomain.com/default.pub | python3 -c '
import sys, re
content = sys.stdin.read()
key_parts = []
lines = content.split("\n")
capturing = False
for line in lines:
    line = line.strip()
    if "p=" in line:
        capturing = True
        match = re.search(r"p=([^\"]+)\"", line)
        if match:
            key_parts.append(match.group(1))
    elif capturing and line.startswith("\"") and not line.startswith("\"v="):
        match = re.search(r"\"([^\"]+)\"", line)
        if match:
            key_parts.append(match.group(1))
    elif capturing and (")" in line or line.endswith(");")):
        break
print("".join(key_parts))
'
```

**Code Fix Applied:**
Rewrote `get_dkim_public_key()` function in `noez_setup.sh` to use Python for proper multi-line DKIM key extraction.

---

### Bug #12: Incomplete DNS Record Cleanup

**Date Discovered:** 2026-04-08
**Severity:** MEDIUM - Duplicate/conflicting DNS records

**Symptom:**
```
- Multiple A records for mail.domain.com
- Multiple SPF records causing validation issues
- Old DKIM records conflicting with new ones
```

**Root Cause:**
Original `setup_cloudflare_dns()` function only updated records (PUT) if they existed, or created new ones. It didn't delete old records first, leading to duplicates when:
- Changing VPS IP
- Updating SPF IP ranges
- Re-adding domains

**Solution:**
```bash
# For each record type, DELETE ALL existing before creating new:

# 1. Delete ALL old A records
records=$(curl -s -X GET "https://api.cloudflare.com/client/v4/zones/$ZONE_ID/dns_records?type=A&name=mail.$DOMAIN" ...)
echo "$records" | python3 -c "import sys,json; d=json.load(sys.stdin); [print(r['id']) for r in d.get('result', [])]" | while read id; do
    curl -s -X DELETE "https://api.cloudflare.com/client/v4/zones/$ZONE_ID/dns_records/$id" ...
done

# 2. Create fresh A record
curl -s -X POST "..." -d '{"type":"A","name":"mail.'$DOMAIN'","content":"'$HOST_IP'"...'

# Repeat for SPF, DMARC, DKIM
```

**Code Fix Applied:**
Modified `setup_cloudflare_dns()` in `noez_setup.sh` to:
1. Delete ALL existing A records for mail.$DOMAIN
2. Delete ALL existing SPF records for $DOMAIN
3. Delete ALL existing DMARC records for _dmarc.$DOMAIN
4. Delete ALL existing DKIM records for default._domainkey.$DOMAIN
5. Then create fresh records

---


### Bug #13: Missing A Record for Blacklist Checking

**Date Discovered:** 2026-04-08
**Severity:** MEDIUM - Blacklist check fails

**Symptom:**
```
- Clicking "Check Blacklist" on domain shows "The ARecord field is required"
- Or checks wrong IP (VPS IP instead of Noez IP)
- Domain table shows empty a_record field
```

**Root Cause:**
The `domain` table has an `a_record` field that BillionMail uses for:
1. Blacklist checking (what IP to check)
2. DNS validation

When adding domains via script, this field was left empty.

**How to Detect:**
```bash
# Check if A record is set
docker exec -i billionmail-postfix-billionmail-1 psql -U billionmail -d billionmail -c "
SELECT domain, a_record FROM domain WHERE a_record = '' OR a_record IS NULL;
"
```

**Solution:**
```bash
# Set A record to Noez IP for blacklist checking
docker exec -i billionmail-postfix-billionmail-1 psql -U billionmail -d billionmail -c "
UPDATE domain SET a_record='$NOEZ_IP' WHERE domain='yourdomain.com';
"
```

**Code Fix Applied:**
Modified `add_domain_to_billionmail()` in `noez_setup.sh` to:
1. Set `a_record` to `$NOEZ_IP` when inserting new domain
2. Update `a_record` to `$NOEZ_IP` when domain already exists

This ensures blacklist checks validate the correct dedicated Noez IP.

> **🔄 v4.9.2 Update:** After applying the initial Bug #13 fix (setting `a_record` to a Noez IP), three new issues emerged: (1) the API validation rejected IPs, (2) `CheckBlacklist` tried to DNS-resolve the IP string causing "resolve failed", and (3) `FormatMX` displayed the IP as a hostname in DNS records. These were fixed in `v4.9.2`. See the full technical breakdown in [`NOEZ_BLACKLIST_FIX.md`](./NOEZ_BLACKLIST_FIX.md).

### Bug #14: Mailbox Default Limit Too Low (50)

**Date Discovered:** 2026-04-08
**Severity:** LOW - UI shows 50, need 100+ mailboxes per domain

**Symptom:**
```
- Domain form shows "Mailboxes: 50" by default
- Need 100 mailboxes per domain for email campaigns
```

**Root Cause:**
Default value in API and frontend was set to 50.

**Solution:**
Updated defaults from 50 to 101 in:
- `core/api/domains/v1/domains.go` - API default
- `core/frontend/src/views/domain/components/DomainForm.vue` - Frontend default
- `core/internal/service/database_initialization/mail_serv.go` - Schema default

Also updated all existing domains:
```sql
UPDATE domain SET mailboxes = 101;
```


### Bug #15: /domains and /market/task Pages Take 3-15 Minutes to Load (MASQUERADE Missing)

**Date Discovered:** 2026-08-29
**Severity:** HIGH - Web UI unusable for 2 main pages, but other pages fine
**Affects:** Any fresh BillionMail install on a Docker host where the BM bridge network has no MASQUERADE in the host's iptables NAT POSTROUTING

**Symptom:**
- `/mail.<domain>/domain` and `/mail.<domain>/market/task` take 3-15 minutes to load (returns 200 eventually, just very slow)
- `/contacts/group`, `/mailboxes`, `/dashboard` are instant (sub-second)
- `/api/domains/list` returns 200 with EXACTLY 180s response time every call (visible in `access-YYYYMMDD.log`)
- Other list endpoints (`/api/domains/all`, `/api/mailbox/list`) work fine
- System load, disk, and database are all healthy

**Root Cause:**
The BM Go core container runs on the `br-billionmail` Docker bridge (typically `172.66.1.0/24`). When the host's iptables NAT POSTROUTING has **no MASQUERADE rule for that bridge subnet**, the container can resolve external hostnames (Docker's internal DNS forwards to host's DNS) but **outbound TCP from the container has no source NAT** — packets leave with a private source IP, the remote site can't route the response, and the connection times out at the TCP layer (~90s per attempt).

The slow path is triggered by BM's `public.GetServerIP()` function in `core/internal/service/public/common.go:2092`:
1. Checks in-memory `gcache` for key `"ServerIP"` (2-hour TTL)
2. If cache miss/expired → HTTP GET to `https://ifconfig.me/ip`
3. If that fails → HTTP GET to `https://www.aapanel.com/api/common/getClientIP`
4. **No HTTP client timeout** — waits for the Go HTTP default (~90s TCP connect × 2 retries)
5. Total: ~180s per call when both endpoints hang

`/api/domains/list` calls `service.Get()` which spawns 4 goroutines per domain in a `sync.WaitGroup`. The DNS records goroutine calls `GetRecordsInCache(domain)` which falls back to `GetARecord(d, false)`, `GetSPFRecord(d, false)`, and `GetPTRRecord(d, false)` on cache miss. All three call `public.GetServerIP()`. With 39 domains × 3 GetServerIP calls each, all hung in parallel, `wg.Wait()` blocks for ~180s.

**Why other pages are fast:** `/api/mailbox/list`, `/api/domains/all`, and the dashboard widgets never call `GetServerIP()` — they only do SQL queries. Only the DNS/SPF/PTR record generation triggers it.

**Why it "used to work":** The `ServerIP` cache lives in process memory with a 2-hour TTL. After a BM process restart, the first call populates the cache (if it succeeds). 2 hours later, the cache expires and the HTTPS call happens again — silently failing or hanging. The page becomes mysteriously slow until the next restart.

**How to Detect:**
```bash
# 1. Look for 180s response times in access log
docker exec billionmail-core-billionmail-1 grep "/api/domains/list" /opt/billionmail/core/logs/access-$(date -u +%Y%m%d).log | tail -5
# Expected: every line ends with " 180.0XX," (the exact timeout)

# 2. Test if core container can reach the internet
docker exec billionmail-core-billionmail-1 python3 -c "import socket; s=socket.socket(); s.settimeout(5); s.connect(('1.1.1.1', 443)); print('OK')"
# Should print "OK". If it times out, you have this bug.

# 3. Check for MASQUERADE on the BM bridge
iptables -t nat -S POSTROUTING | grep "172.66.1.0/24.*MASQUERADE"
# If no output, MASQUERADE is missing.

# 4. Confirm the bridge subnet
ip route | grep br-billionmail
# Should show: 172.66.1.0/24 dev br-billionmail ...
```

**Solution (one iptables rule, no code change):**
```bash
# Add MASQUERADE for the BM bridge subnet
iptables -t nat -A POSTROUTING -s 172.66.1.0/24 ! -d 172.66.1.0/24 -j MASQUERADE
```

**Verify:**
```bash
# Re-run the python test - should print "OK" within 5s
docker exec billionmail-core-billionmail-1 python3 -c "import socket; s=socket.socket(); s.settimeout(5); s.connect(('1.1.1.1', 443)); print('OK')"

# Hit the slow page
time curl -sk -H "Authorization: Bearer <jwt>" "https://5.230.29.58/api/domains/list?page=1&page_size=20"
# Should complete in <2s
```

**Make it persistent (survives reboot):**
Create `/etc/systemd/system/bm-masquerade.service`:
```ini
[Unit]
Description=Add BM container MASQUERADE for internet access
After=docker.service
Requires=docker.service

[Service]
Type=oneshot
ExecStart=/sbin/iptables -t nat -A POSTROUTING -s 172.66.1.0/24 ! -d 172.66.1.0/24 -j MASQUERADE
RemainAfterExit=yes

[Install]
WantedBy=multi-user.target
```
Then:
```bash
systemctl enable bm-masquerade.service
```

**Why not fix in BM code instead:** The `http.Get` calls in `GetServerIP()` have no timeout context. A proper fix would be to add a 5s `http.Client{Timeout: 5*time.Second}` wrapper. But since the official BM upstream is being modified by the user (see `mamghar001/MoeScale-BillionMail` fork), and the user has explicit "no code changes" constraints on the production box, the iptables fix is the lowest-risk permanent solution that doesn't touch the Go binary.

**Why the official `noez_setup.sh` doesn't catch this:** The setup script (Phase 6: Container Networking) handles GRE tunnel NAT, /24 SNAT for outbound mail, and per-domain IP bindings — but it never adds a generic MASQUERADE for the BM bridge. The assumption is that container-to-internet works out of the box (which it does on hosts with `net.ipv4.ip_forward=1` AND Docker's default `iptables=true` in daemon.json). On hosts where the operator has explicitly disabled Docker's iptables management (e.g. `iptables=false` in `/etc/docker/daemon.json`, which is the case for this NOEZ setup because the operator manages iptables manually), Docker no longer auto-installs MASQUERADE rules, and the bridge has no outbound NAT.

**Related diagnostic steps that look like the bug but aren't:**
- High disk iowait: misleading — the chown aftermath yesterday made disk I/O look bad, but iowait is normal now
- Slow DNS resolution: misleading — DNS works fine (Docker's internal DNS forwards), it's TCP that fails
- Database locks: misleading — the goroutines don't lock the DB; they lock on `wg.Wait()` for the slow HTTPS calls
- Go runtime deadlocks: misleading — all 23 OS threads are in `futex_wait_queue_me` (normal `sync.WaitGroup` behavior), not a real deadlock

**Files modified by this fix:**
- `/etc/iptables.rules` — was missing the MASQUERADE rule (rebuilt live, not saved to file because `iptables-restore.service` is intentionally disabled on this host)
- `/etc/systemd/system/bm-masquerade.service` — created for reboot persistence

---

## 7. MAILBOX CREATION TOOL

### create_100_mailboxes.py

**Purpose:** Automatically create 100 mailboxes with USA women's names for any domain

**Location:** `/opt/create_100_mailboxes.py` (also copied to `/opt/billionmail/`)

**Features:**
- Creates 100 unique mailboxes: `firstname.lastname@domain.com`
- Uses USA white women's names (100 first names + 100 last names)
- Display names in Camel Case: "Firstname Lastname"
- Generates random 12-character passwords with special chars
- Reads API token from `.env` file (`BM_API_TOKEN`)
- Saves results to `mailboxes/` folder

**Usage:**
```bash
# Interactive mode (asks for confirmation)
python3 create_100_mailboxes.py b2bgrowth.store

# Automated mode (no confirmation)
python3 create_100_mailboxes.py b2bgrowth.store --skip-confirm
```

**Output Files:**
- `mailboxes/mailboxes_<domain>.csv` - Email, Password, Full Name
- `mailboxes/failed_mailboxes_<domain>.log` - Any failures (if any)

**Integration with noez_setup.sh:**
When running `noez_setup.sh add <IP> <domain>`, the script now asks:
```
Create 100 mailboxes for <domain>? (y/n)
```
If yes, automatically creates mailboxes after domain setup.

**Prerequisites:**
1. API token must be set in `.env`:
   ```
   BM_API_TOKEN=eyJhbGciOiJIUzI1NiIs...
   BM_API_URL=https://mail.moescale.site
   ```
2. Python 3 with `requests` module

---

## 8. TROUBLESHOOTING DECISION TREES

### Email Not Sending

```
Email not sending?
│
├─ Check: docker ps | grep postfix
│  └─ Container not running?
│     └─ cd /opt/billionmail && docker compose up -d
│
├─ Check: tail -f logs/postfix/mail.log
│  ├─ "Connection timed out"?
│  │  └─ Network issue → Check connectivity tree
│  ├─ "SPF fail"?
│  │  └─ Wrong source IP → Check Bug #1 fix
│  └─ "relay=none"?
│     └─ DNS or routing issue
│
└─ Check: ping -I 5.230.168.X 8.8.8.8
   └─ Host can't ping?
      └─ Check GRE tunnel tree
```

### Wrong Source IP (Bug #1)

```
Email sent from wrong IP?
│
├─ Check: grep -A1 "smtp_bind_ip_5_230_168_X" conf/postfix/master.cf
│  ├─ Shows "-o smtp_bind_address=X.X.X.X"?
│  │  └─ Transport OK, check database
│  │     └─ SELECT * FROM bm_domain_smtp_transport WHERE domain='@yourdomain'
│  └─ Missing smtp_bind_address?
│     └─ Fix: sed -i '/^transport_name/a\  -o smtp_bind_address=IP' conf/postfix/master.cf
│         docker restart billionmail-postfix-billionmail-1
```

### No Reply Packets (Bug #2)

```
Container can't get replies?
│
├─ Check: ip route show table local | grep 5.230.168
│  ├─ Shows "local 5.230.168.X dev gre1"?
│  │  └─ BAD! Host intercepting packets
│  │     └─ Fix: ip route del table local 5.230.168.X dev gre1
│  │              ip route add 5.230.168.X dev br-XXX
│  └─ No local routes?
│     └─ Check: ip route | grep 5.230.168
│        ├─ Shows "dev br-"?
│        │  └─ Routing OK, check iptables
│        └─ No route?
│           └─ Fix: ip route add 5.230.168.X dev br-XXX
```

### GRE Tunnel Issues

```
GRE tunnel problems?
│
├─ Check: ip link show gre1
│  └─ "Device does not exist"?
│     └─ Create: ip tunnel add gre1 mode gre local HOST_IP remote NOEZ_GRE_REMOTE ttl 255
│
├─ Check: ip addr show gre1 | grep "inet "
│  └─ Missing Noez IP?
│     └─ Add: ip addr add NOEZ_IP/32 dev gre1
│
├─ Check: ping -I NOEZ_IP 8.8.8.8
│  └─ "Network unreachable"?
│     └─ Add route: ip route add default via GRE_REMOTE dev gre1 table 20
│         Add rule: ip rule add from NOEZ_IP table 20
│
└─ Check: ip rule | grep "from NOEZ_IP"
   └─ No rule?
      └─ Add: ip rule add from NOEZ_IP table 20
```

---

## 8. EMERGENCY RECOVERY PROCEDURES

### Complete Reset (Nuclear Option)

**Use when:** Everything broken, start fresh

```bash
#!/bin/bash
# EMERGENCY RESET - Run as root

cd /opt/billionmail

# 1. Stop services
systemctl stop noez-ips.service 2>/dev/null
docker stop billionmail-postfix-billionmail-1

# 2. Remove GRE tunnel
ip link del gre1 2>/dev/null || true

# 3. Clean up routes
for IP in 5.230.168.0 5.230.168.1 5.230.168.2 5.230.168.10 5.230.168.11 5.230.168.12; do
    ip route del $IP 2>/dev/null || true
    ip route del table local $IP 2>/dev/null || true
    ip rule del from $IP 2>/dev/null || true
done
ip route flush cache

# 4. Clean up iptables (carefully!)
iptables -L FORWARD -n --line-numbers | grep "5.230.168" | awk '{print $1}' | sort -rn | while read num; do
    iptables -D FORWARD $num 2>/dev/null
done

# 5. Remove Postfix transports from master.cf
# Backup first
cp conf/postfix/master.cf conf/postfix/master.cf.backup.$(date +%Y%m%d)
# Remove Noez transport lines
sed -i '/^# Noez IP/d' conf/postfix/master.cf
sed -i '/^smtp_bind_ip_5_230_/d' conf/postfix/master.cf
sed -i '/^-o smtp_bind_address=5\.230\./d' conf/postfix/master.cf

# 6. Restart container
docker start billionmail-postfix-billionmail-1

# 7. Re-run setup
sudo bash noez_setup.sh
```

### Quick Fix After Reboot

```bash
# If emails fail after VPS reboot:
sudo bash /opt/billionmail/setup_noez_ips.sh

# Or restart the systemd service:
sudo systemctl restart noez-ips.service
```

### Fix Single Domain

```bash
# If one domain not working:
sudo bash noez_setup.sh add 5.230.168.X domain.com
```

---

## 9. TESTING & VERIFICATION

### Complete Test Suite

```bash
#!/bin/bash
# Run all tests

ERRORS=0

echo "=== TEST 1: GRE Tunnel ==="
if ip link show gre1 &>/dev/null; then
    echo "✓ GRE tunnel exists"
else
    echo "✗ GRE tunnel missing"
    ERRORS=$((ERRORS+1))
fi

echo "=== TEST 2: GRE Tunnel IPs ==="
for IP in 5.230.168.0 5.230.168.1 5.230.168.2 5.230.168.10 5.230.168.11 5.230.168.12; do
    if ip addr show gre1 | grep -q "$IP"; then
        echo "✓ $IP on GRE tunnel"
    else
        echo "✗ $IP missing from GRE tunnel"
        ERRORS=$((ERRORS+1))
    fi
done

echo "=== TEST 3: Container Running ==="
if docker ps | grep -q "billionmail-postfix"; then
    echo "✓ Container running"
else
    echo "✗ Container not running"
    ERRORS=$((ERRORS+1))
fi

echo "=== TEST 4: Container IPs ==="
CONTAINER_PID=$(docker inspect -f '{{.State.Pid}}' billionmail-postfix-billionmail-1 2>/dev/null)
for IP in 5.230.168.0 5.230.168.1 5.230.168.2 5.230.168.10 5.230.168.11 5.230.168.12; do
    if nsenter -t $CONTAINER_PID -n ip addr show lo 2>/dev/null | grep -q "$IP"; then
        echo "✓ $IP in container"
    else
        echo "✗ $IP missing from container"
        ERRORS=$((ERRORS+1))
    fi
done

echo "=== TEST 5: Host Routes ==="
for IP in 5.230.168.0 5.230.168.1 5.230.168.2 5.230.168.10 5.230.168.11 5.230.168.12; do
    if ip route | grep -q "$IP.*dev br-"; then
        echo "✓ $IP routed via bridge"
    else
        echo "✗ $IP not routed correctly"
        ERRORS=$((ERRORS+1))
    fi
done

echo "=== TEST 6: No Local Routes ==="
for IP in 5.230.168.0 5.230.168.1 5.230.168.2 5.230.168.10 5.230.168.11 5.230.168.12; do
    if ip route show table local 2>/dev/null | grep -q "local $IP"; then
        echo "✗ $IP has local route (BAD!)"
        ERRORS=$((ERRORS+1))
    else
        echo "✓ $IP no local route"
    fi
done

echo "=== TEST 7: Connectivity ==="
CONTAINER_PID=$(docker inspect -f '{{.State.Pid}}' billionmail-postfix-billionmail-1 2>/dev/null)
if nsenter -t $CONTAINER_PID -n ping -c 2 -W 5 -I 5.230.168.10 8.8.8.8 &>/dev/null; then
    echo "✓ Container can reach internet from 5.230.168.10"
else
    echo "✗ Container connectivity failed"
    ERRORS=$((ERRORS+1))
fi

echo "=== TEST 8: Postfix Transports ==="
for IP in 5.230.168.0 5.230.168.1 5.230.168.2 5.230.168.10 5.230.168.11 5.230.168.12; do
    TRANSPORT="smtp_bind_ip_$(echo $IP | tr '.' '_')"
    if grep -q "^$TRANSPORT" conf/postfix/master.cf; then
        if grep -A1 "^$TRANSPORT" conf/postfix/master.cf | grep -q "smtp_bind_address=$IP"; then
            echo "✓ $IP transport has bind address"
        else
            echo "✗ $IP transport missing bind address"
            ERRORS=$((ERRORS+1))
        fi
    else
        echo "✗ $IP transport missing"
        ERRORS=$((ERRORS+1))
    fi
done

echo "=== TEST 9: Systemd Service ==="
if systemctl is-enabled noez-ips.service &>/dev/null; then
    echo "✓ Systemd service enabled"
else
    echo "✗ Systemd service not enabled"
    ERRORS=$((ERRORS+1))
fi

echo ""
echo "========================================="
if [ $ERRORS -eq 0 ]; then
    echo "✅ ALL TESTS PASSED!"
else
    echo "❌ $ERRORS TESTS FAILED"
    exit 1
fi
```

---

## 10. INTEGRATION POINTS

### BillionMail Database

**Table: `domain`**
- Stores domains for BillionMail UI
- Script adds entry during setup

**Table: `bm_domain_smtp_transport`**
- Maps domains to Postfix transports
- Columns: atype, domain, smtp_name
- Example: ('dedicated_ip', '@domain.com', 'smtp_bind_ip_5_230_168_0')

**Table: `bm_multi_ip_domain`**
- Shows Dedicated IP in UI
- Columns: domain, ip, in_use

### Postfix Integration

**master.cf transports:**
```
# Format:
smtp_bind_ip_X_X_X_X unix - - n - - smtp
  -o smtp_bind_address=X.X.X.X
```

**sender_dependent_default_transport_maps:**
- Configured in main.cf to use PostgreSQL
- Query: `SELECT CONCAT(smtp_name, ':') FROM bm_domain_smtp_transport WHERE domain = '%s'`

### Cloudflare API

**Required Permissions:**
- Zone:Read
- DNS:Edit

**Records Created:**
- A: mail.DOMAIN → HOST_IP
- TXT: DOMAIN → v=spf1 ip4:NOEZ_IP ~all
- TXT: _dmarc.DOMAIN → v=DMARC1; p=quarantine; rua=mailto:dmarc@DOMAIN

### Systemd Integration

**Service: `noez-ips.service`**
- Type: oneshot
- Runs: `/opt/billionmail/setup_noez_ips.sh`
- After: docker.service
- Enabled: multi-user.target

---

## 11. COMMAND REFERENCE

### Essential Commands

```bash
# Full setup
sudo bash noez_setup.sh

# Add new IP/domain
sudo bash noez_setup.sh add 5.230.168.X domain.com

# Check status
sudo bash noez_setup.sh status

# Fix after reboot
sudo bash /opt/billionmail/setup_noez_ips.sh

# Restart Postfix
docker restart billionmail-postfix-billionmail-1

# View mail logs
tail -f /opt/billionmail/logs/postfix/mail.log

# Check systemd service
systemctl status noez-ips.service
```

### Container Namespace Commands

```bash
# Get container PID
CONTAINER_PID=$(docker inspect -f '{{.State.Pid}}' billionmail-postfix-billionmail-1)

# Container shell
nsenter -t $CONTAINER_PID -n /bin/bash

# Container IP addresses
nsenter -t $CONTAINER_PID -n ip addr

# Container routing
nsenter -t $CONTAINER_PID -n ip route
nsenter -t $CONTAINER_PID -n ip rule

# Test from container
nsenter -t $CONTAINER_PID -n ping -I 5.230.168.10 8.8.8.8
nsenter -t $CONTAINER_PID -n nslookup google.com
```

### Network Debugging

```bash
# GRE tunnel
ip tunnel show
gre1: gre/ip remote 5.230.205.35 local 85.121.241.162 ttl 255

ip addr show gre1
ip route show table 20
ip rule | grep "from 5.230"

# Docker
ip route | grep 172.66
docker network ls
docker inspect billionmail-postfix-billionmail-1 --format='{{json .NetworkSettings.Networks}}'

# iptables
iptables -L FORWARD -n -v | head -20
iptables -t nat -L POSTROUTING -n -v
iptables -t mangle -L PREROUTING -n -v

# Routes
ip route show table local | grep 5.230
ip route | grep 5.230
```

### Database Queries

```bash
# List domains
docker exec -i billionmail-postfix-billionmail-1 psql -U billionmail -d billionmail -c "SELECT domain FROM domain;"

# Check transport mapping
docker exec -i billionmail-postfix-billionmail-1 psql -U billionmail -d billionmail -c "SELECT * FROM bm_domain_smtp_transport;"

# Check multi-IP domains
docker exec -i billionmail-postfix-billionmail-1 psql -U billionmail -d billionmail -c "SELECT * FROM bm_multi_ip_domain;"
```

---

## 12. COMMON PITFALLS

### Pitfall #1: Running Script Without sudo

**Problem:** Script fails with permission errors  
**Solution:** Always use `sudo bash noez_setup.sh`

### Pitfall #2: Wrong Container Name

**Problem:** Script can't find container  
**Check:** `docker ps | grep postfix`  
**Fix:** Update CONTAINER_NAME in noez_setup.env

### Pitfall #3: Missing ALL_NOEZ_IPS

**Problem:** After reboot, only some IPs work  
**Cause:** systemd service doesn't know about all IPs  
**Fix:** Update ALL_NOEZ_IPS in noez_setup.env with ALL IPs

### Pitfall #4: Not Including NOEZ_IP in ALL_NOEZ_IPS

**Problem:** Current IP not re-added on boot  
**Fix:** Ensure NOEZ_IP is listed in ALL_NOEZ_IPS

### Pitfall #5: Editing Auto-Generated Files

**Problem:** Changes lost when script runs again  
**Files not to edit:**
- `setup_noez_ips.sh` (auto-generated)
- `/etc/systemd/system/noez-ips.service` (auto-generated)

**Instead:** Edit `noez_setup.sh` to change generation logic

### Pitfall #6: Multiple Domains Same IP - SPF Record

**Problem:** Adding second domain to same IP overwrites SPF  
**Current Behavior:** Script deletes old SPF, creates new one  
**Fix Needed:** Should append IP to existing SPF, not replace  
**Workaround:** Manually edit SPF in Cloudflare to include all IPs

### Pitfall #7: Cloudflare API Token Permissions

**Problem:** DNS records not created  
**Check:** Token has Zone:Read + DNS:Edit permissions  
**Not Zone:Edit alone!**

### Pitfall #8: Postfix Reload vs Restart

**Problem:** New transports not recognized  
**Cause:** `postfix reload` doesn't pick up master.cf changes  
**Solution:** Must use `docker restart` or full postfix stop/start

### Pitfall #9: BillionMail v4.9.0 Schema Changes

**Problem:** Script fails silently, domains don't show IPs in dashboard  
**Cause:** BillionMail v4.9.0 changed `bm_multi_ip_domain` from 3 columns to 12 columns  
**Old SQL:** `INSERT INTO bm_multi_ip_domain (domain, ip, in_use)`  
**New SQL:** `INSERT INTO bm_multi_ip_domain (domain, outbound_ip, network_name, subnet, postfix_ip, aliases, smtp_server_name, active, create_time, update_time, status)`  
**Fix:** See Bug #9 for complete new SQL syntax  
**Detection:** Check if IPs appear in dashboard after running script

### Pitfall #10: Double DKIM Signatures

**Problem:** DKIM validation fails with "more than one DKIM signature"  
**Cause:** rspamd configured with both `default` and `short` selectors  
**Fix:** Remove `short` selector from `dkim_signing.conf`, keep only `default`  
**Detection:** Check mail-tester.com for multiple DKIM signatures

### Pitfall #11: Truncated DKIM Keys in DNS

**Problem:** DKIM validation fails even with correct selector  
**Cause:** DKIM extraction only got first line of multi-line key (253 chars instead of 392)  
**Fix:** Use Python-based extraction to concatenate all lines  
**Detection:** Count characters in DNS DKIM record - should be 392, not 253

### Pitfall #12: Not Cleaning DNS Records Before Update

**Problem:** Multiple/conflicting DNS records  
**Cause:** Script updates records in-place instead of deleting and recreating  
**Fix:** Delete ALL existing records of each type before creating new ones  
**Applies to:** A records, SPF, DMARC, DKIM

---

## APPENDIX A: File Modification History

| Date | File | Change | Author |
|------|------|--------|--------|
| 2026-03-28 | noez_setup.sh | Initial creation | AI Agent |
| 2026-03-30 | noez_setup.sh | Add smtp_bind_address fix | AI Agent |
| 2026-03-30 | noez_setup.sh | Add host routing fix | AI Agent |
| 2026-03-30 | setup_noez_ips.sh | Add auto-detection | AI Agent |
| 2026-03-31 | SKILLS.md | Create knowledge base | AI Agent |
| 2026-04-08 | noez_setup.sh | Fix SQL schema for v4.9.0 compatibility | AI Agent |
| 2026-04-08 | noez_setup.sh | Add proper DKIM handling | AI Agent |
| 2026-04-08 | SKILLS.md | Document Bugs #9-12 | AI Agent |

---

## APPENDIX B: Version Compatibility Matrix

| BillionMail Version | noez_setup.sh Version | Notes |
|---------------------|----------------------|-------|
| v4.8.x and earlier | Before 2026-04-08 | Uses 3-column bm_multi_ip_domain |
| v4.9.0+ | 2026-04-08+ | Uses 12-column bm_multi_ip_domain, proper DKIM handling |

**CRITICAL:** If upgrading BillionMail from v4.8.x to v4.9.0+, you MUST update noez_setup.sh to the latest version!

---

## APPENDIX C: External Dependencies

- Noez GRE tunnel service
- Cloudflare account (optional but recommended)
- BillionMail v5.x
- Docker 20.x+
- iproute2 (ip command)
- iptables
- nsenter (util-linux)
- PostgreSQL client (docker exec)

---

**Document Version:** 4.0 (v4.9.0 Compatible)  
**Last Updated:** 2026-04-08  
**Author:** AI Agent Knowledge Preservation  
**Purpose:** Enable any AI agent to understand and fix this system

---

**⚠️ FINAL NOTE FOR AI AGENTS:**

This system works when:
1. GRE tunnel carries Noez IPs
2. Container binds to those IPs
3. Postfix uses correct source IP
4. Host forwards replies to container (NOT local!)
5. **NEW:** SQL schema matches BillionMail version (12 columns for v4.9.0+)
6. **NEW:** DKIM keys are complete (392 chars) and single selector only

The #1 mistake is forgetting #4 - always check `ip route show table local` and ensure Noez IPs are NOT there!

The #2 mistake (v4.9.0+) is using old SQL schema - always check table structure before INSERT!

---

## 16. HOW TO REBUILD & REDEPLOY BACKEND CODE

BillionMail's core binary is written in Go and runs inside a Debian-based Docker container (`core-billionmail`). To compile and deploy backend changes, follow these steps:

### Rebuild Workflow
1.  **Do NOT compile directly on the host** if Go is not installed or version-mismatched.
2.  **Compile inside a Debian Docker container** to ensure dynamic linking compatibility (`glibc` vs `musl`):
    ```bash
    docker run --rm \
      -v /opt/billionmail/core:/app \
      -w /app \
      golang:1.22 \
      go build -ldflags="-s -w" -o billionmail-test main.go
    ```
    This compiles a compatible static binary named `billionmail-test` inside `/opt/billionmail/core/`.
3.  **Build the Docker Image:** Rebuild the container image using Docker Compose. This automatically copies `billionmail-test` to the correct internal path `/opt/billionmail/core/billionmail`:
    ```bash
    docker compose build core-billionmail
    ```
4.  **Restart the Container:** Apply the changes by recreating and starting the container:
    ```bash
    docker compose up -d core-billionmail
    ```
5.  **Verify Service Status:** Check the logs to ensure the service did not fail to spawn (Exit 127/ENOENT):
    ```bash
    docker compose logs core-billionmail --tail=30
    ```

---

## 17. HOW TO CREATE & SCHEDULE OUTBOUND CAMPAIGNS

This section outlines how to create, validate, and schedule outbound campaigns directly in the BillionMail database, ensuring safe delivery rates, personalization fallbacks, and spintax formatting.

### 1. Copywriting & Template Syntax Rules

To maximize deliverability and avoid spam filters, BillionMail templates use two layers of dynamic processing:

#### A. Go Template Personalization (with Fallbacks)
To prevent empty field errors (e.g. "Hi ," or "check out your  in tech"), you **must** use conditional statements. Never output a raw variable like `{{.Subscriber.first_name}}` without an `if` block.

*   **First Name Fallback:**
    ```html
    Hi {{if .Subscriber.first_name}}{{.Subscriber.first_name}}{{else}}there{{end}},
    ```
*   **Company Name Fallback:**
    ```html
    {{if .Subscriber.company_name}}{{.Subscriber.company_name}}{{else}}your company{{end}}
    ```
*   **Subject Line Personalization:** Ensure that subject alternatives are also safe from empty fields:
    ```text
    { {{if .Subscriber.first_name}}{{.Subscriber.first_name}}?{{else}}quick check?{{end}} | quick check for {{if .Subscriber.company_name}}{{.Subscriber.company_name}}{{else}}your company{{end}} }
    ```

#### B. Spintax Formatting
BillionMail rotates text options enclosed in curly braces separated by vertical bars `{option 1|option 2}`.
*   **Rule:** Ensure that single curly braces for spintax are perfectly balanced (`{` matches `}`) and do not interfere with Go template double braces (`{{` and `}}`).

---

### 2. Campaign Setup Parameters in `email_tasks`

When inserting a campaign into the `email_tasks` table, configure the following columns:

| Column | Recommended Value | Purpose |
| :--- | :--- | :--- |
| `threads` | `10` | Caps the sending rate to a safe **10 emails/minute** (setting to `0` defaults to 1000/min and gets blacklisted). |
| `rotate_senders` | `1` | Enables **warmup sender rotation** across all active mailboxes. |
| `track_open` | `1` | Enables open tracking. |
| `track_click` | `1` | Enables click tracking. |
| `unsubscribe` | `0` | **Deactivates the default unsubscribe link** at the bottom, allowing you to use a custom reply-to opt-out ("Reply STOP"). |
| `active` | `1` | Activates the task for processing. |
| `pause` | `0` | Set to 0 to keep the task ready for the scheduler daemon. |
| `task_process` | `0` | Represents "Ready/Waiting". |

---

### 3. Sequential Scheduling & Warmup

To schedule a weekly campaign sequence without overloading IPs:
1.  **Set `start_time`:** Assign the Unix timestamp for the start date and time (e.g. 9:00 AM local time). The Go engine only picks up tasks where `start_time <= CurrentTime`.
2.  **Enable Warmup Rotation:** Create a record in `bm_campaign_warmup` linking the task to `warmup_id = 1`:
    ```sql
    INSERT INTO bm_campaign_warmup (task_id, warmup_id) VALUES (task_id, 1);
    ```

---

### 4. Verification & Validation Script

Always run a pre-flight validation script to check Go template syntax and spintax before updating the database. The validator must check:
1.  `{{` count matches `}}` count.
2.  `{` count matches `}` count (after stripping double variables).
3.  No bare `.Subscriber` variables are used outside an `if` condition.

---

### 5. Mandatory Pre-Flight Test Email Verification

Before activating or scheduling any campaign in the Go engine, you **must** run a test send to verify rendering:
1.  **Queue Test Recipient:** Ensure `all_replies@moescale.site` is in the target `bm_contacts` group (it is pre-populated in all 110 segments with attributes `first_name: "Alex"`, `company_name: "Hormozi Corp"`).
2.  **Trigger Test Send:** Call the `SendTestEmail` API or execute `send_test_email.py` for the target template.
3.  **Verify local delivery rendering:** Read the received email file in `/opt/billionmail/vmail-data/moescale.site/all_replies/cur/` and confirm:
    - Spintax options are resolved.
    - Personalization tags (`first_name`, `company_name`) are correctly populated.
    - Subject line layout is correct.
    - *Note:* The test endpoint always appends an unsubscribe link at the bottom; ignore this if task `unsubscribe = 0` is set for the actual run.
4.  **Activate Campaign:** Only after verification, set the task's `start_time` or `active = 1` to allow the Go core engine to process the campaign.

---

## 18. DELIVERABILITY PROTECTION & DYNAMIC LIMITS

BillionMail has three layers of automated protection logic configured in `/opt/billionmail/.env`:

### A. Dynamic Bounce Protection (Campaign-Level)
* **Frequency:** Evaluates campaign stats every 2 minutes over a rolling 15-minute window.
* **Throttle Threshold:** If campaign bounce/deferral rate exceeds 5%, sending speed is halved (`BOUNCE_THROTTLE_FACTOR=0.50`).
* **Pause Threshold:** If campaign bounce/deferral rate exceeds 10%, the campaign automatically pauses for 1 hour.
* **Settings:**
  ```env
  BOUNCE_THROTTLE_THRESHOLD=0.05
  BOUNCE_PAUSE_THRESHOLD=0.10
  BOUNCE_THROTTLE_FACTOR=0.50
  ```

### B. IP Cooldown Isolation (IP-Level)
* **Trigger:** If an individual IP has >= 20 sends and its bounce rate is >= 10% in the last 15 minutes, it is placed on a **2-hour cooldown** in Redis.
* **Routing:** The worker pool automatically routes around cooled-down IPs, letting healthy IPs continue sending.

### C. Dynamic Daily Cap (Global Safety)
* **Config:** Managed by `DAILY_SEND_LIMIT` in `.env`.
* **Dynamic Mode (Blank):** Set `DAILY_SEND_LIMIT=`. The Go backend calculates the daily cap by summing the daily warmup capacity of all active IPs, throttled by their health scores.
* **Manual Override:** Set `DAILY_SEND_LIMIT=5000` to enforce a hard daily limit across the system.
* **Disabled:** Set `DAILY_SEND_LIMIT=disable` to bypass daily cap checks.

---

## 19. ADVANCED TEMPLATE SYNTAX & SPINTAX MANDATES

### A. Go Template Syntax Enforcement
* **Rule:** BillionMail strictly uses Go html/template parsing.
* **FORBIDDEN:** `{{#if .Subscriber.first_name}}` (Handlebars syntax). Using `#` causes the parser to fail or corrupt output.
* **REQUIRED:** `{{if .Subscriber.first_name}}` (Go template syntax).
* **Mass Fix SQL:**
  ```sql
  UPDATE email_templates SET content = REPLACE(content, '{{#if', '{{if') WHERE content LIKE '%{{#if%';
  ```

### B. Strict Spintax Flattening (No Nested Braces)
* **Rule:** Single curly brace spintax `{option1|option2}` MUST NOT be nested inside another spintax block.
* **FORBIDDEN:** `{Option A | Option B {Sub1|Sub2}}` or `{Every record has... {and|or}...}`
* **REQUIRED:** Flatten all nested blocks into explicit options (e.g. `{Option A|Option B Sub1|Option B Sub2}`).

---

## 20. TELEGRAM BOT DAEMON & DAILY CRON AUDITS

### A. Systemd Daemon Service (`telegram-bot.service`)
* **Path:** `/opt/billionmail/core-data/telegram_bot_service.py`
* **Service:** `/etc/systemd/system/telegram-bot.service`
* **Function:** Long-polls Telegram API, intercepts user prompts, executes queries against local database and proxies, and dispatches HTML-formatted updates.
* **Commands:**
  ```bash
  systemctl status telegram-bot
  systemctl restart telegram-bot
  journalctl -u telegram-bot -n 30
  ```

### B. Daily Health Audit Routine
* **Execution Script:** `/opt/billionmail/core-data/run_daily_audit.py`
* **Audit Engine:** `/opt/billionmail/core-data/verify_campaigns_deep.py`
* **Cron Schedule:** Runs every evening at 6:00 PM local time (`0 22 * * *` UTC).
* **Checks Performed:**
  1. Concurrency spikes (warns if >2 campaigns/day).
  2. Spintax balance and syntax integrity for all upcoming templates in next 48h.
  3. Warmup profile associations in `bm_campaign_warmup`.
  4. Automatic Telegram report delivery formatted in safe HTML chunks.

---

## 21. MAILBOX MIGRATION & REBUILD PROCEDURES

When changing catch-all or default reply mailboxes (e.g. from `all_replies@moescale.site` to `all_replies@b2bprosperity.com`):

### A. Database Relocation Steps
1. **Update Alias Routing:**
   ```sql
   UPDATE alias SET goto = 'new_mailbox@domain.com' WHERE goto = 'old_mailbox@domain.com';
   ```
2. **Migrate Roundcube Settings & Filters:**
   ```sql
   UPDATE users SET username = 'new_mailbox@domain.com' WHERE username = 'old_mailbox@domain.com';
   UPDATE identities SET email = 'new_mailbox@domain.com' WHERE email = 'old_mailbox@domain.com';
   ```

### B. File Ownership & Maildir Rebuild
1. **Move Maildir:** Relocate files preserving subdirectory structures (`.Sent`, `.Junk`, `.Warmup`, `.Trash`).
2. **Enforce Ownership:** Always run `chown -R 150:mail /opt/billionmail/vmail-data/<domain>/<user>/`.
3. **Index Mismatch Repair (Fix Loading Loop):** If Roundcube gets stuck loading infinitely due to corrupted Dovecot index counts:
   ```bash
   find /opt/billionmail/vmail-data/<domain>/<user>/ -name "dovecot.index*" -delete
   find /opt/billionmail/vmail-data/<domain>/<user>/ -name "dovecot-uidlist" -delete
   find /opt/billionmail/vmail-data/<domain>/<user>/ -name "dovecot-uidvalidity*" -delete
   ```
   Dovecot automatically regenerates clean indexes upon next login.

---

## 22. AUTOMATED DELIVERABILITY & AUTHENTICATION TESTING (`aboutmy.email`)

### Overview
`aboutmy.email` provides automated end-to-end analysis of email authentication, sending IP reputation, SPF/DKIM/DMARC alignment, and reverse DNS. Because it exposes a real-time polling API (`/s?c=`), AI agents can programmatically trigger test sends, wait for deep analysis, and verify deliverability health without browser automation.

### Architecture & Polling Mechanism
1. **Request Test Address:**
   HTTP GET `https://aboutmy.email/s?c=`
   Returns JSON payload with a unique session ID and temporary email:
   ```json
   [{"s": "<session_id>", "e": "<temporary_email>@aboutmy.email", "m": "Waiting...", "a": "n"}]
   ```
2. **Send Test Email via Local Postfix:**
   Inject a test message to `<temporary_email>@aboutmy.email` via local SMTP (`127.0.0.1:25`) with envelope sender `<mailbox>@<target_domain>`.
3. **Poll for Analysis Events:**
   HTTP GET `https://aboutmy.email/s?c=<session_id>`
   Poll every 3 seconds. The service streams event states: `Connect`, `TLS`, `SPF`, `dkim`, `DMARC`, `BIMI`, `DNS`.
4. **Completion Report:**
   When event `{"a": "c", "c": "/<report_id>"}` is received, the full web report is ready at:
   `https://aboutmy.email/<report_id>`

### Standalone CLI Tool
A dedicated test utility is located at `/opt/billionmail/test_deliverability_aboutmyemail.py`:
```bash
# Test deliverability and IP binding for any domain/mailbox:
python3 /opt/billionmail/test_deliverability_aboutmyemail.py alex@aibdr.shop
```

### Critical Checklist for 10/10 Score:
* **Connecting IP:** MUST match the dedicated assigned IP for that domain in `ip_assignments.csv`. If it shows `77.90.32.40` or the primary VPS IP, `bm_domain_smtp_transport` is missing the mapping.
* **HELO String:** MUST match `-o smtp_helo_name` in `master.cf` and the IP's PTR record (per-domain FCrDNS, e.g. `mail.<domain>` or `send.<domain>`).
* **SPF Validation:** MUST return `pass`. If `softfail`, check that `+ip4:<outbound_ip>` is published on the domain's root `@` TXT record in Namecheap.
* **DKIM Validation:** MUST return `pass` with a single signature (`s=default`). If dual signatures (`s=short` and `s=default`) are detected, purge the `short` selector from `conf/rspamd/local.d/dkim_signing.conf`.
* **DMARC Record:** MUST return `pass` (`v=DMARC1; p=none; rua=mailto:dmarc@<domain>` during warmup; `p=quarantine` once domain reputation is established).
* **Reverse DNS (rDNS):** MUST return a valid PTR record matching the announced HELO hostname.

---

## 23. FLEET PERFORMANCE HARDENING & AUTONOMOUS DEAD MAILBOX PRUNING

### A. Postfix Database Connection Pooling (`proxy:pgsql:`)
- **Problem:** Postfix smtpd/cleanup workers spawned direct TCP connections (`pgsql:/etc/postfix/sql/...`) per process. Under peak concurrency (250+ workers), it opened 945 connections to PostgreSQL on port 25432, exhausting PostgreSQL's `max_connections` (100) and throwing `FATAL: sorry, too many clients already`.
- **Enforced Solution:** All 14 Postfix SQL map references in `/opt/billionmail/conf/postfix/main.cf` MUST be defined via `proxy:pgsql:`. Postfix's internal `proxymap` service pools and reuses connections across all workers, keeping total PostgreSQL connections at ~30.

### B. Port 25 Bot Brute-Force Defense & Submission Isolation
- **Problem:** Global `smtpd_sasl_auth_enable = yes` in `main.cf` allowed automated internet port scanners to brute-force passwords across Port 25 with 10,000 attempts per connection (`smtpd_hard_error_limit = 10000`), pinning Postfix and Dovecot auth workers.
- **Enforced Solution:**
  - `smtpd_sasl_auth_enable = no` in `main.cf` (Port 25 is inbound MX only, no auth required).
  - `smtpd_hard_error_limit = 5` and `smtpd_error_sleep_time = 2s` to hang up on bots immediately.
  - `-o smtpd_sasl_auth_enable=yes` enabled exclusively on `submission` (port 587) and `smtps` (port 465) in `master.cf`.

### C. Host Logrotate Policy
- Postfix mail log at `/opt/billionmail/logs/postfix/mail.log` is rotated daily via `/etc/logrotate.d/billionmail` using `copytruncate`, keeping 7 compressed archives and preventing multi-gigabyte disk exhaustion.

### D. PostgreSQL Asynchronous Commit
- `synchronous_commit = 'off'` in `postgresql.auto.conf` allows buffering delivery log insertions (`bm_delivery_log`) in RAM, reducing disk I/O latency from 15ms down to <1ms.

### E. Autonomous Dead Mailbox Pruner (`moescale-pruner.py`)
- Location: `/opt/billionmail/fleet_automation/moescale-pruner.py` (installed to `/usr/local/bin/moescale-pruner.py`).
- Crontab: Runs every night at 03:30 AM UTC (`nice -n 19 ionice -c 3`).
- Logic:
  - Scans `bm_delivery_log` for abnormal recipients (`status = 2` or `error_code != 0`).
  - Purges confirmed non-existent recipients (`user unknown`, `no such user`, `mailbox not found`, `550 5.1.1`, etc.) from `bm_contacts` and `bm_contact_tags` so bad data never receives subsequent sends.
  - Explicitly protects valid sales prospects affected by temporary spam/blacklist/RBL blocks (`spamhaus`, `proofpoint`, `blacklist`, `rate limit`, `greylist`).
  - Strictly preserves genuine unsubscribes (`active = 0` and `unsubscribe_records`) to prevent compliance violations and distinguish hard bounces from unsubs.

### F. Instant Lead Unsubscription API (`POST /api/contact/unsubscribe`)
- **Purpose:** Programmatically unsubscribe leads who reply saying *"unsubscribe"* without needing an email JWT or contact ID.
- **Endpoint:** `POST /api/contact/unsubscribe`
- **Headers:** `Authorization: Bearer <API_TOKEN>` or `x-api-key: <API_TOKEN>`
- **Request Body (JSON):**
  ```json
  {
    "email": "prospect@example.com",
    "reason": "Replied to cold email"
  }
  ```
  *Supports single email (`"email"`), or multiple emails (`"emails": ["a@b.com", "c@d.com"]`).*
- **What It Executes Automatically:**
  1. Sets `active = 0` across all contact groups in `bm_contacts` where `email = ?`.
  2. Inserts an audit trail into `unsubscribe_records` with current timestamp.
  3. Updates interaction tracking in `contact_activity`.
  4. Immediately suppresses the email from all current and future campaign batches.
- **Example cURL:**
  ```bash
  curl -X POST https://<BM_DOMAIN>/api/contact/unsubscribe \
    -H "x-api-key: <API_KEY>" \
    -H "Content-Type: application/json" \
    -d '{"email": "prospect@example.com"}'
  ```

---

## 24. OUTBOUND DELIVERABILITY, PER-DOMAIN HELO/EHLO (FCrDNS), HEADER PRIVACY & DKIM

### A. Per-Domain Dedicated IP & FCrDNS (HELO/EHLO + PTR Alignment)
* **Routing Mechanism:** `sender_dependent_default_transport_maps = proxy:pgsql:/etc/postfix/sql/pgsql_sender_transport_maps.cf` queries `bm_domain_smtp_transport` (`WHERE domain = '@<domain>' AND atype = 'relay' AND smtp_name NOT LIKE '%%_DISABLED_%%'`).
* **Transport Definition (`/opt/billionmail/conf/postfix/master.cf`):** Each sending domain uses an isolated Unix `smtp` transport (`smtp_bind_ip_<ip>_<domain>`) with three required overrides:
  ```text
  smtp_bind_ip_77_90_32_173_reachline_shop unix - - n - - smtp
      -o smtp_bind_address=77.90.32.173
      -o smtp_helo_name=mail.reachline.shop
      -o syslog_name=postfix-77-90-32-173
  ```
* **Closed-Loop FCrDNS Requirement:** Every outbound IP must satisfy full Forward-Confirmed Reverse DNS:
  1. `smtp_bind_address` sends from `<IP>`
  2. `smtp_helo_name` announces `<helo_host>` (e.g. `mail.<domain>` or `send.<domain>`)
  3. PTR record (`dig -x <IP> +short`) resolves to `<helo_host>.`
  4. Forward DNS `A` record (`dig +short A <helo_host>`) resolves back to `<IP>`
* **Watch Out for `config_manager.go` Regenerations:** `core/internal/service/multi_ip_domain/config_manager.go` (`updateMasterCf`) writes `-o smtp_helo_name=<domain>` if it regenerates the marker block in `master.cf`, whereas production `master.cf` uses `mail.<domain>` (or `send.<domain>`) to match provider PTRs. Always verify `master.cf` after modifying multi-IP domain mappings and run `docker exec billionmail-postfix-billionmail-1 postfix reload`.
* **Cosmetic UI Red Icon (`bm_multi_ip_domain.status`):** A red indicator next to `Dedicated IP` in the Domain UI (`status = 'failed'` in `bm_multi_ip_domain`, or `SSL: Not Set`) does **not** affect outbound routing as long as `bm_domain_smtp_transport` contains the `relay` row and `master.cf` has the matching `smtp_bind_address` + `smtp_helo_name`.

### B. Outbound Header Privacy & Internal Hop Stripping (`smtp_header_checks`)
* **Problem:** Postfix stamps `myhostname = mail.b2bprosperity.com` and internal Docker/submission client IPs (e.g. `Received: from localhost (unknown [172.66.1.7]) by mail.b2bprosperity.com`) on the first `Received:` header, exposing shared multi-tenant infrastructure across all isolated domains.
* **Enforced Solution:**
  * `/opt/billionmail/conf/postfix/main.cf` (under `# Header checks & Outbound Privacy`):
    ```ini
    smtp_header_checks = pcre:/etc/postfix/conf/smtp_header_checks
    ```
  * `/opt/billionmail/conf/postfix/conf/smtp_header_checks` strips internal submission hops (`by mail.b2bprosperity.com`, `from localhost`, `with ESMTPSA`) and client/Rspamd fingerprint headers (`User-Agent`, `X-Mailer`, `X-Originating-IP`, `X-Forward`, `X-Enigmail`, `X-Rspamd-Server`, `X-Rspamd-Queue-Id`).
* **CRITICAL `core` Startup Trap (`fix.go`):** On `billionmail-core` startup, `core/internal/service/mail_service/fix.go` strips any existing `smtp_header_checks` / `lmtp_header_checks` / `mail_name` lines from `conf/postfix/main.cf` and only re-inserts `smtp_header_checks = pcre:/etc/postfix/conf/header_checks` if `compatibility_level` is present in `main.cf`. Since `main.cf` omits `compatibility_level`, restarting `billionmail-core` removes `smtp_header_checks` from `main.cf`! Always re-verify after restarting `billionmail-core` (and reload Postfix if missing).
* **Verification & Persistence Check:** Because `smtp_header_checks` is applied strictly on the outbound `smtp` client, receivers only see the clean domain hop (`Received: from mail.<domain> ([<IP>])`). After any `main.cf` edit, `billionmail-core` restart, or UI Postfix config update, verify it remains active:
  ```bash
  docker exec billionmail-postfix-billionmail-1 postconf -n smtp_header_checks
  ```

### C. 2048-Bit DKIM Keys & Rspamd Container Permissions
* **Key Strength Standard:** Legacy 1024-bit RSA DKIM keys are deprecated by Gmail and Yahoo. New/upgraded domains should use **2048-bit** keys (`392`-char base64 `p=` payload):
  ```bash
  docker exec billionmail-rspamd-billionmail-1 rspamadm dkim_keygen -b 2048 -s default -d <domain> -k /var/lib/rspamd/dkim/<domain>/default.private.2048
  ```
* **CRITICAL File Permission Trap (`1000:1000`):** The `billionmail-rspamd-billionmail-1` process runs as UID/GID `1000:1000`, **not `root`**. If a `default.private` key is created or replaced as `root:root` with `0600` permissions, Rspamd cannot read the key and **silently transmits emails unsigned** (`dkim=none` / `dkim=unknown` at Gmail/Yahoo/M365) without throwing a Postfix bounce!
* **Mandatory Fix After Any Key Generation/Replacement:**
  ```bash
  chown 1000:1000 /opt/billionmail/rspamd-data/dkim/<domain>/default.private
  chmod 644 /opt/billionmail/rspamd-data/dkim/<domain>/default.private
  docker restart billionmail-rspamd-billionmail-1
  ```

### D. DMARC, MIME Formatting & Provider Behavior
* **DMARC Warmup Policy:** Use `v=DMARC1; p=none; rua=mailto:dmarc@<domain>` while warming new domains; tighten to `p=quarantine` only after engagement/reputation is established.
* **MIME & Client Headers:** Always send `multipart/alternative` (both `text/plain` and clean HTML) with standard client headers (`Reply-To`, `Accept-Language: en-US, en`, `Content-Language: en-US`). Single-part `text/plain` messages or automated seed-test strings (e.g. `"This is a test email 1 2 3 with code: ..."`) trigger Bayesian spam classification on Gmail/Workspace and Yahoo/AOL even with 100% passing SPF, 2048-bit DKIM, DMARC, and FCrDNS.
* **Microsoft Consumer (`S3150`) vs. Microsoft 365 Business:** Datacenter subnets (e.g. `77.90.32.0/24`, AS12586 GHOSTnet GmbH) may encounter Microsoft Consumer network blocks (`550 5.7.1 ... S3150` on `@outlook.com` / `@hotmail.com`) while simultaneously inboxing cleanly (`SCL: 1`, `SFV: NSPM`, `dest: I`) on Microsoft 365 Business tenants, Zoho, ProtonMail, and GMX.

### 24C. ADDENDUM 2026-12-05 (header_checks strip recurred + guard)
- 2026-12-05 19:31 UTC: a billionmail-core restart (expiry-feature deploy recreate) re-ran fix.go and stripped smtp_header_checks from main.cf again (main.cf mtime 19:34 UTC); a 21:02 UTC test mail leaked the "by mail.b2bprosperity.com" Received hop. Line restored in main.cf (points to pcre:/etc/postfix/conf/smtp_header_checks; rules verified vs the leaked header via postmap -> IGNORE) + postfix reload; postconf -n confirms live.
- The same strip rules were also merged into the stock conf/header_checks file (marker MERGED-STRIP-RULES-20261205), so the fix.go fallback path (which points at header_checks) strips correctly too if it ever re-inserts.
- Durability: root cron "headerfix-guard" (every 15 min) re-appends the smtp_header_checks line + reloads postfix if the line is missing from main.cf. compatibility_level was deliberately NOT added: it flips Postfix 3.7 compat defaults and makes fix.go set mail_name = PostBillionMail. After ANY core restart, still spot-check: postconf -n smtp_header_checks.

### 24D. ADDENDUM 2026-12-05 (fix.go code patch — header strip is now permanent)
- Patched /opt/billionmail/core/internal/service/mail_service/fix.go (build tree only): FixPostfixMainConfig no longer skips/removes an existing smtp_header_checks row from main.cf on startup. Minimal 2-line diff (condition + comment); lmtp_header_checks / mail_name handling and the compatibility_level branch are UNCHANGED; compatibility_level still NOT added to main.cf. Backup: fix.go.bak-pre-headerfix-20261205 beside the file; main.cf snapshot main.cf.bak-pre-headerfixcode-20261205.
- Build: golang:1.23 container, persistent caches (/root/gocache), GOPROXY + GOSUMDB=off, -p 2, GOMEMLIMIT=3500MiB, one container, 23:13-23:45 UTC (slow: HDD at load ~16-20; link step utime verified growing). BUILD_EXIT=0.
- Deploy: rollback binary /opt/billionmail/core/billionmail.bak-pre-headerfix-20261205; rename-swap + docker compose up -d --force-recreate core-billionmail (started 23:51:53 UTC).
- ACID TEST PASS with clean attribution: fix.go rewrote main.cf at 23:54:27 UTC during that startup and smtp_header_checks SURVIVED (grep count=1; postconf -n at 23:55:34 UTC returns pcre:/etc/postfix/conf/smtp_header_checks) — checked BEFORE the 00:00 UTC headerfix-guard tick, so survival is from the code, not the guard. The guard cron STAYS in place as belt-and-braces.
- Live proof: two 587-STARTTLS submissions as all_replies@b2bprosperity.com to Gmail, delivered 00:16:08 / 00:16:23 UTC Dec 6 — originals show NO from-localhost hop, NO ESMTPA, NO inner by-mail.b2bprosperity.com Received line (only Googles outer connecting-server line).
- Note: a core restart earlier that evening (~23:03 UTC, pre-patch) stripped the line again and the guard restored it — that was the last strip. After any FUTURE core restart the line should now survive on its own; still spot-check postconf per 24B.


---

## 25. ADDENDUM 2026-12-15 — EMPIRICAL DELIVERABILITY & MULTI-PROVIDER INBOXING RUNBOOK (M365, GOOGLE WORKSPACE, ZOHO, YANDEX)

Verified via controlled multi-IP experiments on `5.230.29.58` (`77.90.32.4` / `send.crimsonreelzone.com`, cross-benchmarked against `77.90.32.2`, `77.90.32.53`, `77.90.32.188`, and external Contabo IP `130.185.119.6`) across Mailreach, EmailToolHub, and Unspam.

### 25A. Hardened Onboarding Checklist for a Dedicated BillionMail IP (`77.90.32.X`)

This exact setup outperformed every other tested BillionMail IP, achieving **87.5% Microsoft Office 365 Business (7/8 Mailreach)**, **100% Zoho (3/3)**, and **100% Yandex (2/2)** on day 1 of a fresh sending subdomain (`send.crimsonreelzone.com` on `77.90.32.4`):

1. **Strict 4-Way FCrDNS + DNS Alignment:**
   - **PTR (VPS panel):** `<IP>` -> `<helo_host>` (e.g. `send.crimsonreelzone.com`)
   - **`A` (`<helo_host>`):** `<IP>` (Cloudflare DNS-only / grey cloud; no `AAAA` record since `inet_protocols = ipv4`)
   - **`MX` (`<sending_domain>`):** `10 <helo_host>.`
   - **Sending `SPF` (`TXT` on `<sending_domain>`):** `v=spf1 ip4:<IP> -all` (strict `-all`, avoid `+a +mx` bloat used on older BM domains)
   - **HELO `SPF` (`TXT` on `<helo_host>`):** `v=spf1 ip4:<IP> -all` (satisfies RFC 7208 HELO SPF checks — missing across default BM fleet)
   - **Enforced `DMARC` (`TXT` on `_dmarc.<root_domain>`):**
     `v=DMARC1; p=quarantine; pct=100; adkim=r; aspf=r; rua=mailto:dmarc@<root_domain>`
     - *Empirical proof:* upgrading DMARC from `p=none` to `p=quarantine` directly flipped Zoho on `77.90.32.0/24` from **0/3** (`77.90.32.2`, `p=none`) to **9/9 (100% Inbox)** (`77.90.32.4`, `.53`, `.188`, all `p=quarantine`).
2. **CRITICAL TRAP — BillionMail Core Auto-Overwrites DKIM Keys If `default.pub` Is Missing:**
   - When inserting a new domain into Postgres `domain` without `default.pub` in `/opt/billionmail/rspamd-data/dkim/<domain>/`, `billionmail-core` automatically regenerates `default.private` + `default.pub` ~30-60s later, silently breaking any public key already published in DNS (`dkim=fail` -> 0/18 Inbox across M365 & Google!).
   - **Mandatory verification before testing:** Always extract the DNS public key directly from the live `default.private` *after* both `default.private` and `default.pub` exist, set `chmod 644` (so non-root Rspamd can read it), reload Rspamd (`docker exec billionmail-rspamd-billionmail-1 kill -HUP 1`), and verify `DNS_PUB == PRIV_PUB` cryptographically:
     ```bash
     DNS_PUB=$(dig +tcp +short TXT default._domainkey.<domain> @8.8.8.8 | tr -d '" ' | sed 's/.*p=//')
     PRIV_PUB=$(openssl rsa -in /opt/billionmail/rspamd-data/dkim/<domain>/default.private -pubout 2>/dev/null | grep -v "PUBLIC KEY" | tr -d "\n")
     [ "$DNS_PUB" = "$PRIV_PUB" ] && echo "EXACT MATCH" || echo "KEY MISMATCH!"
     ```
   - **Global `From` Oversigning (applied 2026-12-15):** `/opt/billionmail/conf/rspamd/local.d/dkim_signing.conf` now starts with `sign_headers = "from:from:sender:reply-to:..."` so all Rspamd-signed domains oversign `From`.
3. **Dedicated Transport & Inbound Sender Address Verification (SAV):**
   - Append transport in `/opt/billionmail/conf/postfix/master.cf`:
     ```text
     smtp_bind_ip_77_90_32_<X>_<slug> unix - - n - - smtp -o smtp_bind_address=77.90.32.<X> -o smtp_helo_name=<helo_host> -o syslog_name=postfix-77-90-32-<X>
     ```
   - Register `domain`, `bm_domain_smtp_transport` (`atype='relay'`, `domain='@<sending_domain>'`), and real mailboxes (`support@`, `info@`, `postmaster@`, `abuse@`, `dmarc@`, `unsubscribe@` with `maildir='<username>/'`) in Postgres.
   - Verify live on port 25: real sender returns `250 2.1.5 Ok`; random nonexistent probe returns `550 5.1.1 User unknown in virtual mailbox table`.
4. **Per-Domain Port 25 STARTTLS SNI Certificate (`vmail_ssl.map`):**
   - Out of 245 active domains on this VPS, 242+ had no entry in `vmail_ssl.map` and presented mismatched `CN=mail.b2bprosperity.com` on port 25 STARTTLS.
   - Issue a matching Let's Encrypt cert via `/root/.acme.sh/acme.sh` (already configured with `dns_cf` Cloudflare DNS-01):
     ```bash
     /root/.acme.sh/acme.sh --issue --dns dns_cf -d <helo_host> --server letsencrypt --dnssleep 15
     mkdir -p /opt/billionmail/ssl/<helo_host>
     /root/.acme.sh/acme.sh --install-cert -d <helo_host> --ecc \
       --fullchain-file /opt/billionmail/ssl/<helo_host>/fullchain.pem \
       --key-file /opt/billionmail/ssl/<helo_host>/privkey.pem
     chmod 644 /opt/billionmail/ssl/<helo_host>/*.pem
     # Always ensure a trailing newline in vmail_ssl.map before appending!
     printf "\n%s /etc/ssl/mail/%s/privkey.pem /etc/ssl/mail/%s/fullchain.pem\n" \
       "<helo_host>" "<helo_host>" "<helo_host>" >> /opt/billionmail/conf/postfix/conf/vmail_ssl.map
     docker exec billionmail-postfix-billionmail-1 postmap -F hash:/etc/postfix/conf/vmail_ssl.map
     docker exec billionmail-postfix-billionmail-1 postfix reload
     ```
   - Verify: `echo | openssl s_client -starttls smtp -connect <IP>:25 -servername <helo_host> 2>/dev/null | grep subject=` -> `subject=CN=<helo_host>`.
5. **Proven Message / MIME Template (V9):**
   - Brand-aligned `From:` (`Brand Support <support@domain>`) + explicit DKIM-signed `Reply-To:`
   - Valid local timezone `Date:` (`email.utils.formatdate(localtime=True)`, NEVER `-0000`)
   - `multipart/alternative` with `cte="7bit"` plain text + `cte="quoted-printable"` minimal HTML (NEVER Python `MIMEText(..., "utf-8")` `base64` plain text)
   - Unique per-recipient subject (never identical broadcast, never fake `Re:` without `In-Reply-To`, never put `mlrch-...`/`it-...` tracking codes in Subject — footer only!)

### 25B. Empirical 5-IP Benchmark Matrix (Same V9 Script Across All IPs)

| IP / Domain | Setup | Gmail | Google Workspace | Office 365 Business | Zoho | Yandex | Yahoo/AOL |
|---|---|---:|---:|---:|---:|---:|---:|
| **`77.90.32.4`** (`send.crimsonreelzone.com`) | **Hardened 25A (V9)** | 0% (0/5 ETH, 0/6 MR) | 0% (0/4 active MR) | **87.5%** (7/8 MR) | **100%** (3/3) | **100%** (2/2) | 0% |
| `77.90.32.2` (`commissionclients.com`) | Default BM (`p=none`, `~all`) | 0% (0/5 ETH) | 0% (0/4 active MR) | **100%** (8/8 MR w/ 1-line note) | 0% (0/3) | 0% (0/2) | 0% |
| `77.90.32.53` (`ownhq.shop`) | Default BM (`p=quarantine`, `~all`) | 0% (0/5 ETH) | — | — | **100%** (3/3) | 0% (0/2) | 0% |
| `77.90.32.188` (`replypro.shop`) | Default BM (`p=quarantine`, `~all`) | 0% (0/5 ETH) | — | — | **100%** (3/3) | 0% (0/2) | 0% |
| External Contabo `130.185.119.6` (`crimsonreelzone.com`) | Identical V9 | **100%** (5/5 ETH, 6/6 MR) | **75%** (6/8 MR) | 0% (0/8 MR, `uceprotect-L3`) | 0% (0/3) | 0% (0/2) | 0% |

### 25C. Fleet Audit (Last 50,000 Log Lines, 244 Active IPs) & Production Routing Rules

- **Fleet Health Snapshot (`2026-12-15`):** `1,764` sent vs `1,826` failed/deferred (`211` bounced, `1,615` deferred).
  - **Microsoft 365 Business:** `643` sent / `61` fail (`91%` accepted — strongest channel on `77.90.32.0/24`).
  - **Comcast:** `0` sent / `372` rejected (`BL000010` — **Cloudmark CSI** listings confirmed on `.2`, `.188`, etc., which also filter Yahoo/AOL).
  - **Outlook/Hotmail Consumer:** `0` sent / `6` bounced (`550 5.7.1 S3150` network blocklist).
  - **Google (Gmail / Workspace):** **0% Inbox across all 4 tested IPs in `77.90.32.0/24` (`.2`, `.4`, `.53`, `.188`)** even with a byte-for-byte identical setup to Contabo (`100% Gmail + 75% Workspace`). Root cause confirmed in logs: active `.shop` domains sharing `77.90.32.0/24` (`ownbdr.shop`, `b2borbit.shop`, `leadhq.shop`, `ownleads.shop`, `coldsales.shop`, `reachloop.shop`, etc.) are listed on **`dbl.spamhaus.org`** (`602` DNSBL rejections) and triggering Google `550-5.7.1 very low reputation` blocks — poisoning Google's `/24` subnet reputation.
- **Recommended Production Routing (MX-Based Provider Split):**
  - **Google MX (`*.google.com` / `*.googlemail.com`)** -> route via a clean quiet IP outside `77.90.32.0/24` (e.g. `130.185.119.6`: **100% Gmail + 75% Google Workspace Business**)
  - **Microsoft 365 Business (`*.mail.protection.outlook.com`), Zoho (`*.zoho.*`), Yandex (`*.yandex.*`)** -> route via hardened BillionMail IP (`77.90.32.4`: **87.5% M365 Business + 100% Zoho + 100% Yandex**)
- **Fleet Remediation Checklist on `5.230.29.58`:**
  1. Disable all Spamhaus-DBL-listed `.shop` domains in `bm_domain_smtp_transport` (`_DISABLED_dbl`) and pause their sending immediately.
  2. Purge permanently over-quota Gmail deferrals from the Postfix queue (`postsuper -d`) to stop hammering Google with repeated `452 4.2.2` retries.
  3. After DBL domains are paused, submit Cloudmark CSI reset requests (`https://csi.cloudmark.com/reset-request/?ip=77.90.32.X`) for affected IPs.

---

## 26. ADDENDUM 2026-12-19 — COMPLETE DELIVERABILITY PLAYBOOK (POSTFIX, DKIM, DNS, IP/SUBNET, HEADERS & CONTROLLED PROOFS)

This addendum consolidates every empirically verified configuration across **Postfix**, **Rspamd/OpenDKIM**, **DNS**, **IP/Subnet/ASN selection**, **Domain/TLD selection**, and **Message Headers/MIME**, backed by controlled side-by-side tests run on **2026-12-19** across **Mailreach**, **GMass**, **EmailToolHub**, and **Unspam**.

---

### 26A. Complete Empirical Benchmark Matrix (2026-12-19)

| Server / IP | Subnet (`/24`) & ASN | Domain & TLD | Google Workspace | Gmail Personal | Microsoft 365 Business | Zoho Mail | Yandex | Yahoo / AOL | Outlook / Hotmail Consumer |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| **BillionMail `5.230.29.58`** | `5.230.29.0/24` (Clean, GHOSTnet `AS12586`) | `b2bprosperity.com` (7-mo `.com`) | **100%** (7/7 MR, 7/7 GMass) | **100%** (6/6 MR, 8/8 GMass, 5/5 ETH) | **100%** (8/8 MR) | **82%** (2/3 ETH) | **100%** (2/2 ETH) | 0% (Spam) | Bounced (`S3150`) |
| **BillionMail `5.230.29.58`** | `5.230.29.0/24` (Clean, `AS12586`) | `notify.outboundpro.shop` (new sub of cold `.shop`) | **43%** (3/7 GMass; 0/1 Unspam) | **12.5%–80%** (1/8 GMass, 0/5 ETH, **4/5 Unspam**) | **100%** (1/1 Unspam `SCL:1`) | **100% EU** (1/1 Unspam) / `452` no-SAV | **50%** (1/2 ETH) | 0% (Spam/`421`) | Bounced (`S3150`) |
| **BillionMail `77.90.32.4`** | `77.90.32.0/24` (Burned `/24`, `AS12586`) | `send.crimsonreelzone.com` (clean `.com` sub) | **0%** (0/2 MR) | **0%** (0/6 MR, 0/5 ETH) | **100%** (8/8 MR) | **100%** (3/3 ETH) | **100%** (2/2 ETH) | 0% (Spam) | Bounced (`S3150`) |
| **BillionMail `77.90.32.40`** | `77.90.32.0/24` (`AS12586`) | `moe-scale.com` (`.com`) | **0%** (0/7 GMass) | **0%** (0/8 GMass) | — | — | — | — | — |
| **BillionMail `77.90.32.28`** | `77.90.32.0/24` (`AS12586`) | `outboundpro.shop` (`.shop`) | **0%** (0/7 GMass) | **0%** (0/8 GMass) | — | — | — | — | — |
| **BillionMail `77.90.32.68`, `.118`, `.179`, `.252`** | `77.90.32.0/24` (`AS12586`) | `owncraft.shop`, `airesh.shop`, `reachmesh.shop`, `coldkit.shop` | **0%** (`550 5.7.1` hard bounce) | **0%** (`550 5.7.1` hard bounce) | — | — | — | — | — |
| **Contabo `130.185.119.6`** | `130.185.119.0/24` (Quiet `/24`, `AS51167`) | `crimsonreelzone.com` (`.com`) | **100%** (7/7 MR) | **100%** (6/6 MR, 4/5 ETH) | **0%** (`SCL:5` cold ASN) | 0% | 0% | 0% | 0% (Spam) |

**Reference Live Reports (2026-12-19):**
- `5.230.29.58` (`b2bprosperity.com`, Mailreach): `https://spamchecker.mailreach.co/tests/8030113304854e` (**21/21 = 100% Inbox** across Workspace 7/7, Gmail 6/6, M365 Business 8/8)
- `5.230.29.58` (`notify.outboundpro.shop`, Unspam): `https://unspam.email/inbox-test/it-dpg49qgPrh-662` (**6/9 delivered Inbox**: M365 Business Inbox `SCL:1`/`compauth=pass reason=100`, 4/5 Gmail Inbox, Zoho EU Inbox; Workspace & ProtonMail Spam; 100% green SPF/DKIM/DMARC/RBL)
- `77.90.32.4` (`send.crimsonreelzone.com`, Mailreach): `https://spamchecker.mailreach.co/tests/b2d1c79de4deb15` (**8/8 = 100% M365 Business**, 0% Google)
- `130.185.119.6` (`crimsonreelzone.com`, Mailreach): `https://spamchecker.mailreach.co/tests/aca66186fe9` (**13/13 = 100% Google** Workspace 7/7 + Gmail 6/6, 0% M365)

---

### 26B. The 3-Layer Reputation Law (Proven Beyond Doubt)

Inboxing B2B email (Google Workspace + Microsoft 365 Business + Zoho) requires **all three layers** to be clean simultaneously:

1. **Layer 1 — ASN Reputation (Microsoft 365 Gatekeeper):**
   - **GHOSTnet GmbH (`AS12586`, this VPS)** is trusted by **Microsoft Office 365 Business** (**8/8 = 100% Inbox** on both `5.230.29.58` and `77.90.32.4`).
   - Budget VPS networks like **Contabo (`AS51167`)** score `SCL:5` / Spam on cold M365 Business even with `compauth=pass reason=100` and clean RBLs.
   - Note: Microsoft **Consumer** (`@outlook.com` / `@hotmail.com`) blocks GHOSTnet (`AS12586`) with `550 5.7.1 S3150`, which does **not** affect Microsoft 365 Business tenants.
2. **Layer 2 — `/24` Subnet Cleanliness (Google Gatekeeper):**
   - `5.230.29.58` (`5.230.29.0/24`) and `77.90.32.x` (`77.90.32.0/24`) run on the **exact same VPS, Postfix, Rspamd, and ASN**.
   - `5.230.29.58` hit **100% Google** (15/15 GMass, 13/13 Mailreach, 5/5 EmailToolHub), whereas **10/10 IPs** across `77.90.32.0/24` hit **0% Google** (6 Spam, 4 SMTP `550 5.7.1` hard-bounced) — proving Google scores `/24` neighborhood reputation aggressively when sibling IPs share Spamhaus-DBL-listed `.shop` cold-mail domains.
   - **Pre-buy `/24` Rule:** Before using any IP for Google sending, sample 30 neighbor PTRs in its `/24`. Healthy `/24`: low mail-PTR density (`<20%`), zero `.shop`/`.xyz`/`.online` cold-mail farms, zero `dbl.spamhaus.org` neighbors.
3. **Layer 3 — Domain TLD, Age & Root History (Cross-ESP Multiplier):**
   - Controlled A/B test on the **exact same clean IP (`5.230.29.58`)** with identical headers and stricter auth (`-all`, 2048-bit DKIM, `p=quarantine`):
     - `outboundpro.shop` on burned `77.90.32.28` -> **0/15 (0%) GMass**
     - `notify.outboundpro.shop` on clean `5.230.29.58` -> **4/15 (27%) GMass** (0/5 ETH Gmail, 1/2 Yandex)
     - `b2bprosperity.com` (7-month `.com`) on clean `5.230.29.58` -> **15/15 (100%) GMass**, **21/21 (100%) Mailreach**, **5/5 ETH Gmail**, **2/3 Zoho**, **2/2 Yandex**
   - **Rule:** Never put high-value B2B Google outreach on `.shop` domains or subdomains of burned cold-mail root domains. Use aged `.com` / `.io` / `.co` / `.org` domains (30+ days old minimum; 3–6+ months ideal) with clean root history.

---

### 26C. Exact Winning Postfix Configuration

#### 1. BillionMail Multi-IP Postfix (`/opt/billionmail/conf/postfix/main.cf`)
Key required directives (verified live on `5.230.29.58`):
```ini
# Identity & IPv4-only delivery (prevents IPv6 SPF mismatch on Google)
myhostname = mail.b2bprosperity.com
myorigin = mail.b2bprosperity.com
mydestination = localhost, $myhostname
inet_interfaces = all
inet_protocols = ipv4

# Per-sender IP routing (via Postgres bm_domain_smtp_transport)
sender_dependent_default_transport_maps = proxy:pgsql:/etc/postfix/sql/pgsql_sender_transport_maps.cf
default_transport = smtp_safe_default

# Inbound virtual domains & mailboxes (required for Receiver SAV / Zoho)
virtual_mailbox_domains = proxy:pgsql:/etc/postfix/sql/pgsql_virtual_domains_maps.cf
virtual_alias_maps = proxy:pgsql:/etc/postfix/sql/pgsql_virtual_alias_maps.cf, proxy:pgsql:/etc/postfix/sql/pgsql_virtual_alias_domain_catchall_maps.cf, proxy:pgsql:/etc/postfix/sql/pgsql_virtual_alias_domain_mailbox_maps.cf
virtual_mailbox_maps = proxy:pgsql:/etc/postfix/sql/pgsql_virtual_mailbox_maps.cf, proxy:pgsql:/etc/postfix/sql/pgsql_virtual_alias_domain_catchall_maps.cf
virtual_transport = lmtp:inet:127.0.0.1:26

# Rspamd DKIM milter (both SMTP and local sendmail submission)
smtpd_milters = inet:127.0.0.1:11332
non_smtpd_milters = inet:127.0.0.1:11332
milter_protocol = 6
milter_default_action = accept

# Inbound SNI TLS & Outbound TLS >= 1.2
smtpd_tls_cert_file = /etc/ssl/mail/mail.b2bprosperity.com/fullchain.pem
smtpd_tls_key_file = /etc/ssl/mail/mail.b2bprosperity.com/privkey.pem
smtpd_tls_security_level = may
tls_server_sni_maps = hash:/etc/postfix/conf/vmail_ssl.map
smtp_tls_security_level = may
smtp_tls_protocols = >=TLSv1.2
smtp_tls_ciphers = medium
smtp_tls_CApath = /etc/ssl/certs
smtp_tls_loglevel = 1

# Outbound privacy header stripping (RE-VERIFY after every billionmail-core restart!)
smtp_header_checks = pcre:/etc/postfix/conf/smtp_header_checks

# Queue hygiene (avoid multi-day retry pileups)
bounce_queue_lifetime = 2h
maximal_queue_lifetime = 1d
```

#### 2. Per-IP Transport Binding (`/opt/billionmail/conf/postfix/master.cf`)
Every dedicated IP/domain MUST bind its exact IP, matching HELO (`== PTR`), IPv4 preference, and dedicated syslog tag:
```ini
smtp_bind_ip_5_230_29_58_b2bprosperity_com unix - - n - - smtp
    -o smtp_bind_address=5.230.29.58
    -o smtp_helo_name=mail.b2bprosperity.com
    -o smtp_address_preference=ipv4
    -o syslog_name=postfix-5-230-29-58
```

#### 3. Outbound Header Privacy (`/opt/billionmail/conf/postfix/conf/smtp_header_checks`)
```pcre
/^\s*Received:\s+from.*with\s+ESMTPSA/                 IGNORE
/^Received:.*by mail\.b2bprosperity\.com/              IGNORE
/^Received:.*from localhost/                            IGNORE
/^\s*User-Agent:/                                      IGNORE
/^\s*X-Mailer:/                                        IGNORE
/^\s*X-Originating-IP:/                                IGNORE
/^\s*X-Forward:/                                       IGNORE
/^\s*X-Enigmail:/                                      IGNORE
/^\s*X-Rspamd-Server:/                                 IGNORE
/^\s*X-Rspamd-Queue-Id:/                               IGNORE
```
> **TRAP:** Restarting `billionmail-core` triggers `fix.go`, which strips `smtp_header_checks` from `main.cf` and can reset `from:from:` in Rspamd `dkim_signing.conf`. Always re-verify both after any container restart!

#### 4. Per-Domain Port 25 STARTTLS SNI Certs (`/opt/billionmail/conf/postfix/conf/vmail_ssl.map`)
Format (MUST end with a trailing newline before appending a new domain!):
```text
mail.<domain> /etc/ssl/mail/mail.<domain>/privkey.pem /etc/ssl/mail/mail.<domain>/fullchain.pem
```
Rebuild & reload after editing:
```bash
docker exec billionmail-postfix-billionmail-1 postmap -F hash:/etc/postfix/conf/vmail_ssl.map
docker exec billionmail-postfix-billionmail-1 postfix reload
```

#### 5. Standalone Postfix + OpenDKIM (Reference Clean Single-IP Setup, e.g., Contabo `130.185.119.6`)
- `inet_protocols = ipv4` and `smtp_address_preference = ipv4`
- `myhostname = mail.<domain>`, `smtp_helo_name = mail.<domain>`, `myorigin = <domain>`
- `virtual_alias_domains = <domain>`, `virtual_alias_maps = hash:/etc/postfix/virtual` mapping `support@`, `info@`, `postmaster@`, `abuse@`, `dmarc@` -> **`root@localhost`** (NEVER bare `root`).
- OpenDKIM (`/etc/opendkim.conf`):
  - `Canonicalization relaxed/relaxed` (NEVER `relaxed/simple`)
  - `SignHeaders From,To,Subject,Date,Message-ID,Reply-To,MIME-Version,Content-Type`
  - `OversignHeaders From`
  - `Syslog yes`, `SyslogSuccess yes`, `LogWhy yes`

---

### 26D. Exact Winning Rspamd DKIM Setup (`/opt/billionmail/conf/rspamd/local.d/dkim_signing.conf`)

1. **Header Signing & `From` Oversigning:**
   ```ucl
   sign_headers = "from:from:sender:reply-to:subject:date:message-id:to:cc:mime-version:content-type:content-transfer-encoding:content-language:resent-to:resent-cc:resent-from:resent-sender:resent-message-id:in-reply-to:references:list-id:list-help:list-owner:list-unsubscribe:list-subscribe:list-post:list-unsubscribe-post:disposition-notification-to:disposition-notification-options:original-recipient:openpgp:autocrypt";
   use_esld = false;
   ```
2. **2048-Bit RSA Keys Only** (`392`-char base64 `p=`, prefix `MIIBIj...`; replace any legacy 1024-bit `MIGfMA...` keys).
3. **UID/GID Ownership Trap:** Keys in `/opt/billionmail/rspamd-data/dkim/<domain>/default.private` MUST be owned by `1000:1000` (`chmod 640` or `644`). Root-owned `0600` keys cause Rspamd to silently skip signing (`dkim=none`).
4. **Core Key-Overwrite Trap:** When inserting a new domain into BillionMail Postgres, wait ~60s for `billionmail-core` to finish generating `default.pub`/`default.private`, **then** extract the public key from the active `default.private` and publish THAT exact key to DNS (verifying `DNS_PUB == PRIV_PUB` via `openssl rsa -pubout`).

---

### 26E. Exact Winning DNS Setup (4-Way FCrDNS + Auth Alignment)

All four FCrDNS links MUST match identically for every sending IP:
```text
PTR (Host Panel):   <IP>            ->  mail.<domain>.
A Record (DNS):     mail.<domain>   ->  <IP>   (Cloudflare Proxied = OFF / DNS Only)
Postfix HELO:       smtp_helo_name  =   mail.<domain>
SPF (Root & HELO):  v=spf1 ip4:<IP> -all
```

Required DNS Records per Sending Domain:
| Type | Name | Value | Notes |
|---|---|---|---|
| `PTR` | `<IP>` (Host panel) | `mail.<domain>.` | Must match `A` and `smtp_helo_name` |
| `A` | `mail.<domain>` | `<IP>` | DNS Only (gray cloud), no stray `AAAA` |
| `MX` | `<domain>` | `10 mail.<domain>.` | Must accept inbound `RCPT TO` (`250 2.1.5 Ok`) for SAV |
| `TXT` | `<domain>` | `v=spf1 ip4:<IP> -all` | Use `-all` (strict); avoid unused `include:` bloat |
| `TXT` | `mail.<domain>` | `v=spf1 ip4:<IP> -all` | RFC 7208 HELO SPF check |
| `TXT` | `default._domainkey.<domain>` | `v=DKIM1; k=rsa; p=<2048-bit pub>` | Must cryptographically match `default.private` |
| `TXT` | `_dmarc.<domain>` | `v=DMARC1; p=quarantine; pct=100; adkim=r; aspf=r; rua=mailto:dmarc@<domain>` | `p=quarantine` unlocks Zoho + strengthens Google/M365 |
| `HTTPS` | `https://<domain>/` | Valid TLS + `HTTP 200 OK` | Never leave a dead `502` or expired cert |

---

### 26F. Exact Winning Email Headers & MIME Spec (V9 Standard)

Every outbound message (or deliverability test) MUST obey these empirically verified rules:

1. **`From:`** — Brand-aligned display name + deliverable address on the sending domain (e.g. `B2B Prosperity Support <support@b2bprosperity.com>`).
2. **`Reply-To:`** — Explicitly set to a real deliverable address on the same domain, and included in DKIM `h=`.
3. **`Date:`** — Valid **local timezone offset** (`+0100`, `-0500`, etc.) via `email.utils.format_datetime(datetime.now(tz))`. **NEVER** emit `-0000` (`formatdate(localtime=False)` — RFC 2822 unknown TZ triggers Gmail Spam).
4. **`Message-ID:`** — Single-line, domain-aligned: `<{unix_ts}.{12_hex}@{domain}>`.
5. **`Subject:`** — Unique per recipient (natural variation / reference ID). **NEVER** send identical broadcast subjects across seeds, **NEVER** fake `Re:` without real `In-Reply-To`/`References`, and **NEVER** put test tracking codes (`mlrch-...`, `it-...`) in the Subject line.
6. **MIME Structure & Transfer Encoding:**
   - `multipart/alternative` with **`text/plain` (`cte="7bit"`)** + minimal clean **`text/html` (`cte="quoted-printable"`)**.
   - **NEVER** use legacy Python `MIMEText(body, "plain", "utf-8")` (forces `Content-Transfer-Encoding: base64`, causing `MIME_BASE64_TEXT` spam penalties).
7. **Body Hygiene:** Zero links, zero tracking pixels, zero attachments on cold/warming IPs; tracking codes (for Mailreach/Unspam) belong cleanly in the Reference line or footer only; 1 recipient per message with `0.3s–2.0s` pacing jitter.

---

### 26G. Mandatory Pre-Flight & Post-Restart Verification Commands

Run before sending any campaign or after any `billionmail-core` / Postfix restart:
```bash
# 1. Verify queue is not backed up (54k backlog causes 6h+ delays and timeouts)
docker exec billionmail-postfix-billionmail-1 sh -c 'for q in incoming active deferred hold; do echo -n "$q: "; find /var/spool/postfix/$q -type f | wc -l; done'

# 2. Verify smtp_header_checks survived core restart
docker exec billionmail-postfix-billionmail-1 postconf -n smtp_header_checks

# 3. Verify Rspamd From-oversigning survived core restart
head -n 3 /opt/billionmail/conf/rspamd/local.d/dkim_signing.conf

# 4. Verify cryptographic match between local DKIM private key and live DNS TXT
DOM="b2bprosperity.com"
diff <(openssl rsa -in /opt/billionmail/rspamd-data/dkim/$DOM/default.private -pubout 2>/dev/null | grep -v -- '---' | tr -d '\n') \
     <(dig +short TXT default._domainkey.$DOM @8.8.8.8 | tr -d '"\n ' | sed -n 's/.*p=\([A-Za-z0-9+/=]*\).*/\1/p') \
  && echo "DKIM MATCH OK" || echo "DKIM MISMATCH!"

# 5. Verify Port 25 STARTTLS SNI certificate for mail.<domain>
echo | openssl s_client -starttls smtp -connect 5.230.29.58:25 -servername mail.b2bprosperity.com 2>/dev/null | grep -E 'subject=|issuer=|Verify return code'

# 6. Verify 4-way FCrDNS + SPF + DMARC
dig +short -x 5.230.29.58 @8.8.8.8
dig +short A mail.b2bprosperity.com @8.8.8.8
dig +short TXT b2bprosperity.com @8.8.8.8
dig +short TXT _dmarc.b2bprosperity.com @8.8.8.8
```

---

### 26H. Recommended Production Architecture Going Forward
- **Option 1 — MX-Based Split Routing (Immediate, Zero New Spend):**
  - Route **Google MX** (`*.google.com`, `*.googlemail.com`) through clean `/24` IPs (**`5.230.29.58`** = 100% Google + 100% M365, and/or **Contabo `130.185.119.6`** = 100% Google).
  - Route **Microsoft 365 Business** (`*.mail.protection.outlook.com`), **Zoho**, and **Yandex** through hardened `77.90.32.x` IPs with aged/clean `.com` domains (like `77.90.32.4`: **100% M365 Business + 100% Zoho + 100% Yandex**).
- **Option 2 — Fresh Clean Subnet on GHOSTnet (`AS12586`) + Aged `.com` Domains:**
  - Replace `77.90.32.0/24` with a clean GHOSTnet subnet (just like `5.230.29.58`, which hits **100% Google Workspace + 100% Microsoft 365 Business + 100% Gmail** simultaneously!) and populate it strictly with aged `.com`/`.co`/`.io` domains (NEVER bulk `.shop` domains).

### 26I. Live 245-IP Fleet Audit & Zero-Assumption Winning Diff (2026-12-19)

**Observed live on 100%-inboxing `5.230.29.58` (`b2bprosperity.com` — 21/21 Mailreach, 15/15 GMass, 5/5 ETH Gmail, 2/2 Yandex, 2/3 Zoho):**
- **Did NOT even have:** no apex `A` record / no HTTPS website, no HELO SPF record on `mail.b2bprosperity.com`, used `~all` SPF (not `-all`), no `List-Unsubscribe` header.
- **DID have:** clean `/24` IP (`5.230.29.58`), GHOSTnet `AS12586`, 7-month-old `.com` domain, **2048-bit RSA DKIM** (`MIIBIj...`), valid Let's Encrypt **Port 25 STARTTLS SNI cert** in `vmail_ssl.map` (`CN=mail.b2bprosperity.com`, `Verify return code: 0 (ok)`), DMARC `p=quarantine`, `inet_protocols = ipv4`, `smtp_header_checks`, Rspamd `from:from:` oversigning, and V9 message headers (no fake `Re:`, local TZ `Date:`, `Reply-To:`, `multipart/alternative` `7bit`/`quoted-printable`, unique subjects).

**245-Domain Live Fleet Audit (`5.230.29.58`, 2026-12-19):**
- **Already matching across fleet:** `inet_protocols = ipv4`, `smtp_header_checks` active, `247/247` `master.cf` transports have `smtp_bind_address` + `smtp_helo_name`, Rspamd `from:from:` oversigning active, `0` key permission errors, `0` missing from `dkim_signing.conf`, `20/20` sampled domains matched PTR + DNS DKIM + DMARC `p=quarantine`, `sending.go` uses `RFC1123Z` `Date:`, domain-aligned `Message-ID`, and `multipart/alternative` `quoted-printable`.
- **Observed differences vs `b2bprosperity.com` (not checked by BillionMail's 6 green UI badges):**
  1. **DKIM Key Size:** `240/245` domains are **1024-bit** (`5/245` are 2048-bit). *(Observed difference; not isolated in a standalone A/B test on `5.230.29.58`.)*
  2. **Port 25 SNI Certs (`vmail_ssl.map`):** Only `3/245` domains have SNI certs (`242/245` fall back to `mail.b2bprosperity.com`). *(Observed difference; not isolated in a standalone A/B test.)*
  3. **Active `email_tasks` (`888–935`):** Campaigns `930, 931, 934, 935` use fake `Re:` subjects **(A/B-proven to drop Gmail 100% -> 0% on Contabo)**; all 10 recent campaigns have `track_open = 1` & `track_click = 1` *(observed difference vs test emails; not yet A/B tested on `5.230.29.58`)*.

**Strictly A/B-Proven Levers (Verified Spam -> Inbox):**
1. Clean `/24` IP (`5.230.29.58` 100% Google vs `77.90.32.0/24` 0% across 10 IPs)
2. Trusted ASN for M365 (GHOSTnet `AS12586` 100% M365 Business vs Contabo `AS51167` 0%)
3. Aged `.com` vs `.shop` on identical clean IP `5.230.29.58` (`b2bprosperity.com` 15/15 GMass vs `notify.outboundpro.shop` 4/15)
4. DMARC `p=quarantine` vs `p=none` for Zoho (3/3 vs 0/3)
5. `inet_protocols = ipv4`, `relaxed/relaxed` 8-header + `From`-oversigned DKIM, local TZ `Date:` (not `-0000`), `7bit`/`quoted-printable` MIME (not `base64`), unique subjects, and **no fake `Re:`**

### 26J. ADDENDUM 2026-12-21 — DEDICATED GOOGLE DELIVERABILITY SKILL, `sending.go` A/B PROOF & OPS FIXES

> **Dedicated Playbook File:** See **`/opt/billionmail/GOOGLE_DELIVERABILITY_SKILL.md`** for the standalone, zero-assumption Google & Google Workspace deliverability skill (strictly separating **A/B-PROVEN** levers from **OBSERVED-ONLY** items).

**Controlled GMass A/B Proof on `5.230.29.58` (`all_replies@b2bprosperity.com`, 2026-12-21):**
| Variant | Variable Changed vs. Control | Gmail (8) | Workspace (7) | **Total Inbox** |
|---|---|---:|---:|---:|
| **Control (`B2B Prosperity Control`)** | Brand `From`, Python MIME (`7bit` + `Reply-To`), unique `#ref` subject + personalized body | **7/7** | **7/7** | **100% (14/14)** |
| **Test A (`B2B TestA MimeFP`)** | **ONLY** `sending.go` wire format (`=_frontier_`, `wrapFullHTML`, `quoted-printable` plain, no `Reply-To`, `+0000`) | **7/8** | **4/7** | **73% (11/15)** (-27%, Workspace 7/7 -> 4/7) |
| **Test C (`All Replies`, `#C...`)** | **ONLY** `From` display name changed to `All Replies` | **3/8** | **2/7** | **33% (5/15)** (-67%) |
| **Test B (`B2B TestB Identical`)** | **ONLY** identical static Subject (`Account update: verification complete`) + static `#48291` body + bare `To:` | **0/8** | **0/7** | **0% (0/15)** (-100% killer) |

**Operational Fixes Recorded (2026-12-21):**
- **`MaillogTail` logrotate deadlock** (`rotated file not ready yet` when stale `maillog_tail_offset > size(mail.log.1)`): fixed without restart via `UPDATE bm_options SET value='0' WHERE name='maillog_tail_offset'; UPDATE bm_options SET value='1' WHERE name='maillog_tail_source';` before `mail.log` crosses 5 MB.
- **Postgres 70–84% CPU loop (`UpdateTaskJoinMailstat`):** finalized 7 stale completed tasks (`676, 677, 679, 680, 682, 683` from Nov 30; `849` from Dec 13) stuck at `stats_finalized = 0`.
- **UI `password not found for <email>` (`sending.go:196`):** manually added mailboxes MUST set both `$1$` MD5-crypt `password` and `password_encode = hex(base64(plaintext))` (applied & verified on all 6 `send.crimsonreelzone.com` mailboxes).
- **UI template created:** `V9 Clean Inbox Test (GMass)` (`email_templates.id = 353`).

---

## 7. Verified Deployment Log (2026-12-21 — `sending.go` Patch Live & Proven)

Patched `/opt/billionmail/core/internal/service/mail_service/sending.go` (backup: `sending.go.bak-20261221030348`, binary backup: `/opt/billionmail/core/billionmail.bak-*`) and redeployed `billionmail-core`:
- Replaced hardcoded `=_frontier_<nano>` boundary with random `===============<18-hex>==`
- Auto-injects `Reply-To: <sender_email>` when absent
- Uses `7bit` transfer encoding for pure-ASCII `text/plain`
- Clean minimal `wrapFullHTML` wrapper (removed shared 242-`.shop` `<head>`/`Arial` boilerplate)

**Before vs. After Directly from BillionMail UI (`5.230.29.58`, `all_replies@b2bprosperity.com`):**
- **GMass (15 Google seeds):**
  - Before (`All Replies`, static copy, old `sending.go`): **2/14 Inbox (14%)** — 2/7 Gmail, **0/7 Workspace**
  - After (patched `sending.go`, `B2B Prosperity Control`, 14-name spintax Template #353): **13/14 Inbox (93%)** — **7/7 Gmail (100%)**, **6/6 native Google Workspace (100%)**, 0/1 Barracuda (`test@chromecompete.com`)
- **Unspam (15 multi-ESP seeds):**
  - Before (`it-NMGwFWYld9-787`): **5/14 reported Inbox (36%)** — **0/6 Gmail**, 0/1 Workspace
  - After (`it-uSD8E2PB9l-140`, `https://unspam.email/inbox-test/it-uSD8E2PB9l-140`): **9/14 reported Inbox (64%)** — **4/6 Gmail**, **Microsoft 365 Business (`SCL:1`)**, **Zoho Business**, **Zoho Consumer**, **ProtonMail**, **GMX** all Inbox, 0 blacklists *(note: `it-...` was placed in the Subject; placing it in the body footer avoids Google's test-token subject penalty)*.
- **Rspamd reload note:** Use `docker restart billionmail-rspamd-billionmail-1` (not only `HUP`) after editing `dkim_signing.conf` so `from:from:` oversigning activates cleanly.
