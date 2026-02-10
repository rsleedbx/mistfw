"""
Update cloud database firewall rules (GCP Cloud SQL, AWS RDS, Azure DB).

Uses cloud CLIs (gcloud, aws, az). No Mist dependency.
"""

import json
import subprocess
from typing import List, Optional, Tuple

from .subprocess_utils import run_subprocess_safe


def update_gcp_firewall(
    instance_name: str,
    region: str,
    project: str,
    current_ip: Optional[str] = None,
    desired_ips: Optional[List[str]] = None,
) -> Tuple[bool, str]:
    """
    Update GCP Cloud SQL authorized networks.
    If desired_ips is set, replaces all; otherwise adds current_ip to existing.
    """
    try:
        result = run_subprocess_safe(
            ["gcloud", "sql", "instances", "describe", instance_name, "--format=json"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode != 0:
            return False, f"Failed to describe instance: {result.stderr}"
        data = json.loads(result.stdout)
        settings = data.get("settings", {})
        ip_config = settings.get("ipConfiguration", {})
        authorized_networks = ip_config.get("authorizedNetworks", [])
        new_networks = []
        if desired_ips is not None:
            new_networks = [ip for ip in desired_ips if ip]
        else:
            for network in authorized_networks:
                v = network.get("value", "")
                if v:
                    new_networks.append(v)
            if current_ip:
                cidr = f"{current_ip}/32"
                if cidr not in new_networks:
                    new_networks.append(cidr)
        networks_str = ",".join(new_networks)
        if new_networks:
            result = run_subprocess_safe(
                [
                    "gcloud",
                    "sql",
                    "instances",
                    "patch",
                    instance_name,
                    "--authorized-networks",
                    networks_str,
                    "--quiet",
                ],
                capture_output=True,
                text=True,
                timeout=300,
            )
            if result.returncode == 0:
                return True, f"✅ Firewall updated: {networks_str}"
            return False, f"❌ Failed to update firewall: {result.stderr}"
        return True, "✅ No change"
    except subprocess.TimeoutExpired:
        return False, f"❌ GCP firewall update timed out (instance may be busy). Retry or: gcloud sql instances patch {instance_name} --authorized-networks=<your-ip>/32"
    except Exception as e:
        return False, f"❌ Error updating GCP firewall: {e}"


def update_aws_firewall(
    instance_id: str,
    region: str,
    current_ip: Optional[str] = None,
    desired_ips: Optional[List[str]] = None,
) -> Tuple[bool, str]:
    """
    Update AWS RDS security group rules.
    If desired_ips is set, replaces all rules for the DB port; otherwise adds current_ip.
    """
    try:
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
            return False, f"Failed to describe RDS instance: {result.stderr}"
        data = json.loads(result.stdout)
        instances = data.get("DBInstances", [])
        if not instances:
            return False, "RDS instance not found"
        vpc_sgs = instances[0].get("VpcSecurityGroups", [])
        if not vpc_sgs:
            return False, "No security groups found"
        security_group_id = vpc_sgs[0]["VpcSecurityGroupId"]
        port = instances[0].get("Endpoint", {}).get("Port", 3306)
        if desired_ips is not None:
            sg_result = run_subprocess_safe(
                [
                    "aws",
                    "ec2",
                    "describe-security-groups",
                    "--group-ids",
                    security_group_id,
                    "--region",
                    region,
                    "--output",
                    "json",
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )
            current_ips = []
            if sg_result.returncode == 0:
                sg_data = json.loads(sg_result.stdout)
                for sg in sg_data.get("SecurityGroups", []):
                    for rule in sg.get("IpPermissions", []):
                        if rule.get("FromPort") == port and rule.get("ToPort") == port:
                            for ip_range in rule.get("IpRanges", []):
                                cidr = ip_range.get("CidrIp", "")
                                if cidr:
                                    current_ips.append(cidr)
            for ip in current_ips:
                if ip not in desired_ips:
                    run_subprocess_safe(
                        [
                            "aws",
                            "ec2",
                            "revoke-security-group-ingress",
                            "--group-id",
                            security_group_id,
                            "--protocol",
                            "tcp",
                            "--port",
                            str(port),
                            "--cidr",
                            ip,
                            "--region",
                            region,
                        ],
                        capture_output=True,
                        timeout=10,
                    )
            for ip in desired_ips:
                if not ip:
                    continue
                ip_cidr = ip if "/" in ip else f"{ip}/32"
                if ip_cidr not in current_ips:
                    run_subprocess_safe(
                        [
                            "aws",
                            "ec2",
                            "authorize-security-group-ingress",
                            "--group-id",
                            security_group_id,
                            "--protocol",
                            "tcp",
                            "--port",
                            str(port),
                            "--cidr",
                            ip_cidr,
                            "--region",
                            region,
                        ],
                        capture_output=True,
                        timeout=10,
                    )
            return True, f"✅ Firewall updated: {len(desired_ips)} IPs"
        if current_ip:
            cidr = f"{current_ip}/32"
            result = run_subprocess_safe(
                [
                    "aws",
                    "ec2",
                    "authorize-security-group-ingress",
                    "--group-id",
                    security_group_id,
                    "--protocol",
                    "tcp",
                    "--port",
                    str(port),
                    "--cidr",
                    cidr,
                    "--region",
                    region,
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )
            if result.returncode == 0:
                return True, f"✅ Added {cidr}"
            if "already exists" in (result.stderr or ""):
                return True, f"✅ IP {cidr} already in security group"
            return False, f"❌ Failed: {result.stderr}"
        return False, "❌ No current_ip or desired_ips specified"
    except Exception as e:
        return False, f"❌ Error updating AWS firewall: {e}"


def _cidr_to_range(cidr: str) -> Tuple[str, str]:
    import ipaddress
    try:
        network = ipaddress.ip_network(cidr, strict=False)
        return str(network.network_address), str(network.broadcast_address)
    except Exception:
        return cidr, cidr


def update_azure_firewall(
    resource_group: str,
    server_name: str,
    current_ip: Optional[str] = None,
    old_ips: Optional[List[str]] = None,
    db_type: str = "postgres",
) -> Tuple[bool, str]:
    """
    Update Azure database firewall rules.
    db_type: 'postgres'|'pg'|'mysql'|'sqlserver'|'sqlexpress'
    """
    try:
        if db_type in ("pg",):
            db_type = "postgres"
        if db_type == "postgres":
            cmd_prefix = ["az", "postgres", "flexible-server", "firewall-rule"]
        elif db_type == "mysql":
            cmd_prefix = ["az", "mysql", "flexible-server", "firewall-rule"]
        elif db_type in ("sqlserver", "sqlexpress"):
            cmd_prefix = ["az", "sql", "server", "firewall-rule"]
        else:
            return False, f"Unsupported db_type: {db_type}"
        list_cmd = cmd_prefix + ["list", "--resource-group", resource_group]
        if db_type in ("sqlserver", "sqlexpress"):
            list_cmd.extend(["--server", server_name])
        else:
            list_cmd.extend(["--name", server_name])
        list_cmd += ["--output", "json"]
        if old_ips:
            result = run_subprocess_safe(list_cmd, capture_output=True, text=True, timeout=10)
            if result.returncode == 0:
                rules = json.loads(result.stdout)
                for rule in rules:
                    start_ip = rule.get("startIpAddress", "")
                    end_ip = rule.get("endIpAddress", "")
                    rule_fmt = start_ip if start_ip == end_ip else f"{start_ip}-{end_ip}"
                    if rule_fmt in old_ips or start_ip in old_ips:
                        rule_name = rule.get("name")
                        if db_type in ("sqlserver", "sqlexpress"):
                            delete_cmd = cmd_prefix + ["delete", "--resource-group", resource_group, "--server", server_name, "--name", rule_name]
                        else:
                            delete_cmd = cmd_prefix + ["delete", "--resource-group", resource_group, "--name", server_name, "--rule-name", rule_name, "--yes"]
                        run_subprocess_safe(delete_cmd, capture_output=True, timeout=10)
        if not current_ip:
            return True, "✅ Removed specified IP(s)" if old_ips else (False, "❌ No current_ip and no old_ips")
        start_ip, end_ip = _cidr_to_range(current_ip)
        rule_name = f"allow-ip-{start_ip.replace('.', '-')}"
        if start_ip != end_ip:
            rule_name += f"-to-{end_ip.split('.')[-1]}"
        if db_type in ("sqlserver", "sqlexpress"):
            result = run_subprocess_safe(
                cmd_prefix
                + [
                    "create",
                    "--resource-group",
                    resource_group,
                    "--server",
                    server_name,
                    "--name",
                    rule_name,
                    "--start-ip-address",
                    start_ip,
                    "--end-ip-address",
                    end_ip,
                ],
                capture_output=True,
                text=True,
                timeout=30,
            )
        else:
            result = run_subprocess_safe(
                cmd_prefix
                + [
                    "create",
                    "--resource-group",
                    resource_group,
                    "--name",
                    server_name,
                    "--rule-name",
                    rule_name,
                    "--start-ip-address",
                    start_ip,
                    "--end-ip-address",
                    end_ip,
                ],
                capture_output=True,
                text=True,
                timeout=30,
            )
        if result.returncode == 0:
            return True, f"✅ Added {current_ip}"
        if "already exists" in (result.stderr or "") or "AlreadyExists" in (result.stderr or ""):
            return True, f"✅ IP {current_ip} already in firewall"
        return False, f"❌ Failed: {result.stderr}"
    except Exception as e:
        return False, f"❌ Error updating Azure firewall: {e}"
