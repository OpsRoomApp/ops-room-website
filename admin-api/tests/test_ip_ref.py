"""Privacy round 3: ip_ref helper never returns the raw IP and is stable."""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("JWT_SECRET", "test-secret-ip-ref")
from clientip import ip_ref  # noqa: E402

checks = []
a = ip_ref("203.0.113.7")
b = ip_ref("203.0.113.7")
c = ip_ref("198.51.100.9")
checks.append(("starts with h:", a.startswith("h:")))
checks.append(("short ref", len(a) == 18))
checks.append(("stable", a == b))
checks.append(("different IP different ref", a != c))
checks.append(("no raw IP inside", "203.0.113" not in a))
checks.append(("empty input safe", ip_ref("").startswith("h:")))
failed = 0
for name, ok in checks:
    print(("PASS " if ok else "FAIL ") + name)
    failed += 0 if ok else 1
print(f"SUMMARY: {len(checks) - failed}/{len(checks)} passed")
sys.exit(1 if failed else 0)
