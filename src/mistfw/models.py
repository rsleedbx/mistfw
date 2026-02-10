"""
Minimal models for firewall operations.

Instance identity is provided via CLI (no Mist DB).
"""

from enum import Enum
from typing import Optional


class Cloud(str, Enum):
    """Supported cloud providers."""

    GCP = "gcp"
    AWS = "aws"
    AZURE = "azure"


class AzureDbType(str, Enum):
    """Azure database service (for firewall CLI)."""

    POSTGRES = "postgres"
    PG = "pg"
    MYSQL = "mysql"
    SQLSERVER = "sqlserver"
    SQLEXPRESS = "sqlexpress"


def azure_db_type_to_firewall_str(db_type: AzureDbType) -> str:
    """Normalize to firewall_manager db_type string."""
    v = db_type.value.lower()
    if v == "pg":
        return "postgres"
    return v


class InstanceSpec:
    """
    Instance identity for firewall operations (CLI-provided, no Mist DB).

    GCP: instance_id (Cloud SQL name), region, project
    AWS: instance_id (RDS identifier), region
    Azure: instance_id (server name), resource_group, db_type (postgres|mysql|sqlserver)
    """

    def __init__(
        self,
        cloud: Cloud,
        instance_id: str,
        region: str = "",
        project: Optional[str] = None,
        resource_group: Optional[str] = None,
        db_type: Optional[AzureDbType] = None,
    ):
        self.cloud = cloud
        self.instance_id = instance_id
        self.region = region or ""
        self.project = project
        self.resource_group = resource_group
        self.db_type = db_type or AzureDbType.POSTGRES

    @property
    def cloud_str(self) -> str:
        return self.cloud.value.lower()

    def validate(self) -> list[str]:
        """Return list of validation errors (empty if valid)."""
        errors = []
        if not self.instance_id:
            errors.append("instance_id is required")
        if self.cloud == Cloud.GCP and not self.region:
            errors.append("region is required for GCP")
        if self.cloud == Cloud.AWS and not self.region:
            errors.append("region is required for AWS")
        if self.cloud == Cloud.AZURE and not self.resource_group:
            errors.append("resource-group is required for Azure")
        return errors
