"""Feedback hook: record task outcomes for continuous learning.
Uses Agent Learning Core (learncore) if importable; otherwise appends to
.learning/experiences.jsonl locally for later ingestion. Feedback-driven
adaptation only -- not ML training. See LEARNING.md."""
import json, datetime
from pathlib import Path
AGENT = "project-memory-agent"
def record_feedback(task, outcome, feedback=None, notes=""):
    rec={"agent":AGENT,"task":task,"outcome":outcome,"feedback":feedback,"notes":notes,
          "timestamp":datetime.datetime.now(datetime.timezone.utc).isoformat()}
    try:
        from learncore.experience import log_experience
        return log_experience(AGENT, task, outcome, feedback=feedback, notes=notes)
    except Exception:
        p=Path(__file__).resolve().parent/".learning"; p.mkdir(exist_ok=True)
        with open(p/"experiences.jsonl","a") as f: f.write(json.dumps(rec)+"\n")
        return rec
if __name__=="__main__":
    import sys; print(json.dumps(record_feedback(sys.argv[1],sys.argv[2],float(sys.argv[3]) if len(sys.argv)>3 else None)))
