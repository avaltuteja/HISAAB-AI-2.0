"""Run the idempotent synthetic operational demo seed."""
import argparse
import json
from .main import initialize_workspace
from .db.database import SessionLocal
from .demo import seed_demo

if __name__ == "__main__":
    parser=argparse.ArgumentParser(description="Create synthetic demo records without changing non-demo data")
    parser.add_argument("--reset-demo",action="store_true",help="Remove only DEMO-* fixtures inside the demo workspace before reseeding")
    parser.add_argument("--confirm",action="store_true",help="Required with --reset-demo")
    args=parser.parse_args()
    if args.reset_demo and not args.confirm: parser.error("--reset-demo also requires --confirm")
    initialize_workspace();db=SessionLocal()
    try:print(json.dumps(seed_demo(db,reset_demo=args.reset_demo),indent=2))
    finally:db.close()
