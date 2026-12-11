"""Structured research reports with numbered citations."""

from .builder import build_report
from .models import Report, ReportRequest

__all__ = ["Report", "ReportRequest", "build_report"]
