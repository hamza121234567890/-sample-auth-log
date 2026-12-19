#!/usr/bin/env python3
"""Generate a SAMPLE auth.log for a fictional coworking space.

All data is generated: names, IPs (RFC 5737 / private ranges) and times are fake.
Format mimics syslog sshd lines so the same grep/awk commands can be reused later.
"""
import random
from datetime import datetime, timedelta

random.seed(42)  # reproducible output

HOST = "cowork-gw"
START = datetime(2026, 12, 14, 7, 0, 0)

MEMBERS = ["amira", "bilal", "carla", "dev", "elena", "farid", "grace", "hassan"]
STAFF = ["frontdesk", "it-admin", "manager"]
MEMBER_IPS = ["10.20.1.%d" % i for i in range(10, 30)]
STAFF_IPS = ["10.20.0.5", "10.20.0.6"]
ATTACKERS = ["203.0.113.45", "198.51.100.77"]  # documentation ranges, not real hosts
GUESS_USERS = ["root", "admin", "test", "user", "ubuntu", "frontdesk", "it-admin"]

lines = []

def ts(t):
    # syslog style: day is space-padded ("Dec  4"), not zero-padded
    return f"{t.strftime('%b')} {t.day:2d} {t.strftime('%H:%M:%S')}"

def add(t, msg, svc="sshd"):
    pid = random.randint(1000, 60000)
    lines.append((t, f"{ts(t)} {HOST} {svc}[{pid}]: {msg}"))

def ok(t, user, ip):
    add(t, f"Accepted password for {user} from {ip} port {random.randint(30000, 65000)} ssh2")

def fail(t, user, ip):
    valid = user in MEMBERS + STAFF
    if valid:
        add(t, f"Failed password for {user} from {ip} port {random.randint(30000, 65000)} ssh2")
    else:
        add(t, f"Failed password for invalid user {user} from {ip} port {random.randint(30000, 65000)} ssh2")

# Normal activity over 2 days: members 08:00-20:00, staff 07:00-18:00
for day in range(2):
    base = START + timedelta(days=day)
    for user in MEMBERS:
        t = base + timedelta(hours=1, minutes=random.randint(0, 120))
        ip = random.choice(MEMBER_IPS)
        if random.random() < 0.3:  # occasional typo before success
            fail(t, user, ip)
            t += timedelta(seconds=random.randint(5, 20))
        ok(t, user, ip)
        if random.random() < 0.5:  # afternoon re-login
            ok(base + timedelta(hours=7, minutes=random.randint(0, 180)), user, ip)
    for user in STAFF:
        ok(base + timedelta(minutes=random.randint(0, 60)), user, random.choice(STAFF_IPS))

# Burst 1: fast brute force from 203.0.113.45 on day 1 at 02:13 (about 60 attempts in 4 minutes)
t = START.replace(hour=2, minute=13, second=0)
for _ in range(60):
    fail(t, random.choice(GUESS_USERS), ATTACKERS[0])
    t += timedelta(seconds=random.randint(2, 6))

# Burst 2: slower attack from 198.51.100.77 on day 2 at 03:40 (about 25 attempts over 5 minutes)
t = (START + timedelta(days=1)).replace(hour=3, minute=40, second=0)
for _ in range(25):
    fail(t, random.choice(GUESS_USERS), ATTACKERS[1])
    t += timedelta(seconds=random.randint(8, 16))

# Noise: attacker probes earlier with a dropped connection
add(START.replace(hour=1, minute=5), "Connection closed by 203.0.113.45 port 51022 [preauth]")

lines.sort(key=lambda x: x[0])
with open("auth.log", "w") as f:
    for _, line in lines:
        f.write(line + "\n")
print(f"Wrote {len(lines)} lines to auth.log")
