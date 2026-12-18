# HiveSpace Coworking – Mini SOC (Task 1: Find the break-in attempts)

> **All data in this repository is generated sample data.** It is produced by `generate_auth_log.py`.
> Nothing here comes from HiveSpace's real systems or real members. All IPs are fake
> (`10.x` internal, `203.0.113.x` / `198.51.100.x` / `192.0.2.x` are reserved documentation ranges).

## Files
| File | Purpose |
|---|---|
| `generate_auth_log.py` | Python 3 script that writes the sample auth log (fixed seed, so output is repeatable) |
| `auth.log` | Generated log: 218 lines, 1 simulated day (2026-12-17) |

## How the sample log was made
`python3 generate_auth_log.py auth.log` (seed `1218`) writes:
1. **Normal activity** – 15 members and 3 staff accounts log in during opening hours from internal IPs; about 1 in 5 mistype their password first (1–2 harmless failures).
2. **Burst 1** – fast brute force from `203.0.113.45` at night, guessing admin-style usernames, ending in one success.
3. **Burst 2** – slower password spray from `198.51.100.77` across member accounts in the afternoon.
4. **Background noise** – 6 isolated single failures from random outside IPs.

### Log format
Space-separated so awk field numbers stay stable (reused in later tasks):
```
$1 date  $2 time  $3 host  $4 service[pid]:  $5 EVENT  $6 user=  $7 ip=  [$8 reason=]
2026-12-17 02:14:02 hivespace-portal auth[3837]: LOGIN_FAILED user=root ip=203.0.113.45 reason=unknown_user
```

## Run it
```bash
python3 generate_auth_log.py auth.log
```

## Analysis: commands and what they showed

**1. Total failed vs successful logins**
```bash
grep -c LOGIN_FAILED auth.log     # 178
grep -c LOGIN_SUCCESS auth.log    # 40
```
178 of 218 events are failures – far too many for a small coworking space, so something is wrong.

**2. Failed logins per source IP**
```bash
grep LOGIN_FAILED auth.log | awk '{split($7,a,"="); c[a[2]]++} END{for(ip in c) print c[ip], ip}' | sort -rn | head
```
```
110 203.0.113.45
45 198.51.100.77
3 10.0.1.29
3 10.0.1.20
3 10.0.0.5
2 10.0.1.33
...
```
Two external IPs dominate. Every internal IP has at most 3 failures (normal typos).

**3. Failed logins per minute**
```bash
grep LOGIN_FAILED auth.log | awk '{print $1, substr($2,1,5)}' | sort | uniq -c | sort -rn | head -8
```
```
     47 2026-12-17 02:14
     46 2026-12-17 02:15
     17 2026-12-17 02:16
     13 2026-12-17 14:33
     12 2026-12-17 14:34
     12 2026-12-17 14:32
      8 2026-12-17 14:35
      2 2026-12-17 16:41
```
Two clear spikes (02:14–02:16 and 14:32–14:35); everything else is 2 or fewer per minute.

**4. Failures per IP per minute (threshold ≥ 10)**
```bash
grep LOGIN_FAILED auth.log | awk '{split($7,a,"="); k=a[2]" "$1" "substr($2,1,5); c[k]++} END{for(k in c) if(c[k]>=10) print c[k], k}' | sort -k3,4
```
```
47 203.0.113.45 2026-12-17 02:14
46 203.0.113.45 2026-12-17 02:15
17 203.0.113.45 2026-12-17 02:16
12 198.51.100.77 2026-12-17 14:32
13 198.51.100.77 2026-12-17 14:33
12 198.51.100.77 2026-12-17 14:34
```
Ties each spike to one IP. This ≥10-per-IP-per-minute idea becomes a detection rule in Task 3.

**5. Time window of each burst**
```bash
for ip in 203.0.113.45 198.51.100.77; do
  grep LOGIN_FAILED auth.log | grep "ip=$ip" | awk -v ip=$ip 'NR==1{f=$2} {l=$2; n++} END{print ip, "first="f, "last="l, "failed="n}'
done
```
```
203.0.113.45 first=02:14:00 last=02:16:19 failed=110
198.51.100.77 first=14:32:00 last=14:35:34 failed=45
```

**6. Did any burst IP get in?**
```bash
grep LOGIN_SUCCESS auth.log | grep -E "203.0.113.45|198.51.100.77"
```
```
2026-12-17 02:16:20 hivespace-portal auth[4691]: LOGIN_SUCCESS user=frontdesk ip=203.0.113.45
```
One second after the last failure, `203.0.113.45` logged in as `frontdesk`. The brute force **succeeded**.

**7. Which accounts were targeted?**
```bash
grep LOGIN_FAILED auth.log | grep 203.0.113.45 | awk '{print $6}' | sort | uniq -c | sort -rn
```
```
     32 user=admin
     21 user=root
     16 user=manager.sadia
     16 user=it.support
     14 user=administrator
     11 user=frontdesk
```
```bash
grep 198.51.100.77 auth.log | awk '{print $6}' | sort -u | wc -l     # 15
```
Burst 1 tried admin-style and staff usernames; burst 2 touched all 15 member accounts.

## Findings: the suspicious pattern

| # | Source IP | Window (2026-12-17) | Failures | Pattern |
|---|---|---|---|---|
| 1 | `203.0.113.45` | 02:14:00 – 02:16:19 | 110 | **Brute force**: ~45 failures/min on admin/staff accounts at night, then a **successful login as `frontdesk` at 02:16:20** (likely compromise) |
| 2 | `198.51.100.77` | 14:32:00 – 14:35:34 | 45 | **Password spraying**: ~12 failures/min, one attempt per ~5 s, rotating across all 15 member accounts |

**Not suspicious (false-positive baseline):** 17 failures from internal `10.x` IPs, at most 3 per IP, each followed by a normal success; plus 6 single failures from outside IPs.

## What I did and why
I wrote a repeatable generator with a fixed seed so the log is the same every time, kept the line format simple and key=value so grep/awk parsing is reliable, and included normal typos and background noise so the bursts have to be told apart from harmless failures. The format and the per-IP / per-minute commands are reused in Task 2 (pipeline) and Task 3 (detection rules).
