# Coworking auth.log: finding break-in attempts

> **All data in this repository is generated sample data.** The names, usernames, hostnames and IP addresses are fake. The attacker IPs come from the reserved documentation ranges (`203.0.113.0/24`, `198.51.100.0/24`) and the members use private `10.20.x.x` addresses. Nothing here comes from a real system.

This is Task 1 of my SOC pipeline project. I generate an sshd-style auth log for a fictional coworking space and use `grep` and `awk` to find the failed logins and the brute-force bursts. The log format and commands are meant to be reused in later tasks.

## Files

| File | Purpose |
|---|---|
| `generate_auth_log.py` | Python 3 script that writes `auth.log` (seeded, so the output is reproducible) |
| `auth.log` | The generated sample log (126 lines, 14-15 Dec 2026) |

## Log format

```
Dec 14 02:13:06 cowork-gw sshd[14880]: Failed password for it-admin from 203.0.113.45 port 57730 ssh2
Dec 14 02:13:00 cowork-gw sshd[18370]: Failed password for invalid user user from 203.0.113.45 port 40821 ssh2
Dec 14 08:15:00 cowork-gw sshd[55355]: Accepted password for elena from 10.20.1.22 port 49213 ssh2
```

Fields (awk, space-separated): `$1` month, `$2` day, `$3` time, `$4` host, `$5` process, then the message. The source IP is the word after `from`.

## Run it

```bash
python3 generate_auth_log.py     # writes auth.log
```

## Analysis commands and results

### 1. How many failed logins in total?

```bash
grep -c "Failed password" auth.log
```
```
92
```
92 of 126 lines are failures, which is very high for a small space with 8 members and 3 staff.

### 2. Failed logins per source IP

```bash
grep "Failed password" auth.log \
  | awk '{for(i=1;i<=NF;i++) if($i=="from") print $(i+1)}' \
  | sort | uniq -c | sort -rn
```
```
     60 203.0.113.45
     25 198.51.100.77
      1 10.20.1.24
      1 10.20.1.23
      1 10.20.1.22
      1 10.20.1.21
      1 10.20.1.20
      1 10.20.1.13
      1 10.20.1.11
```
Two external IPs account for 85 of the 92 failures. The seven internal IPs have one failure each, which looks like normal typos.

### 3. Failed logins per minute

```bash
grep "Failed password" auth.log \
  | awk '{print $1, $2, substr($3,1,5)}' \
  | sort | uniq -c | sort -rn | head -12
```
```
     16 Dec 14 02:15
     15 Dec 14 02:16
     15 Dec 14 02:14
     14 Dec 14 02:13
      5 Dec 15 03:43
      5 Dec 15 03:42
      5 Dec 15 03:41
      5 Dec 15 03:40
      4 Dec 15 03:44
      1 Dec 15 09:57
      1 Dec 15 03:45
      1 Dec 14 09:37
```
Normal days have at most 1 failure per minute. Two clear spikes stand out.

### 4. Failures per IP per minute (5 or more)

```bash
grep "Failed password" auth.log \
  | awk '{for(i=1;i<=NF;i++) if($i=="from") ip=$(i+1); print $1,$2,substr($3,1,5),ip}' \
  | sort | uniq -c | awk '$1>=5'
```
```
     14 Dec 14 02:13 203.0.113.45
     15 Dec 14 02:14 203.0.113.45
     16 Dec 14 02:15 203.0.113.45
     15 Dec 14 02:16 203.0.113.45
      5 Dec 15 03:40 198.51.100.77
      5 Dec 15 03:41 198.51.100.77
      5 Dec 15 03:42 198.51.100.77
      5 Dec 15 03:43 198.51.100.77
```

### 5. Time window per IP

```bash
grep "Failed password" auth.log | awk '{
  for(i=1;i<=NF;i++) if($i=="from") ip=$(i+1)
  if(!(ip in f)) f[ip]=$1" "$2" "$3
  l[ip]=$1" "$2" "$3; c[ip]++
} END{for(ip in c) print ip, c[ip], "first="f[ip], "last="l[ip]}'
```
```
203.0.113.45 60 first=Dec 14 02:13:00 last=Dec 14 02:16:52
198.51.100.77 25 first=Dec 15 03:40:00 last=Dec 15 03:45:03
```
(The seven internal IPs also appear in the output, one failure each; omitted here.)

### 6. Which usernames were guessed?

```bash
grep -c "invalid user" auth.log
```
```
64
```
64 failures were for usernames that do not exist on the system (`admin`, `test`, `user`, `ubuntu`, `root`). The rest tried real account names (`frontdesk`, `it-admin`).

## Finding: the suspicious pattern

**Pattern: SSH brute-force / password-guessing bursts from two external IPs, at night, when no members are logged in.**

| Source IP | Failures | Window | Rate | Behaviour |
|---|---|---|---|---|
| `203.0.113.45` | 60 | 14 Dec 02:13:00 - 02:16:52 | ~15 per minute | Fast burst, cycles through common usernames including staff account names |
| `198.51.100.77` | 25 | 15 Dec 03:40:00 - 03:45:03 | ~5 per minute | Slower, steady guessing, likely trying to stay under a rate limit |

Why this is suspicious:
- The volume is 10 to 15 times the normal failure rate, and it arrives in a few minutes instead of being spread across the day.
- Both bursts happen between 02:00 and 04:00, outside coworking hours.
- Many attempts use usernames that do not exist (`admin`, `root`, `test`), which real members would not type.
- Real members and staff only fail once, then succeed on retry. Neither attacker IP ever gets an `Accepted` line, so no login succeeded.

Check that no attacker succeeded:
```bash
grep "Accepted" auth.log | grep -E "203\.0\.113\.45|198\.51\.100\.77"   # no output
```

Recommended follow-up (for later tasks in the pipeline): block both IPs, enable fail2ban or rate limiting, and alert when one IP exceeds about 10 failures per minute.

## Note: what I did and why

I wrote a seeded Python generator so the log is reproducible and contains only fake data. I mixed normal member and staff logins (including occasional typos) with two attack bursts of different speeds, so the analysis has to separate real noise from an attack. I then used `grep` to filter failed lines and `awk` to pull out the source IP and the minute, counting with `sort | uniq -c`. The log format and these commands will be reused in the next SOC pipeline tasks.
