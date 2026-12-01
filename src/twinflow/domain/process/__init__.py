"""The `process` domain: process project folders through the capsule registry (TF-007)."""

from twinflow.domain.process.adapter import PROCESS_DOMAIN, ProcessAdapter, process_adapter

__all__ = ["PROCESS_DOMAIN", "ProcessAdapter", "process_adapter"]
