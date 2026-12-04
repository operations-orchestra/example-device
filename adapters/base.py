"""The source adapters still to be written. Skeleton: only the control-system archive adapter exists.

Each one implements ``record.SourceAdapter``. An adapter is the only code that talks to an
existing system. It reads, never writes, and hands the rest of the feed records in one shape
(``record.RawRecord``). Turning a raw record into Record entries happens after anonymization,
so an adapter never decides what the Record says.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Iterator

if TYPE_CHECKING:                  # annotations only: RawRecord and SourceAdapter live in record (Q22)
    from record import RawRecord

STATUS = "skeleton"
ROLE = "Reads one existing system, read-only, and returns its records in one shape."
EXAMPLE = {
    "input": "The logbook entry 4711 in the HCAL logbook: author Jane Doe, 2040-03-01 04:08, "
             "'HB occupancy shows a few hot towers around HBP02. Not stopping the run.', one plot attached",
    "output": "RawRecord(source='elog', native_id='4711', t_event=..., t_recorded=..., "
              "author='Jane Doe', text='HB occupancy shows ...', parts=['HBP02'], attachments=['plot.png'])",
    "produces": None,
}


class ElogAdapter:
    """Electronic logbook: shift and expert notes, with attachments (where incident plots live)."""

    source = "elog"

    def fetch(self, t0: int, t1: int, as_of: int) -> Iterator[RawRecord]:
        raise NotImplementedError

    def pointer(self, record: RawRecord) -> str:
        raise NotImplementedError


class CertificationAdapter:
    """Data certification: good or bad per subsystem and lumisection range, with the cause typed."""

    source = "certification"

    def fetch(self, t0: int, t1: int, as_of: int) -> Iterator[RawRecord]:
        raise NotImplementedError

    def pointer(self, record: RawRecord) -> str:
        raise NotImplementedError


class DowntimeAdapter:
    """The downtime database: interval, lost luminosity, category, short description."""

    source = "downtime"

    def fetch(self, t0: int, t1: int, as_of: int) -> Iterator[RawRecord]:
        raise NotImplementedError

    def pointer(self, record: RawRecord) -> str:
        raise NotImplementedError


class RunControlAdapter:
    """Run control: runs, configure attempts and their results, configuration changes."""

    source = "runcontrol"

    def fetch(self, t0: int, t1: int, as_of: int) -> Iterator[RawRecord]:
        raise NotImplementedError

    def pointer(self, record: RawRecord) -> str:
        raise NotImplementedError


class DataQualityAdapter:
    """Data-quality monitoring: histograms per run, as pointers; the plots relevant to an incident."""

    source = "dqm"

    def fetch(self, t0: int, t1: int, as_of: int) -> Iterator[RawRecord]:
        raise NotImplementedError

    def pointer(self, record: RawRecord) -> str:
        raise NotImplementedError
