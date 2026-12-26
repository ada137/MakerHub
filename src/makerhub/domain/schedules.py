"""A daily wall-clock slot and the evidence needed to manage one library's own backups."""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from enum import StrEnum
from pathlib import Path
import re

from makerhub.domain.catalog import CatalogError

type Identity = tuple[int, int]
MAX_KEEP = 365


class FolderChanged(CatalogError):
    """The confirmed destination cannot be pinned and verified."""


class Issue(StrEnum):
    NONE = ""
    INTERRUPTED = "interrupted"
    DESTINATION = "destination"
    BACKUP = "backup"
    SPACE = "space"
    CANCELLED = "cancelled"
    RETENTION = "retention"

    @property
    def message(self) -> str:
        return {
            Issue.NONE: "",
            Issue.INTERRUPTED: "The previous automatic backup was interrupted. Check the folder and retry.",
            Issue.DESTINATION: "The backup folder is unavailable or changed. Reconnect it or choose a new folder.",
            Issue.BACKUP: "Automatic backup failed. Check the library files, drive space and folder permissions.",
            Issue.SPACE: "Not enough space for an automatic backup. Free space or change the destination.",
            Issue.CANCELLED: "Automatic backup cancelled. Retry or wait for the next scheduled time.",
            Issue.RETENTION: "Backup verified. Older copies could not be safely removed. Check the backup folder.",
        }[self]


@dataclass(frozen=True)
class Policy:
    daily: time = time(18)
    keep: int = 7

    def __post_init__(self) -> None:
        if (type(self.daily) is not time or self.daily.tzinfo or self.daily.second or self.daily.microsecond
                or type(self.keep) is not int or not 1 <= self.keep <= MAX_KEEP):
            raise CatalogError(f"Choose a local hour and minute and keep 1 to {MAX_KEEP} copies.")

    def slot(self, now: datetime) -> date:
        # Dates survive DST gaps, repeated hours and long periods with MakerHub closed.
        return now.date() if now.time() >= self.daily else now.date() - timedelta(days=1)


@dataclass(frozen=True)
class Target:
    owner: str
    parent: Path
    parent_id: Identity
    token: str
    library_name: str

    @property
    def folder(self) -> Path:
        return self.parent / f"MakerHub - {self.library_name[:40]} - {self.token[:10]}"


@dataclass(frozen=True)
class Copy:
    name: str
    identity: Identity
    size: int
    digest: str

    def __post_init__(self) -> None:
        if (not re.fullmatch(r"MakerHub-automatic-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{32}\.mhbackup", self.name)
                or type(self.size) is not int or self.size <= 0 or not re.fullmatch(r"[0-9a-f]{64}", self.digest)):
            raise ValueError("Invalid automatic backup record")


@dataclass(frozen=True)
class Schedule:
    target: Target
    folder_id: Identity
    policy: Policy
    through: date
    enabled: bool = True
    attempt: datetime | None = None
    verified: datetime | None = None
    issue: Issue = Issue.NONE
    copies: tuple[Copy, ...] = ()  # newest first in publication order, independent of clock changes

    def due(self, now: datetime) -> bool:
        return self.enabled and self.policy.slot(now) > self.through

    @property
    def next_run(self) -> datetime:
        return datetime.combine(self.through + timedelta(days=1), self.policy.daily)
