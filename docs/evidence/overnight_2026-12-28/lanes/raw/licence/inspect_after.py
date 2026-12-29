import sqlite3, time
con = sqlite3.connect("file:/opt/opsroom-licences/licences.sqlite3?mode=ro", uri=True, timeout=15)
con.row_factory = sqlite3.Row
now = int(time.time())
print("== activations on tester keys")
for r in con.execute("SELECT licence_key, seat_index, activated_at, last_check_at, revoked_at FROM activations WHERE licence_key IN ('OR-XWX5-R187-ZNKB-21NR','OR-6G5Y-15K4-EAP0-YEFX','OR-9NAD-MEBG-4F9V-2VJZ','OR-RN85-GKYD-0RD8-P30N','OR-33G1-H0SP-F7QF-T7HE')"):
    print(r["licence_key"], "seat", r["seat_index"], "activated", int(now - r["activated_at"]), "s ago", "revoked_at", r["revoked_at"])
print("== active licences (masked)")
for r in con.execute("SELECT licence_key, plan, seats, expires_at, note FROM licences WHERE status='active' ORDER BY created_at"):
    k = r["licence_key"]
    print("OR-****-****-****-" + k[-4:], r["plan"], "seats", r["seats"], "expires_in_days", round((r["expires_at"] - now) / 86400, 1), "note", (r["note"] or "")[:50])
print("== activations not on tester/test keys")
for r in con.execute("SELECT licence_key, seat_index, activated_at FROM activations"):
    k = r["licence_key"]
    print("OR-****-****-****-" + k[-4:], "seat", r["seat_index"], int(now - r["activated_at"]), "s ago")
