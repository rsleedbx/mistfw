# PR: Add `--myip` to `mistfw add` and cloud-aware IP detection

## Summary

- **`mistfw add --myip`**: Add your current IP(s) automatically, with split-tunneling awareness.
- **Cloud-aware IP check**: When `--cloud` is GCP or Azure, we no longer call the AWS IP endpoint; only the general IP is checked. This avoids timeouts and noisy errors when working with GCP/Azure.

## Changes

### `mistfw add`

- **`--myip`** (new flag): Adds your current IP(s) using the same logic as `mistfw myip`, including split-tunneling (e.g. general IP and AWS-facing IP when relevant). Each is added as a `/32`.
- **`--cidrs`** is now optional when `--myip` is used. You can use `--myip` only, `--cidrs` only, or both (IPs are combined and de-duplicated).
- **Examples:**
  ```bash
  mistfw add --myip --cloud aws --instance my-db --region us-west-2
  mistfw add --myip --cidrs "10.0.0.0/24" --cloud gcp --instance my-sql --region us-central1
  ```

### `mistfw myip` and IP detection

- **Cloud-aware IP detection**: `detect_split_tunneling(cloud)` and `get_all_your_ips(cloud)` now take an optional `cloud` argument.
  - When **`cloud` is GCP or Azure**: Only the general IP is checked (e.g. ifconfig.me). The AWS-specific check (checkip.amazonaws.com) is **skipped**, so you don’t get timeouts or “upstream connect error” when the project is for GCP/Azure.
  - When **`cloud` is AWS or unspecified**: Both general and AWS-facing IPs are checked (unchanged behavior).
- **`mistfw myip --cloud gcp ...`** now only shows the general IP and any firewall check, without hitting the AWS endpoint or showing AWS-related split-tunnel output when not relevant.

## Branch

- **Branch name:** `feature/add-myip-and-cloud-aware-ip-check`
- **Base:** `main`

## Testing

- Run `mistfw myip --cloud gcp --instance <instance> --region <region> --project <project>` and confirm only one IP source is used and no AWS timeout/error.
- Run `mistfw add --myip --cloud aws --instance <id> --region <region>` and confirm your IP(s) are added.
- Run `mistfw add --myip --cloud gcp ...` and confirm only the general IP is used.
