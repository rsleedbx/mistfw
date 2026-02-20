"""
IP address detection and cloud firewall rule retrieval.

Uses cloud CLIs (gcloud, aws, az) to read allowed IPs; no Mist dependency.
"""

import json
import subprocess
from typing import Dict, List, Optional, Set, Tuple

from .subprocess_utils import run_subprocess_safe


def get_current_public_ip() -> Optional[str]:
    """Get current public IP via external services."""
    services = [
        ["curl", "-s", "--max-time", "3", "ifconfig.me"],
        ["curl", "-s", "--max-time", "3", "api.ipify.org"],
        ["curl", "-s", "--max-time", "3", "icanhazip.com"],
    ]
    for service in services:
        try:
            result = run_subprocess_safe(
                service, capture_output=True, text=True, timeout=5
            )
            if result.returncode == 0 and result.stdout.strip():
                ip = result.stdout.strip()
                if ip and "." in ip and len(ip) <= 15:
                    return ip
        except (subprocess.TimeoutExpired, FileNotFoundError):
            continue
    return None


def get_gcp_allowed_ips(instance_name: str, region: str) -> Tuple[List[str], Optional[str]]:
    """Get allowed IPs from GCP Cloud SQL authorized networks. Returns (ips, error_message)."""
    try:
        result = run_subprocess_safe(
            ["gcloud", "sql", "instances", "describe", instance_name, "--format=json"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode != 0:
            return [], (result.stderr or result.stdout or "gcloud failed").strip()
        data = json.loads(result.stdout)
        settings = data.get("settings", {})
        ip_config = settings.get("ipConfiguration", {})
        authorized_networks = ip_config.get("authorizedNetworks", [])
        return [n.get("value", "") for n in authorized_networks if n.get("value")], None
    except json.JSONDecodeError as e:
        return [], f"Invalid gcloud output: {e}"
    except subprocess.TimeoutExpired:
        return [], "gcloud timed out"
    except Exception as e:
        return [], str(e)


def get_aws_allowed_ips(instance_id: str, region: str) -> Tuple[List[str], Optional[str]]:
    """Get allowed IPs from AWS RDS instance security groups. Returns (ips, error_message)."""
    try:
        if not instance_id or not region:
            return [], "instance_id and region are required for AWS"
        result = run_subprocess_safe(
            [
                "aws",
                "rds",
                "describe-db-instances",
                "--db-instance-identifier",
                instance_id,
                "--region",
                region,
                "--output",
                "json",
            ],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode != 0:
            return [], (result.stderr or result.stdout or "aws rds describe-db-instances failed").strip()
        data = json.loads(result.stdout)
        instances = data.get("DBInstances", [])
        if not instances:
            return [], "RDS instance not found"
        vpc_security_groups = instances[0].get("VpcSecurityGroups", [])
        if not vpc_security_groups:
            return [], "No security groups attached to RDS instance"
        security_group_ids = [sg["VpcSecurityGroupId"] for sg in vpc_security_groups]
        allowed_ips: List[str] = []
        for sg_id in security_group_ids:
            sg_result = run_subprocess_safe(
                [
                    "aws",
                    "ec2",
                    "describe-security-groups",
                    "--group-ids",
                    sg_id,
                    "--region",
                    region,
                    "--output",
                    "json",
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if sg_result.returncode != 0:
                err = (sg_result.stderr or sg_result.stdout or "aws ec2 describe-security-groups failed").strip()
                return [], err
            sg_data = json.loads(sg_result.stdout)
            for sg in sg_data.get("SecurityGroups", []):
                for rule in sg.get("IpPermissions", []):
                    for ip_range in rule.get("IpRanges", []):
                        cidr = ip_range.get("CidrIp", "")
                        if cidr:
                            allowed_ips.append(cidr)
        return allowed_ips, None
    except json.JSONDecodeError as e:
        return [], f"Invalid AWS output: {e}"
    except subprocess.TimeoutExpired:
        return [], "AWS CLI timed out"
    except Exception as e:
        return [], str(e)


def get_azure_allowed_ips(resource_group: str, server_name: str) -> Tuple[List[str], Optional[str]]:
    """Get allowed IPs from Azure DB firewall (PostgreSQL/MySQL/SQL Server). Returns (ips, error_message)."""
    try:
        for cmd_prefix in [
            ["az", "postgres", "flexible-server", "firewall-rule", "list", "--resource-group", resource_group, "--name", server_name],
            ["az", "mysql", "flexible-server", "firewall-rule", "list", "--resource-group", resource_group, "--name", server_name],
            ["az", "sql", "server", "firewall-rule", "list", "--resource-group", resource_group, "--server", server_name],
        ]:
            result = run_subprocess_safe(
                cmd_prefix + ["--output", "json"],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if result.returncode == 0:
                rules = json.loads(result.stdout)
                allowed_ips = []
                for rule in rules:
                    start_ip = rule.get("startIpAddress", "")
                    end_ip = rule.get("endIpAddress", "")
                    if start_ip == end_ip:
                        allowed_ips.append(start_ip)
                    else:
                        allowed_ips.append(f"{start_ip}-{end_ip}")
                return allowed_ips, None
            last_error = (result.stderr or result.stdout or "az firewall-rule list failed").strip()
        return [], last_error
    except json.JSONDecodeError as e:
        return [], f"Invalid az output: {e}"
    except Exception as e:
        return [], str(e)


def detect_split_tunneling(cloud: Optional[str] = None) -> Tuple[bool, Dict[str, str]]:
    """
    Detect if VPN split-tunneling causes different IPs per cloud. Returns (detected, ip_dict).
    When cloud is 'gcp' or 'azure', only the general IP is checked (no AWS endpoint).
    When cloud is 'aws' or None, both general and AWS-facing IPs are checked.
    """
    ips: Dict[str, str] = {}
    try:
        r = run_subprocess_safe(
            ["curl", "-s", "--max-time", "3", "ifconfig.me"],
            capture_output=True, text=True, timeout=5,
        )
        if r.returncode == 0 and r.stdout.strip():
            ips["general"] = r.stdout.strip()
    except Exception:
        pass
    # Only check AWS-facing IP when cloud is AWS or unspecified (backward compat)
    if cloud is None or cloud == "aws":
        try:
            r = run_subprocess_safe(
                ["curl", "-s", "--max-time", "3", "checkip.amazonaws.com"],
                capture_output=True, text=True, timeout=5,
            )
            if r.returncode == 0 and r.stdout.strip():
                ips["aws"] = r.stdout.strip()
        except Exception:
            pass
    unique = set(v for v in ips.values() if v)
    return len(unique) > 1, ips


def get_all_your_ips(cloud: Optional[str] = None) -> Set[str]:
    """All detected IPs for the given cloud (only checks relevant endpoints; skips AWS when cloud is gcp/azure)."""
    _, ips_dict = detect_split_tunneling(cloud)
    return set(v for v in ips_dict.values() if v)
