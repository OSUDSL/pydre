from pathlib import Path
from abc import ABC, abstractmethod
from .core import DriveData
import polars as pl
import typing
from typing import Optional
from dataclasses import dataclass
from loguru import logger
from collections.abc import Iterable, Sequence
from polars.exceptions import ColumnNotFoundError


class ROIProcessor(ABC):
    @abstractmethod
    def split(
        self, sourcedrivedata: DriveData
    ) -> Sequence[DriveData]:
        """Splits the drivedata object according to the ROI specifications.

        Parameters:
            sourcedrivedata: input drivedata object

        Returns:
            list of drivedata objects after splitting
        """
        pass


def sliceByTime(
    begin: float, end: float, column: str, drive_data: pl.DataFrame
) -> pl.DataFrame:
    """
        args:
            begin: float defnining the start point of the slice
            end: float defining the end part of the slice
            column: which column in the drive_data frame to use for the time.  This is usually SimTime or VidTime.
            drive_data: polars DataFrame containing the data to be sliced

        returns:
            polars.DataFrame slice containing requested time slice

    Given a start and end and a column name that represents a time value, output the slice that contains
    only the specified data.
    """
    try:
        dataframeslice = drive_data.filter(
            pl.col(column).is_between(begin, end, closed="left")
        )
    except (KeyError, ColumnNotFoundError):
        logger.error("Problem in applying Time ROI to using time column " + column)
        dataframeslice = drive_data
    return dataframeslice


def _read_roi_csv(
    filename: Path | str, reader: str, required: Sequence[str], *, uppercase: bool = False
) -> pl.DataFrame:
    """Read a definition file and validate it before any drive is split.

    Args:
        filename: Path to the CSV definition.
        reader: ROI type to identify in diagnostics.
        required: Mandatory columns in display order.
        uppercase: Match headers in uppercase for spatial definitions.

    Returns:
        The parsed table, including any metadata columns.

    Raises:
        ValueError: A required header or cell is missing.
    """
    table = pl.read_csv(filename, raise_if_empty=False)
    headers = table.columns
    if uppercase:
        table = table.rename({name: name.upper() for name in headers})
    missing = [name for name in required if name not in table.columns]
    if missing:
        found = ", ".join(headers) or "(none)"
        raise ValueError(
            f"{reader} file {filename} is missing required columns: "
            f"{', '.join(missing)}. Found: {found}"
        )

    for name in required:
        column = table[name]
        empty = column.is_null()
        if column.dtype == pl.String:
            empty = empty | (column.str.strip_chars() == "")
        if empty.any():
            # CSV record numbers include the header, even for quoted multiline fields.
            row = empty.arg_max() + 2
            raise ValueError(f"{reader} file {filename}, row {row}: missing {name}")
    return table


class TimeROI(ROIProcessor):
    rois: dict
    rois_meta: set
    timecol: str

    def __init__(self, filename: Path | str, timecol: str = "DatTime", **kwargs):
        pl_rois = _read_roi_csv(filename, "TimeROI", ["ROI", "time_start", "time_end"])
        self.rois = {}
        self.rois_meta = set()
        self.timecol = timecol
        for row, r in enumerate(pl_rois.iter_rows(named=True), start=2):
            roi_definition = {}
            meta_values = [str(r["ROI"])]
            for k, v in r.items():
                if k == "time_start" or k == "time_end":
                    try:
                        roi_definition[k] = self.parseTimeStamp(v)
                    except (TypeError, ValueError) as exc:
                        raise ValueError(
                            f"TimeROI file {filename}, row {row}: invalid {k}. "
                            "Expected seconds, mm:ss or hh:mm:ss."
                        ) from exc
                elif k != "ROI":
                    roi_definition[k] = str(v)
                    meta_values.append(str(v))
                    self.rois_meta.add(k)
            roi_name = ":".join(meta_values)
            self.rois[roi_name] = roi_definition

    def split(
        self, sourcedrivedata: DriveData
    ) -> list[DriveData]:
        """
        return list of DriveData objects
        the 'roi' field of the objects will be filled with the roi tag listed
        in the roi definition file column name
        """
        output_list = []
        matching_rois = self.rois.copy()
        if len(self.rois_meta) > 0:
            for k, v in self.rois.items():
                for meta in self.rois_meta:
                    if str(v[meta]) != str(sourcedrivedata.metadata[meta]):
                        del matching_rois[k]
                        break

        for k, v in matching_rois.items():
            start = v["time_start"]
            end = v["time_end"]
            timecol = self.timecol
            new_data = sliceByTime(start, end, timecol, sourcedrivedata.data)
            if new_data.height > 0:
                new_ddata = DriveData(sourcedrivedata, new_data)
                new_ddata.roi = k
                output_list.append(new_ddata)
            else:
                logger.warning(
                    "ROI fails to qualify for {}, ignoring data".format(
                        sourcedrivedata.sourcefilename
                    )
                )
        return output_list

    @staticmethod
    def parseTimeStamp(duration: str | typing.SupportsFloat) -> float:
        # the string will have the format as:
        # hr:min:sec (example 1:15:10)
        # min:sec (example 02:32.34)
        # seconds (example 10.5)

        try:
            float_duration = float(duration)
            return float_duration
        except ValueError:
            duration = str(duration).strip()

        splits = duration.split(":")

        if len(splits) > 3:
            logger.error(
                f"Invalid time format: {duration}. Expected format is hr:min:sec, min:sec, or sec."
            )
            raise ValueError(f"Invalid time format: {duration}")

        if len(splits) == 3:
            hr, min, sec = splits
            time = int(hr) * 60 * 60 + int(min) * 60 + float(sec)
        elif len(splits) == 2:
            min, sec = splits
            time = 60 * int(min) + float(sec)
        else:
            sec = splits[0]
            time = float(sec)
        return time

    @staticmethod
    def from_ranges(ranges, column):
        obj = TimeROI.__new__(TimeROI)
        obj.ranges = ranges
        obj.roi_column = column
        obj.name_prefix = ""
        obj.rois_meta = []
        obj.rois = pl.DataFrame(
            {
                column: [r[0] for r in ranges],
                f"{column}_end": [r[1] for r in ranges],
                "roi": [f"roi{i}" for i in range(len(ranges))],
            }
        )
        return obj


