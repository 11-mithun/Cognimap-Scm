"""Admin CLI:  python cli.py bootstrap-admin --email you@x.com   |  seed-demo  |  doctor  |  train --pack daimler"""
import argparse, getpass, os, secrets, sys
import database
from models.tables import User
from services.security import hash_password
from sqlalchemy import select


def upsert(email, pw, role):
    database.create_all()
    with database.session_scope() as s:
        u = s.scalar(select(User).where(User.email == email.lower()))
        if u: u.password_hash, u.role, u.is_active = hash_password(pw), role, True
        else: s.add(User(email=email.lower(), password_hash=hash_password(pw), role=role))


def main():
    ap = argparse.ArgumentParser(); sp = ap.add_subparsers(dest="cmd", required=True)
    a = sp.add_parser("bootstrap-admin"); a.add_argument("--email", required=True); a.add_argument("--password")
    sp.add_parser("seed-demo")
    u = sp.add_parser("create-user"); u.add_argument("--email", required=True); u.add_argument("--role", required=True, choices=["admin", "planner", "analyst", "viewer", "auditor"]); u.add_argument("--password")
    sp.add_parser("doctor")
    args = ap.parse_args()
    if args.cmd == "bootstrap-admin":
        pw = args.password or getpass.getpass("Admin password (min 12 chars): ")
        if len(pw) < 12: sys.exit("password too short")
        upsert(args.email, pw, "admin"); print("admin ready:", args.email)
    elif args.cmd == "create-user":
        pw = args.password or getpass.getpass("Password: "); upsert(args.email, pw, args.role); print("ok")
    elif args.cmd == "seed-demo":
        code = os.environ.get("DEMO_CODE") or secrets.token_urlsafe(6)
        upsert("demo@viewer.local", secrets.token_urlsafe(24), "viewer"); print(f"viewer demo user ready. Set DEMO_CODE={code} in .env to enable code login.")
    elif args.cmd == "doctor":
        print({"db_integrity": database.integrity_ok()})


if __name__ == "__main__":
    main()
