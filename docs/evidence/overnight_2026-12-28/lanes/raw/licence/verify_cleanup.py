import sqlite3, json, time
DB = "/opt/opsroom-licences/licences.sqlite3"
TEST = ["OR-CKAG-A7KA-ZQZQ-CZMX-1R77-BA93-9NV8", "OR-SX97-7HPR-M4TE-2TV1-TQJG-C70K-38XS", "OR-QACP-J8QA-ARPA-DSCT-XPWV-R4AR-RQST",
        "OR-4ZB0-MGJ7-2X0C-FBYG-JYRQ-TWT8-7RBN", "OR-RCVY-KAPF-CEFG-PJNW-3T66-2VR6-V2EK", "OR-6WH6-RCFT-YZSH-9M4E-88W5-52KK-BB5V"]
TESTER = ["OR-XWX5-R187-ZNKB-21NR", "OR-6G5Y-15K4-EAP0-YEFX", "OR-9NAD-MEBG-4F9V-2VJZ", "OR-RN85-GKYD-0RD8-P30N", "OR-33G1-H0SP-F7QF-T7HE"]
con = sqlite3.connect(DB, timeout=15)
con.row_factory = sqlite3.Row
print("== test keys")
for k in TEST:
    lic = con.execute("SELECT status, plan, seats FROM licences WHERE licence_key=?", (k,)).fetchone()
    act = con.execute("SELECT COUNT(*) n FROM activations WHERE licence_key=?", (k,)).fetchone()["n"]
    print(k[-4:], "status", lic["status"] if lic else None, "plan", lic["plan"] if lic else None, "act_rows", act)
print("== alerts for test keys")
rows = con.execute("SELECT licence_key, kind, created_at FROM licence_alerts WHERE licence_key IN (%s)" % ",".join("?" * len(TEST)), TEST).fetchall()
for r in rows:
    print(r["licence_key"][-4:], r["kind"], int(time.time()) - int(r["created_at"]), "s ago")
if rows:
    con.execute("DELETE FROM licence_alerts WHERE licence_key IN (%s)" % ",".join("?" * len(TEST)), TEST)
    con.commit()
    print("deleted test-key alert rows:", len(rows))
print("== tester keys")
for k in TESTER:
    lic = con.execute("SELECT status, plan, seats, expires_at FROM licences WHERE licence_key=?", (k,)).fetchone()
    act = con.execute("SELECT COUNT(*) n FROM activations WHERE licence_key=?", (k,)).fetchone()["n"]
    print(k, "status", lic["status"] if lic else "MISSING", "plan", lic["plan"] if lic else None, "seats", lic["seats"] if lic else None, "act", act)
print("== totals")
print("licences", con.execute("SELECT COUNT(*) n FROM licences").fetchone()["n"],
      "active", con.execute("SELECT COUNT(*) n FROM licences WHERE status='active'").fetchone()["n"],
      "alerts_total", con.execute("SELECT COUNT(*) n FROM licence_alerts").fetchone()["n"],
      "activations_total", con.execute("SELECT COUNT(*) n FROM activations").fetchone()["n"])
con.close()
