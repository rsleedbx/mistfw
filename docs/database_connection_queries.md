# SQL: Connected users by user, IP, state, and count

Queries to list database users, their connection count, state (e.g. active/idle), and client IP for **MySQL**, **PostgreSQL**, **SQL Server**, and **Oracle**. Output shape:

| user   | count | state        | ip_address   |
|--------|-------|--------------|--------------|
| appuser| 5     | active       | 10.0.1.50    |
| appuser| 2     | idle         | 10.0.1.51    |
| admin  | 1     | disconnected | 192.168.1.10 |

---

## PostgreSQL

Uses `pg_stat_activity`. `client_addr` is the client IP (NULL for local); `state` is `active`, `idle`, `idle in transaction`, etc.

```sql
SELECT
  usename                    AS "user",
  count(*)                   AS count,
  coalesce(state, 'unknown') AS state,
  coalesce(client_addr::text, 'local') AS ip_address
FROM pg_stat_activity
WHERE usename IS NOT NULL
  AND backend_type = 'client backend'
GROUP BY usename, client_addr, state
ORDER BY usename, count DESC, ip_address;
```

Example output:

```
   user   | count |        state         | ip_address
----------+-------+-----------------------+-------------
 appuser  |     3 | active                | 10.0.1.50
 appuser  |     2 | idle                 | 10.0.1.51
 readonly |     1 | idle in transaction  | 192.168.1.10
```

---

## MySQL

### Information Schema PROCESSLIST (all supported versions)

Uses `information_schema.PROCESSLIST`. `HOST` is `host_name:port` for TCP connections; the query splits out the host (often IP). `STATE`/`COMMAND` represent state (e.g. `Sleep` = idle).

**Note:** This table is deprecated in MySQL 8+; prefer the Performance Schema query below when available.

```sql
SELECT
  user                    AS "user",
  count(*)                AS count,
  coalesce(state, command) AS state,
  substring_index(host, ':', 1) AS ip_address
FROM information_schema.PROCESSLIST
WHERE user IS NOT NULL
  AND user NOT IN ('system user', 'event_scheduler')
GROUP BY user, substring_index(host, ':', 1), coalesce(state, command)
ORDER BY user, count DESC, ip_address;
```

### Performance Schema processlist (MySQL 8+)

Uses `performance_schema.threads`. Same shape as above; preferred on MySQL 8+ and does not take the Information Schema mutex.

```sql
SELECT
  processlist_user        AS "user",
  count(*)                AS count,
  coalesce(processlist_state, 'unknown') AS state,
  substring_index(processlist_host, ':', 1) AS ip_address
FROM performance_schema.threads
WHERE type = 'FOREGROUND'
  AND processlist_user IS NOT NULL
GROUP BY processlist_user, processlist_host, processlist_state
ORDER BY processlist_user, count DESC, ip_address;
```

Example output (either query):

```
   user   | count | state | ip_address
----------+-------+-------+-------------
 appuser  |     5 | Sleep | 10.0.1.50
 appuser  |     2 | Query | 10.0.1.51
 admin    |     1 | Sleep | 192.168.1.10
```

---

## SQL Server

Uses `sys.dm_exec_sessions` and `sys.dm_exec_connections`. `client_net_address` is the client IP (NULL for local); `status` is session state.

```sql
SELECT
  s.login_name              AS "user",
  count(*)                  AS count,
  s.status                  AS state,
  coalesce(c.client_net_address, 'local') AS ip_address
FROM sys.dm_exec_sessions s
LEFT JOIN sys.dm_exec_connections c
  ON s.session_id = c.session_id
WHERE s.is_user_process = 1
GROUP BY s.login_name, c.client_net_address, s.status
ORDER BY s.login_name, count DESC, ip_address;
```

Example output:

```
   user   | count | state    | ip_address
----------+-------+----------+-------------
 appuser  |     3 | running  | 10.0.1.50
 appuser  |     2 | sleeping | 10.0.1.51
 sa       |     1 | sleeping | local
```

---

## Oracle

Uses `v$session`. `USERNAME` is the schema; `MACHINE` is client machine (hostname or IP depending on driver/config); `STATUS` is `ACTIVE` or `INACTIVE`.

**Note:** For explicit client IP you may need application context, `CLIENT_IDENTIFIER`, or Oracle Net tracing; here we use `MACHINE` as the connection origin.

```sql
SELECT
  username                 AS "user",
  count(*)                 AS count,
  status                   AS state,
  nvl(machine, 'unknown')  AS host_or_ip
FROM v$session
WHERE username IS NOT NULL
GROUP BY username, machine, status
ORDER BY username, count DESC, host_or_ip;
```

Example output:

```
   user   | count | state   | host_or_ip
----------+-------+---------+-------------
 APPUSER  |     3 | ACTIVE  | 10.0.1.50
 APPUSER  |     2 | INACTIVE| 10.0.1.51
 DBA_USER |     1 | INACTIVE| db-server-1
```

---

## Quick reference

| Database   | View / source              | User column   | IP / host column      | State column      |
|-----------|----------------------------|---------------|------------------------|-------------------|
| PostgreSQL| `pg_stat_activity`         | `usename`     | `client_addr`          | `state`           |
| MySQL     | `PROCESSLIST` or `threads` | `user` / `processlist_user` | `host` / `processlist_host` (split on `:`) | `state`/`command` or `processlist_state` |
| SQL Server| `dm_exec_sessions` + `dm_exec_connections` | `login_name` | `client_net_address`   | `status`          |
| Oracle    | `v$session`                | `username`   | `machine`              | `status`         |

Use these queries with your firewall allowlist (e.g. **mistfw**) to see which users and IPs are actually connected before adding or tightening rules.
