"""שורת פקודה.

  python -m intake run   [inbox] [--out output] [--no-llm]   מריץ את כל הצינור על תיקייה
  python -m intake classify FILE                             רק זיהוי סוג (JSON)
  python -m intake extract FILE [--type invoice]             זיהוי + חילוץ + בדיקות למסמך אחד (JSON)
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from .classifier import classify
from .llm import make_client
from .models import DocType
from .orchestrator import Orchestrator
from .reader import read_text
from .skills import skill_for


def _load_env() -> None:
    try:
        from dotenv import load_dotenv
        load_dotenv()
    except ImportError:
        pass


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # עברית תקינה גם בטרמינל של Windows
        try:
            stream.reconfigure(encoding="utf-8")
        except AttributeError:
            pass
    _load_env()
    p = argparse.ArgumentParser(prog="intake", description="קליטת מסמכים: Orchestrator + Skills")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="עיבוד כל המסמכים בתיקייה")
    r.add_argument("inbox", nargs="?", default="inbox")
    r.add_argument("--out", default="output")
    r.add_argument("--no-llm", action="store_true", help="בלי Claude, רק חוקים")
    c = sub.add_parser("classify", help="זיהוי סוג מסמך")
    c.add_argument("file")
    c.add_argument("--no-llm", action="store_true")
    e = sub.add_parser("extract", help="חילוץ ובדיקה של מסמך אחד")
    e.add_argument("file")
    e.add_argument("--type", choices=[t.value for t in DocType if t != DocType.UNKNOWN])
    e.add_argument("--no-llm", action="store_true")
    args = p.parse_args(argv)

    logging.basicConfig(level=logging.INFO, format="%(message)s")
    llm = make_client(enabled=not args.no_llm)

    if args.cmd == "run":
        inbox = Path(args.inbox)
        if not inbox.is_dir():
            print(f"התיקייה {inbox} לא קיימת", file=sys.stderr)
            return 2
        report = Orchestrator(llm).run(inbox, Path(args.out))
        n = report.counts
        print(f"\nעובדו {len(report.results)} מסמכים | תקינים: {n['ok']} | אזהרה: {n['warning']} | "
              f"לבדיקה: {n['needs_review']}")
        print(f"מנוע: {report.model}")
        print(f"אקסל: {report.excel_path}")
        print(f"דוח: {Path(args.out) / 'run_report.json'}")
        return 0

    text = read_text(Path(args.file), llm)
    if args.cmd == "classify":
        cls = classify(text, llm)
        print(json.dumps({"doc_type": cls.doc_type.value, "confidence": cls.confidence, "method": cls.method},
                         ensure_ascii=False, indent=2))
        return 0

    doc_type = DocType(args.type) if args.type else classify(text, llm).doc_type
    skill = skill_for(doc_type)
    if skill is None:
        print(json.dumps({"doc_type": "unknown", "error": "לא זוהה סוג המסמך"}, ensure_ascii=False))
        return 1
    data, method, issues = skill.run(text, llm)
    print(json.dumps({"doc_type": doc_type.value, "skill": skill.name, "method": method, "data": data,
                      "issues": [i.to_dict() for i in issues]}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
