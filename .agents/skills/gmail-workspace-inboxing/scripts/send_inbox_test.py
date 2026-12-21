#!/usr/bin/env python3
"""Proven Gmail & Google Workspace inbox-optimized test sender (runs locally on Postfix VPS).

Implements the empirically verified V9 message structure:
- Brand-aligned Display Name + role address (support@ / info@)
- Explicit DKIM-signed Reply-To header
- Valid local timezone Date header (+TZ, never -0000)
- Domain-aligned Message-ID
- Unique per-recipient subject (never identical broadcast, never fake Re:, never hash in subject)
- Clean multipart/alternative (7bit plain text + quoted-printable minimal HTML; no base64 plain text)
- Optional tracking code (Mailreach mlrch-... / Unspam it-...) placed strictly in body footer
- Paced 1-to-1 SMTP submission (1.0-2.0s jitter)
"""
import argparse
import email.utils
import random
import smtplib
import sys
import time
from email.message import EmailMessage

# Built-in active EmailToolHub seeds (excludes permanently over-quota pepapihsyd@gmail.com)
EMAILTOOLHUB_SEEDS = [
    ("Jovita", "dcruzjovita651@gmail.com"),
    ("Shawn", "doctsashawn@gmail.com"),
    ("Foodazma", "foodazmaofficial@gmail.com"),
    ("Stella", "stellajamsonusa@gmail.com"),
    ("Thomas", "thomasadward5@gmail.com"),
    ("Peter", "watsonjetpeter@gmail.com"),
    ("Syed", "syedtestm@yahoo.com"),
    ("Vexabyte", "vexabyteofficial@yahoo.com"),
    ("Jordan", "jordanmercus1975@yahoo.com"),
    ("Jamie", "jamie_roberts@zohomail.in"),
    ("Rolly", "rollyriders@zohomail.in"),
    ("Polly", "pollywilmar@zohomail.in"),
    ("Jamii", "awesome.jamii@yandex.com"),
    ("Ryan", "boudreauryan@yandex.com"),
    ("Cinthia", "cinthianicola@aol.com"),
    ("Fedrick", "fedricknicosta@aol.com"),
]


def infer_name(rcpt: str) -> str:
    local = rcpt.split("@", 1)[0]
    first = local.replace(".", " ").replace("_", " ").replace("-", " ").split()[0]
    cleaned = "".join(ch for ch in first if ch.isalpha())
    return cleaned.capitalize() if len(cleaned) >= 2 else "there"


