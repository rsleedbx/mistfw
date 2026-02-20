"""
mistfw CLI - Manage cloud database firewall rules (no Mist DB).

Instance identity is provided via CLI options: --cloud, --instance, --region, etc.
"""

import ipaddress
from typing import List, Optional

import typer
from rich.console import Console

from .firewall_manager import (
    update_aws_firewall,
    update_azure_firewall,
    update_gcp_firewall,
)
from .ip_checker import (
    detect_split_tunneling,
    get_all_your_ips,
    get_azure_allowed_ips,
    get_aws_allowed_ips,
    get_current_public_ip,
    get_gcp_allowed_ips,
)
from .models import AzureDbType, Cloud, InstanceSpec

console = Console()
app = typer.Typer(
    name="mistfw",
    help="Manage cloud database firewall rules (GCP Cloud SQL, AWS RDS, Azure DB). No Mist required.",
    add_completion=False,
)


def _normalize_cidrs(ip_list: List[str]) -> List[str]:
    """Normalize and deduplicate IP/CIDR; support Azure range format."""
    networks = set()
    for ip_str in ip_list:
        ip_str = ip_str.strip()
        if "-" in ip_str and "/" not in ip_str:
            try:
                start_s, end_s = ip_str.split("-", 1)
                start = ipaddress.IPv4Address(start_s.strip())
                end = ipaddress.IPv4Address(end_s.strip())
                for net in ipaddress.summarize_address_range(start, end):
                    networks.add(net)
                continue
            except Exception:
                continue
        if "/" not in ip_str:
            ip_str = f"{ip_str}/32"
        try:
            networks.add(ipaddress.ip_network(ip_str, strict=False))
        except ValueError:
            continue
    return [str(n) for n in sorted(networks)]


@app.command()
def show(
    cloud: Cloud = typer.Option(..., "--cloud", "-c", help="Cloud: gcp, aws, azure"),
    instance: str = typer.Option(..., "--instance", "-i", help="Instance name/ID"),
    region: str = typer.Option("", "--region", "-r", help="Region (GCP/AWS)"),
    project: Optional[str] = typer.Option(None, "--project", "-p", help="GCP project"),
    resource_group: Optional[str] = typer.Option(None, "--resource-group", "--rg", help="Azure resource group"),
    db_type: AzureDbType = typer.Option(AzureDbType.POSTGRES, "--db-type", help="Azure: postgres|mysql|sqlserver"),
):
    """Show current firewall allowlist for the instance."""
    spec = InstanceSpec(cloud=cloud, instance_id=instance, region=region, project=project, resource_group=resource_group or "", db_type=db_type)
    errs = spec.validate()
    if errs:
        for e in errs:
            console.print(f"[red]❌ {e}[/red]")
        raise typer.Exit(1)
    console.print(f"\n[cyan]🔥 Firewall rules for {spec.instance_id} ({spec.cloud_str.upper()})[/cyan]\n")
    allowed: List[str] = []
    err: Optional[str] = None
    if spec.cloud == Cloud.GCP:
        allowed, err = get_gcp_allowed_ips(spec.instance_id, spec.region)
    elif spec.cloud == Cloud.AWS:
        allowed, err = get_aws_allowed_ips(spec.instance_id, spec.region)
    elif spec.cloud == Cloud.AZURE:
        allowed, err = get_azure_allowed_ips(spec.resource_group, spec.instance_id)
    if err:
        console.print(f"[red]❌ {err}[/red]")
        raise typer.Exit(1)
    if not allowed:
        console.print("[yellow]No rules (empty allowlist)[/yellow]")
        return
    console.print("[green]Allowed IP ranges:[/green]")
    for ip in sorted(allowed):
        console.print(f"   • {ip}")
    console.print()