@dataclass
class SpaceROIRegion:
    name: str
    x1: float
    x2: float
    y1: float
    y2: float

    @property
    def xmin(self) -> float:
        return min(self.x1, self.x2)

    @property
    def xmax(self) -> float:
        return max(self.x1, self.x2)

    @property
    def ymin(self) -> float:
        return min(self.y1, self.y2)

    @property
    def ymax(self) -> float:
        return max(self.y1, self.y2)


class SpaceROI(ROIProcessor):
    x_column_name = "XPos"
    y_column_name = "YPos"

    def __init__(self, filename: Path | str, nameprefix: str = "", **kwargs):
        coordinate_columns = ["X1", "X2", "Y1", "Y2"]
        pl_rois = _read_roi_csv(
            filename, "SpaceROI", ["ROI", *coordinate_columns], uppercase=True
        )
        try:
            pl_rois = pl_rois.with_columns(
                [pl.col(c).cast(pl.Float64) for c in coordinate_columns]
            )
        except pl.exceptions.InvalidOperationError as e:
            logger.error(f"SpaceROI file {filename} has non-numeric coordinate columns: {e}")
            raise ValueError(
                f"SpaceROI file {filename}. Coordinate columns must be numeric: {e}"
            ) from e

        self.roi_info: list[SpaceROIRegion] = [
            SpaceROIRegion(name=row["ROI"], x1=row["X1"], x2=row["X2"], y1=row["Y1"], y2=row["Y2"])
            for row in pl_rois.rows(named=True)
        ]
        self.name_prefix = nameprefix

    def split(self, sourcedrivedata: DriveData) -> Sequence[DriveData]:
        return_list: list[DriveData] = []

        for region in self.roi_info:
            region_data = sourcedrivedata.data.filter(
                pl.col(self.x_column_name).cast(pl.Float32).is_between(region.xmin, region.xmax)
                & pl.col(self.y_column_name).cast(pl.Float32).is_between(region.ymin, region.ymax)
            )

            if region_data.height == 0:
                logger.warning(
                    "No data for SubjectID: {}, Source: {},  ROI: {}".format(
                        sourcedrivedata.metadata["ParticipantID"],
                        sourcedrivedata.sourcefilename,
                        region.name,
                    )
                )
            else:
                logger.info(
                    "{} Line(s) read into ROI {} for Subject {} From file {}".format(
                        region_data.height,
                        region.name,
                        sourcedrivedata.metadata["ParticipantID"],
                        sourcedrivedata.sourcefilename,
                    )
                )
            new_ddata = DriveData(sourcedrivedata, region_data)
            new_ddata.roi = region.name
            return_list.append(new_ddata)

        return return_list


class ColumnROI(ROIProcessor):
    def __init__(self, columnname: str, **kwargs):
        if not isinstance(columnname, str):
            raise TypeError(f"Expected columnname to be str, got {type(columnname)}")
        self.roi_column = columnname

    def split(self, sourcedrivedata) -> Sequence[DriveData]:
        df = sourcedrivedata.data

        if self.roi_column not in df.columns:
            logger.error(
                f"Column '{self.roi_column}' not found in data for {sourcedrivedata.sourcefilename}"
            )
            raise KeyError(f"ROI column '{self.roi_column}' not found in data")

        df_valid = df.drop_nulls(subset=[self.roi_column])
        if df_valid.is_empty():
            return []

        result = []

        for gname, gdata in df_valid.group_by(self.roi_column):
            roi_name = str(gname[0])
            new_dd = sourcedrivedata.copy()
            new_dd.data = gdata
            new_dd.roi = roi_name
            new_dd.metadata["ROIName"] = roi_name
            result.append(new_dd)

        return result
