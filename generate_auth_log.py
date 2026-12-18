#!/usr/bin/env python3
"""Generate a fake auth log for HiveSpace Coworking (ALL DATA IS GENERATED SAMPLE DATA).

Line format (space separated, so awk fields are stable):
  $1 date  $2 time  $3 host  $4 service[pid]:  $5 EVENT  $6 user=  $7 ip=  [$8 reason=]

Usage: python3 generate_auth_log.py [output_file]
"""
import random
import sys
from datetime import datetime, timedelta

SEED = 1218                      # fixed seed -> same file every run
DAY = datetime(2026, 12, 17)     # one simulated day
HOST = "hivespace-portal"

MEMBERS = ["ayesha.khan", "bilal.ahmed", "sana.malik", "usman.tariq", "hira.baig",
           "zain.abbas", "maryam.iqbal", "faisal.raza", "noor.fatima", "omar.sheikh",
           "iqra.javed", "talha.mehmood", "rabia.noor", "danish.ali", "kiran.shah"]
STAFF = ["frontdesk", "manager.sadia", "it.support"]
# Fake IPs: 10.x = internal member Wi-Fi, 203.0.113.x / 198.51.100.x = documentation ranges
INTERNAL_IP = {u: f"10.0.1.{20 + i}" for i, u in enumerate(MEMBERS)}
INTERNAL_IP.update({"frontdesk": "10.0.0.5", "manager.sadia": "10.0.0.6", "it.support": "10.0.0.7"})

BRUTE_1 = "203.0.113.45"         # fast brute force at night, ends in a success
BRUTE_2 = "198.51.100.77"        # slower password spray in the afternoon

rng = random.Random(SEED)
events = []                       # (datetime, event, user, ip, reason)


def add(ts, event, user, ip, reason=None):
    events.append((ts, event, user, ip, reason))


def at(h, m, s=0):
    return DAY + timedelta(hours=h, minutes=m, seconds=s)


# 1) Normal behaviour: members and staff log in during opening hours
for user in MEMBERS + STAFF:
    ip = INTERNAL_IP[user]
    for _ in range(rng.randint(1, 3)):
        ts = at(rng.randint(8, 19), rng.randint(0, 59), rng.randint(0, 59))
        add(ts, "LOGIN_SUCCESS", user, ip)
        # ~20% of the time they mistype first (1-2 failures, then success) -> harmless noise
        if rng.random() < 0.2:
            for k in range(rng.randint(1, 2)):
                add(ts - timedelta(seconds=10 * (k + 1)), "LOGIN_FAILED", user, ip, "bad_password")

# 2) Burst 1: 02:14:00-02:16:29, ~2 attempts/second-ish, common admin usernames
targets = ["admin", "root", "frontdesk", "it.support", "manager.sadia", "administrator"]
t = at(2, 14, 0)
for i in range(110):
    user = rng.choice(targets)
    reason = "unknown_user" if user in ("admin", "root", "administrator") else "bad_password"
    add(t, "LOGIN_FAILED", user, BRUTE_1, reason)
    t += timedelta(seconds=rng.choice([1, 1, 2]))
add(t, "LOGIN_SUCCESS", "frontdesk", BRUTE_1)  # the attacker finally gets in

# 3) Burst 2: 14:32-14:36, password spray across member accounts, slower
t = at(14, 32, 0)
for i in range(45):
    add(t, "LOGIN_FAILED", rng.choice(MEMBERS), BRUTE_2, "bad_password")
    t += timedelta(seconds=rng.choice([4, 5, 6]))

# 4) A few isolated failures from random outside IPs (low and slow background noise)
for _ in range(6):
    ip = f"192.0.2.{rng.randint(10, 250)}"
    add(at(rng.randint(0, 23), rng.randint(0, 59), rng.randint(0, 59)),
        "LOGIN_FAILED", rng.choice(MEMBERS), ip, "bad_password")

events.sort(key=lambda e: e[0])
out = sys.argv[1] if len(sys.argv) > 1 else "auth.log"
with open(out, "w") as f:
    for ts, ev, user, ip, reason in events:
        pid = rng.randint(1000, 9999)
        line = f"{ts:%Y-%m-%d %H:%M:%S} {HOST} auth[{pid}]: {ev} user={user} ip={ip}"
        if reason:
            line += f" reason={reason}"
        f.write(line + "\n")
print(f"Wrote {len(events)} lines to {out}")
