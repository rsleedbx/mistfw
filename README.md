# mistfw

**Manage cloud database firewall rules (GCP Cloud SQL, AWS RDS, Azure DB) — no [Mist](https://github.com/rsleedbx/mist) required.**

Standalone CLI: you specify the instance via options (`--cloud`, `--instance`, `--region`, etc.). No database or config file.

## Install

```bash
pip install mistfw
# or
pipx install mistfw
```

## Requirements

- Python 3.11+
- Cloud CLIs installed and authenticated:
  - **GCP:** [gcloud](https://cloud.google.com/sdk/gcloud)
  - **AWS:** [AWS CLI](https://aws.amazon.com/cli/)
  - **Azure:** [Azure CLI](https://docs.microsoft.com/en-us/cli/azure/install-azure-cli)

## Commands

### Show firewall rules

```bash
# GCP Cloud SQL
mistfw show --cloud gcp --instance MY_INSTANCE --region us-central1

# AWS RDS
mistfw show --cloud aws --instance my-db-instance --region us-west-2

# Azure (PostgreSQL Flexible Server)
mistfw show --cloud azure --instance my-server --resource-group my-rg

# Azure MySQL or SQL Server
mistfw show --cloud azure --instance my-server --resource-group my-rg --db-type mysql
mistfw show --cloud azure --instance my-server --resource-group my-rg --db-type sqlserver
```

### Add IPs (keeps existing rules)

```bash
mistfw add --cidrs "1.2.3.4/32 10.0.0.0/24" --cloud gcp --instance MY_INSTANCE --region us-central1
mistfw add --cidrs 1.2.3.4/32 --cloud aws --instance my-db --region us-west-2
mistfw add --cidrs 1.2.3.4/32,10.0.0.0/24 --cloud azure --instance my-server --resource-group my-rg
```

### Replace all rules

```bash
mistfw replace --cidrs "1.2.3.4/32" --cloud gcp --instance MY_INSTANCE --region us-central1 --yes
```

### Show your IP (and optional firewall check)

```bash
mistfw myip
mistfw myip --cloud aws --instance my-db --region us-west-2   # check if your IP is allowed
```

## Options summary

| Option | Short | Required for | Description |
|--------|-------|---------------|-------------|
| `--cloud` | `-c` | All | `gcp`, `aws`, or `azure` |
| `--instance` | `-i` | All | Instance name/ID (Cloud SQL name, RDS ID, Azure server name) |
| `--region` | `-r` | GCP, AWS | Region (e.g. `us-central1`, `us-west-2`) |
| `--project` | `-p` | GCP (optional) | GCP project (defaults to gcloud config) |
| `--resource-group` | `--rg` | Azure | Azure resource group |
| `--db-type` | | Azure (default: postgres) | `postgres`, `mysql`, or `sqlserver` |
| `--cidrs` | | add, replace | Comma or space-separated IP/CIDR ranges |

## License

MIT

## Links

- **Repo:** [github.com/rsleedbx/mistfw](https://github.com/rsleedbx/mistfw)
- **Mist (full DB provisioning):** [github.com/rsleedbx/mist](https://github.com/rsleedbx/mist)
- **Database connection queries:** [docs/database_connection_queries.md](docs/database_connection_queries.md) — SQL to list connected users by IP and state (MySQL, PostgreSQL, SQL Server, Oracle)
