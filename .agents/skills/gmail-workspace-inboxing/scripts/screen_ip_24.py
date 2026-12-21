#!/usr/bin/env python3
"""Pre-send IP & /24 neighborhood screener predicting Google vs Microsoft 365 inbox risk.

Usage: screen_ip_24.py <IP1> [IP2 ...]
"""
import concurrent.futures
import subprocess
import sys


def dig_one(args):
    try:
        return subprocess.check_output(
            ["dig", "+short", "+time=2", "+tries=1"] + args,
            text=True,
            stderr=subprocess.DEVNULL,
        ).strip()
    except Exception:
        return ""


def screen_ip(ip: str):
    parts = ip.split(".")
    if len(parts) != 4:
        print(f"Invalid IPv4: {ip}", file=sys.stderr)
        return
    prefix = ".".join(parts[:3])
    rev = ".".join(reversed(parts))

    rbls = [
        "b.barracudacentral.org",
        "bl.spamcop.net",
        "dnsbl-1.uceprotect.net",
        "dnsbl-2.uceprotect.net",
        "dnsbl-3.uceprotect.net",
        "psbl.surriel.com",
        "bl.mailspike.net",
        "cbl.abuseat.org",
    ]
    rbl_hits = []
    with concurrent.futures.ThreadPoolExecutor(max_workers=16) as ex:
        futs = {ex.submit(dig_one, [f"{rev}.{bl}", "@8.8.8.8"]): bl for bl in rbls}
        for fut, bl in futs.items():
            res = fut.result()
            if res and not res.startswith("127.255."):
                rbl_hits.append(f"{bl}({res})")

    sample_octets = [i for i in range(2, 255, 8)][:30]
    with concurrent.futures.ThreadPoolExecutor(max_workers=30) as ex:
        ptrs = list(
            ex.map(
                lambda o: dig_one(["-x", f"{prefix}.{o}", "@1.1.1.1"]).rstrip("."),
                sample_octets,
            )
        )

    mail_ptrs = [p for p in ptrs if p.startswith(("mail.", "send.", "smtp.", "mx."))]
    shop_ptrs = [
        p
        for p in ptrs
        if p.endswith((".shop", ".site", ".xyz", ".info", ".online", ".store", ".click"))
    ]
    generic_vps = [
        p
        for p in ptrs
        if any(
            k in p.lower()
            for k in (
                "contaboserver",
                "your-server",
                "ovh",
                "amazonaws",
                "googleusercontent",
                "linode",
                "vultr",
                "digitalocean",
                "hetzner",
                "scaleway",
                "static.",
            )
        )
    ]
    no_ptr = [p for p in ptrs if not p]

    print(f"================ {ip} ({prefix}.0/24) ================")
    print(f"  IP/ASN RBL Hits      : {', '.join(rbl_hits) if rbl_hits else 'CLEAN'}")
    print(
        f"  /24 Sample (30 IPs)  : mail.*={len(mail_ptrs)}/30 | "
        f".shop/.site={len(shop_ptrs)}/30 | generic_vps={len(generic_vps)}/30 | empty_PTR={len(no_ptr)}/30"
    )
    sample_show = [p for p in ptrs if p][:6]
    print(f"  Sample Neighbor PTRs : {', '.join(sample_show) if sample_show else '(none)'}")

    if len(mail_ptrs) >= 10 or len(shop_ptrs) >= 5:
        google_verdict = "HIGH RISK (Cold-Mail Farm /24 — likely Gmail/GWS Spam)"
    elif len(mail_ptrs) >= 4:
        google_verdict = "MEDIUM RISK (Moderate mail density in /24 — verify with EmailToolHub)"
    else:
        google_verdict = "LOW RISK (Quiet General /24 — good candidate for Gmail/GWS)"

    if any("uceprotect" in h or "barracuda" in h or "spamcop" in h for h in rbl_hits):
        m365_verdict = "HIGH RISK (ASN/IP RBL hit — likely M365 SCL:5 / Zoho / Yandex Spam)"
    else:
        m365_verdict = "LOW RISK (Clean ASN/IP — good candidate for M365 / Zoho / Yandex)"

    print(f"  -> Predicted Google  : {google_verdict}")
    print(f"  -> Predicted M365    : {m365_verdict}")
    print()


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(f"Usage: {sys.argv[0]} <IP1> [IP2 ...]", file=sys.stderr)
        sys.exit(1)
    for ip in sys.argv[1:]:
        screen_ip(ip)