@app.command()
def add(
    cidrs: Optional[str] = typer.Option(None, "--cidrs", help="Comma or space-separated IP/CIDR ranges to add"),
    myip: bool = typer.Option(False, "--myip", help="Add your current IP(s), including split-tunnel IPs (e.g. AWS vs general)"),
    cloud: Cloud = typer.Option(..., "--cloud", "-c"),
    instance: str = typer.Option(..., "--instance", "-i"),
    region: str = typer.Option("", "--region", "-r"),
    project: Optional[str] = typer.Option(None, "--project", "-p"),
    resource_group: Optional[str] = typer.Option(None, "--resource-group", "--rg"),
    db_type: AzureDbType = typer.Option(AzureDbType.POSTGRES, "--db-type"),
):
    """Add IP/CIDR ranges to the firewall (keeps existing rules)."""
    spec = InstanceSpec(cloud=cloud, instance_id=instance, region=region, project=project, resource_group=resource_group or "", db_type=db_type)
    errs = spec.validate()
    if errs:
        for e in errs:
            console.print(f"[red]❌ {e}[/red]")
        raise typer.Exit(1)
    new_ips = []
    if myip:
        my_ips = get_all_your_ips(spec.cloud_str)  # only check IPs relevant to this cloud
        if not my_ips:
            console.print("[red]❌ Could not detect your IP (--myip)[/red]")
            raise typer.Exit(1)
        new_ips.extend(f"{ip}/32" for ip in my_ips)
    if cidrs:
        new_ips.extend(_normalize_cidrs(cidrs.replace(",", " ").split()))
    new_ips = _normalize_cidrs(new_ips) if new_ips else []
    if not new_ips:
        console.print("[red]❌ Provide --cidrs and/or --myip[/red]")
        raise typer.Exit(1)
    # Get current
    current: List[str] = []
    if spec.cloud == Cloud.GCP:
        current, err = get_gcp_allowed_ips(spec.instance_id, spec.region)
    elif spec.cloud == Cloud.AWS:
        current, err = get_aws_allowed_ips(spec.instance_id, spec.region)
    elif spec.cloud == Cloud.AZURE:
        current, err = get_azure_allowed_ips(spec.resource_group, spec.instance_id)
    else:
        err = None
    if err:
        console.print(f"[red]❌ {err}[/red]")
        raise typer.Exit(1)
    combined = _normalize_cidrs(list(current) + new_ips)
    # Update
    if spec.cloud == Cloud.GCP:
        success, msg = update_gcp_firewall(spec.instance_id, spec.region, spec.project or "", current_ip=None, desired_ips=combined)
    elif spec.cloud == Cloud.AWS:
        success, msg = update_aws_firewall(spec.instance_id, spec.region, current_ip=None, desired_ips=combined)
    elif spec.cloud == Cloud.AZURE:
        from .models import azure_db_type_to_firewall_str
        dt = azure_db_type_to_firewall_str(spec.db_type)
        success = True
        msg = ""
        for ip in new_ips:
            ok, m = update_azure_firewall(spec.resource_group, spec.instance_id, current_ip=ip, old_ips=None, db_type=dt)
            if not ok:
                success = False
                msg = m
                break
        if success:
            msg = f"✅ Added {len(new_ips)} IP(s)"
    else:
        success, msg = False, "Unsupported cloud"
    if success:
        console.print(f"[green]{msg}[/green]")
    else:
        console.print(f"[red]{msg}[/red]")
        raise typer.Exit(1)


@app.command()
def replace(
    cidrs: str = typer.Option(..., "--cidrs", help="Comma or space-separated IP/CIDR ranges (replaces all rules)"),
    yes: bool = typer.Option(False, "--yes", "-y", help="Skip confirmation"),
    cloud: Cloud = typer.Option(..., "--cloud", "-c"),
    instance: str = typer.Option(..., "--instance", "-i"),
    region: str = typer.Option("", "--region", "-r"),
    project: Optional[str] = typer.Option(None, "--project", "-p"),
    resource_group: Optional[str] = typer.Option(None, "--resource-group", "--rg"),
    db_type: AzureDbType = typer.Option(AzureDbType.POSTGRES, "--db-type"),
):
    """Replace all firewall rules with the given CIDRs."""
    spec = InstanceSpec(cloud=cloud, instance_id=instance, region=region, project=project, resource_group=resource_group or "", db_type=db_type)
    errs = spec.validate()
    if errs:
        for e in errs:
            console.print(f"[red]❌ {e}[/red]")
        raise typer.Exit(1)
    new_ips = _normalize_cidrs(cidrs.replace(",", " ").split())
    if not new_ips:
        console.print("[red]❌ No valid CIDRs in --cidrs[/red]")
        raise typer.Exit(1)
    if not yes:
        typer.confirm("Replace ALL existing firewall rules with these IPs?", abort=True)
    if spec.cloud == Cloud.GCP:
        success, msg = update_gcp_firewall(spec.instance_id, spec.region, spec.project or "", current_ip=None, desired_ips=new_ips)
    elif spec.cloud == Cloud.AWS:
        success, msg = update_aws_firewall(spec.instance_id, spec.region, current_ip=None, desired_ips=new_ips)
    elif spec.cloud == Cloud.AZURE:
        from .models import azure_db_type_to_firewall_str
        dt = azure_db_type_to_firewall_str(spec.db_type)
        current_list, az_err = get_azure_allowed_ips(spec.resource_group, spec.instance_id)
        if az_err:
            console.print(f"[red]❌ {az_err}[/red]")
            raise typer.Exit(1)
        # Remove all existing rules in one call
        if current_list:
            update_azure_firewall(spec.resource_group, spec.instance_id, current_ip=None, old_ips=current_list, db_type=dt)
        success = True
        msg = ""
        for ip in new_ips:
            ok, m = update_azure_firewall(spec.resource_group, spec.instance_id, current_ip=ip, old_ips=None, db_type=dt)
            if not ok:
                success = False
                msg = m
                break
        if success:
            msg = f"✅ Replaced with {len(new_ips)} IP(s)"
    else:
        success, msg = False, "Unsupported cloud"
    if success:
        console.print(f"[green]{msg}[/green]")
    else:
        console.print(f"[red]{msg}[/red]")
        raise typer.Exit(1)