def build_message(
    brand_name: str,
    from_email: str,
    domain: str,
    first_name: str,
    rcpt: str,
    mode: str,
    tracking_code: str,
) -> str:
    now_str = email.utils.formatdate(localtime=True)
    ref_num = random.randint(10000, 99999)

    msg = EmailMessage()
    msg["From"] = f"{brand_name} <{from_email}>"
    msg["To"] = f"{first_name} <{rcpt}>" if first_name != "there" else rcpt
    msg["Date"] = now_str
    msg["Message-ID"] = email.utils.make_msgid(domain=domain)
    msg["Reply-To"] = from_email

    footer_txt = f"\n\n{tracking_code}\n" if tracking_code else "\n"
    footer_html = (
        f'<p style="color:#888;font-size:11px;">{tracking_code}</p>'
        if tracking_code
        else ""
    )

    if mode == "digest":
        issue = random.randint(120, 499)
        msg["Subject"] = f"Weekly schedule and notes (Issue {issue})"
        msg["List-Unsubscribe"] = (
            f"<mailto:unsubscribe@{domain}?subject=unsubscribe>, "
            f"<https://{domain}/unsubscribe>"
        )
        msg["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"

        text_body = (
            f"Hi {first_name},\n\n"
            "Here is our short schedule summary for this week:\n\n"
            "- Tuesday: Project review and status check\n"
            "- Thursday: Final delivery and archive sync\n\n"
            "Reply anytime if you need to adjust a window.\n\n"
            f"{brand_name}\n"
            f"To stop receiving schedule notices, reply or email unsubscribe@{domain}."
            f"{footer_txt}"
        )
        html_body = (
            '<!DOCTYPE html><html lang="en"><body style="font-family:-apple-system,'
            "BlinkMacSystemFont,'Segoe UI',Roboto,Arial,sans-serif;font-size:14px;"
            'color:#222;line-height:1.6;">'
            f"<p>Hi {first_name},</p>"
            "<p>Here is our short schedule summary for this week:</p>"
            "<ul><li><strong>Tuesday:</strong> Project review and status check</li>"
            "<li><strong>Thursday:</strong> Final delivery and archive sync</li></ul>"
            "<p>Reply anytime if you need to adjust a window.</p>"
            f'<p style="color:#666;font-size:12px;">{brand_name} &middot; '
            f"To unsubscribe, reply or email unsubscribe@{domain}.</p>"
            f"{footer_html}</body></html>"
        )
    else:
        msg["Subject"] = f"Workspace update: profile confirmed #{ref_num}"
        text_body = (
            f"Hello {first_name},\n\n"
            "Your workspace settings and profile confirmation have been updated.\n\n"
            f"Profile: {rcpt}\n"
            "Status: Confirmed\n"
            f"Reference: #{ref_num}\n"
            f"Updated: {now_str}\n\n"
            "If you did not make this change, just reply directly to this message.\n\n"
            "Thank you,\n"
            f"{brand_name}"
            f"{footer_txt}"
        )
        html_body = (
            '<!DOCTYPE html><html lang="en"><body style="font-family:-apple-system,'
            "BlinkMacSystemFont,'Segoe UI',Roboto,Arial,sans-serif;font-size:14px;"
            'color:#222;line-height:1.6;">'
            f"<p>Hello {first_name},</p>"
            "<p>Your workspace settings and profile confirmation have been updated.</p>"
            f"<p><strong>Profile:</strong> {rcpt}<br>"
            "<strong>Status:</strong> Confirmed<br>"
            f"<strong>Reference:</strong> #{ref_num}<br>"
            f"<strong>Updated:</strong> {now_str}</p>"
            "<p>If you did not make this change, just reply directly to this message.</p>"
            f"<p>Thank you,<br>{brand_name}</p>"
            f"{footer_html}</body></html>"
        )

    msg.set_content(text_body, subtype="plain", charset="utf-8", cte="7bit")
    msg.add_alternative(html_body, subtype="html", charset="utf-8", cte="quoted-printable")
    return msg.as_string()


def main():
    p = argparse.ArgumentParser(description="Send Gmail/Workspace-optimized inbox test emails via local Postfix.")
    p.add_argument("--domain", required=True, help="Sending domain (e.g. crimsonreelzone.com)")
    p.add_argument("--helo", required=True, help="HELO/PTR hostname (e.g. mail.crimsonreelzone.com)")
    p.add_argument("--from-email", required=True, help="Sender address (e.g. support@crimsonreelzone.com)")
    p.add_argument("--brand-name", required=True, help="Brand-aligned display name (e.g. 'Crimson Reel Support')")
    p.add_argument("--mode", choices=["transactional", "digest"], default="transactional")
    p.add_argument("--tracking-code", default="", help="Optional Mailreach/Unspam code (placed in footer only)")
    p.add_argument("--preset", choices=["emailtoolhub"], help="Use built-in active seed preset")
    p.add_argument("--recipients", help="Comma-separated recipient email list")
    p.add_argument("--smtp-host", default="127.0.0.1")
    p.add_argument("--smtp-port", type=int, default=25)
    p.add_argument("--min-delay", type=float, default=1.0)
    p.add_argument("--max-delay", type=float, default=1.8)
    args = p.parse_args()

    if args.preset == "emailtoolhub":
        targets = EMAILTOOLHUB_SEEDS
    elif args.recipients:
        targets = [
            (infer_name(r.strip()), r.strip())
            for r in args.recipients.split(",")
            if r.strip()
        ]
    else:
        p.error("Provide either --preset emailtoolhub or --recipients 'a@b.com,c@d.com'")

    print(f"Sending {len(targets)} [{args.mode}] messages as '{args.brand_name} <{args.from_email}>'...")
    sent = 0
    for idx, (name, rcpt) in enumerate(targets, 1):
        raw = build_message(
            brand_name=args.brand_name,
            from_email=args.from_email,
            domain=args.domain,
            first_name=name,
            rcpt=rcpt,
            mode=args.mode,
            tracking_code=args.tracking_code.strip(),
        )
        try:
            with smtplib.SMTP(args.smtp_host, args.smtp_port, timeout=30) as smtp:
                smtp.ehlo(args.helo)
                smtp.sendmail(args.from_email, [rcpt], raw)
            sent += 1
            print(f"[{idx}/{len(targets)}] SENT -> {rcpt}")
        except Exception as exc:
            print(f"[{idx}/{len(targets)}] FAILED -> {rcpt}: {exc}", file=sys.stderr)
        if idx < len(targets):
            time.sleep(random.uniform(args.min_delay, args.max_delay))

    print(f"Finished: {sent}/{len(targets)} accepted by local MTA.")
    sys.exit(0 if sent == len(targets) else 1)


if __name__ == "__main__":
    main()