@app.command()
def myip(
    cloud: Optional[Cloud] = typer.Option(None, "--cloud", "-c", help="Show IP for this cloud context"),
    instance: Optional[str] = typer.Option(None, "--instance", "-i", help="Check if your IP is in this instance's firewall"),
    region: str = typer.Option("", "--region", "-r"),
    project: Optional[str] = typer.Option(None, "--project", "-p"),
    resource_group: Optional[str] = typer.Option(None, "--resource-group", "--rg"),
    db_type: AzureDbType = typer.Option(AzureDbType.POSTGRES, "--db-type"),
):
    """Show your current IP and optional split-tunneling / firewall check."""
    general = get_current_public_ip()
    if not general:
        console.print("[red]❌ Could not detect public IP[/red]")
        raise typer.Exit(1)
    console.print(f"\n[green]📍 Your public IP:[/green] {general}\n")
    cloud_for_ip = cloud.value if cloud else None  # skip AWS check when cloud is GCP/Azure
    is_split, ips_dict = detect_split_tunneling(cloud_for_ip)
    if is_split and ips_dict:
        console.print("[yellow]⚠️  Split-tunneling may be in effect (different IPs per destination)[/yellow]")
        for k, v in sorted(ips_dict.items()):
            console.print(f"   • {k}: {v}")
        console.print()
    if instance and cloud:
        spec = InstanceSpec(cloud=cloud, instance_id=instance, region=region, project=project, resource_group=resource_group or "", db_type=db_type)
        errs = spec.validate()
        if errs:
            console.print("[yellow]Skipping firewall check (missing options)[/yellow]")
            return
        firewall_ips: List[str] = []
        fw_err: Optional[str] = None
        if spec.cloud == Cloud.GCP:
            firewall_ips, fw_err = get_gcp_allowed_ips(spec.instance_id, spec.region)
        elif spec.cloud == Cloud.AWS:
            firewall_ips, fw_err = get_aws_allowed_ips(spec.instance_id, spec.region)
        elif spec.cloud == Cloud.AZURE:
            firewall_ips, fw_err = get_azure_allowed_ips(spec.resource_group, spec.instance_id)
        if fw_err:
            console.print(f"[red]❌ {fw_err}[/red]")
        elif firewall_ips:
            if general in firewall_ips or f"{general}/32" in firewall_ips or any(general == p.replace("/32", "") for p in firewall_ips):
                console.print(f"[green]✅ Your IP is in the firewall allowlist for {spec.instance_id}[/green]")
            else:
                console.print(f"[red]❌ Your IP is NOT in the firewall allowlist for {spec.instance_id}[/red]")
                cidr = f"{general}/32"
                parts = ["mistfw add", f"--cidrs {cidr}", f"--cloud {spec.cloud_str}", f"--instance {spec.instance_id}"]
                if spec.cloud == Cloud.AWS and spec.region:
                    parts.append(f"--region {spec.region}")
                elif spec.cloud == Cloud.GCP and spec.region:
                    parts.append(f"--region {spec.region}")
                    if spec.project:
                        parts.append(f"--project {spec.project}")
                elif spec.cloud == Cloud.AZURE and spec.resource_group:
                    parts.append(f"--resource-group {spec.resource_group}")
                # Format with backslash continuation so copy-paste works when terminal wraps
                cmd_one_line = " \\\n  ".join(parts)
                console.print("[dim]Add with:[/dim]")
                console.print(f"[dim]  {cmd_one_line}[/dim]")
        else:
            console.print(f"[yellow]No firewall rules (empty allowlist) for {spec.instance_id}[/yellow]")


def main() -> None:
    app()


if __name__ == "__main__":
    main()
