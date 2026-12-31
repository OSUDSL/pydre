"""Checks for CSV definition errors before ROI processing begins."""

from pathlib import Path

import polars as pl
import pytest

from pydre.core import DriveData
from pydre.project import Project
from pydre.rois import SpaceROI, TimeROI


@pytest.mark.parametrize(
    "reader, header, missing",
    [
        (TimeROI, "ROI,start,end", ["time_start", "time_end"]),
        (TimeROI, "roi,time_start,time_end", ["ROI"]),
        (TimeROI, "ROI;time_start;time_end", ["ROI", "time_start", "time_end"]),
        (SpaceROI, "ROI,x1,y1", ["X2", "Y2"]),
        (SpaceROI, "region,X1,X2,Y1,Y2", ["ROI"]),
    ],
)
def test_incomplete_headers(tmp_path, reader, header, missing):
    """Report every missing field even with no data rows to trigger a lookup."""
    path = tmp_path / "wrong file.csv"
    path.write_text(header + "\n", encoding="utf-8")
    with pytest.raises(ValueError) as exc:
        reader(path)
    message = str(exc.value)
    assert str(path) in message
    assert reader.__name__ in message
    assert ", ".join(missing) in message
    assert header.split(",")[0] in message


@pytest.mark.parametrize("reader", [TimeROI, SpaceROI])
def test_empty_file(tmp_path, reader):
    """Name the empty definition and show the expected columns."""
    path = tmp_path / "empty.csv"
    path.touch()
    with pytest.raises(ValueError) as exc:
        reader(str(path))
    assert str(path) in str(exc.value)
    expected = "time_start" if reader is TimeROI else "X1"
    assert expected in str(exc.value)


@pytest.mark.parametrize(
    "reader, content, column",
    [
        (TimeROI, "ROI,time_start,time_end\nA,0,1\nB,,2", "time_start"),
        (TimeROI, "ROI,time_start,time_end\nA,0,1\nB,1,bad", "time_end"),
        (TimeROI, "ROI,time_start,time_end\nA,0,1\n,1,2", "ROI"),
        (SpaceROI, "roi,x1,x2,y1,y2\nA,0,1,0,1\nB,0,,0,1", "X2"),
        (SpaceROI, 'roi,x1,x2,y1,y2\n"A\nB",0,1,0,1\n"  ",0,2,0,1', "ROI"),
    ],
)
def test_invalid_cell(tmp_path, reader, content, column):
    """The diagnostic locates the bad record without dumping other data."""
    path = tmp_path / "regions.csv"
    path.write_text(content + "\n", encoding="utf-8")
    with pytest.raises(ValueError) as exc:
        reader(path)
    message = str(exc.value)
    assert str(path) in message
    assert "row 3" in message
    assert column in message


@pytest.mark.parametrize("reader", [TimeROI, SpaceROI])
def test_io_errors_remain_distinct(tmp_path, reader):
    """A missing file should still be an I/O error."""
    with pytest.raises(FileNotFoundError):
        reader(tmp_path / "absent.csv")


def test_valid_header_without_regions(tmp_path):
    """A header-only file with all required names defines no regions."""
    path = tmp_path / "valid.csv"
    path.write_text("ROI,time_start,time_end\n", encoding="utf-8")
    assert TimeROI(path).rois == {}
    path.write_text("X1,y2,roi,Y1,x2\n", encoding="utf-8")
    assert SpaceROI(path).roi_info == []


def test_numeric_time_label(tmp_path):
    """A numeric label inferred by Polars can still form a region name."""
    path = tmp_path / "times.csv"
    path.write_text("ROI,time_start,time_end\n7,1.5,2.5\n", encoding="utf-8")
    assert TimeROI(path).rois == {"7": {"time_start": 1.5, "time_end": 2.5}}


def test_metadata_filter_uses_original_case(tmp_path):
    """Mixed-case metadata headers and valid timestamp formats still work."""
    path = tmp_path / "timing.csv"
    path.write_text(
        "ScenarioName,time_end,ROI,time_start\nTrip,00:02,A,0\n", encoding="utf-8"
    )
    drive = DriveData.init_test(pl.DataFrame({"DatTime": [1.0]}), Path("input.dat"))
    drive.metadata = {"ScenarioName": "Trip"}
    assert [d.roi for d in TimeROI(path).split(drive)] == ["A:Trip"]


def test_project_reports_wrong_file_before_split(tmp_path):
    """Resolve a project-relative path and diagnose the CSV before using drive data."""
    project_path = tmp_path / "sample.toml"
    project_path.write_text('title = "ROI check"\n', encoding="utf-8")
    path = tmp_path / "space.csv"
    path.write_text("ROI,X1,Y1,X2,Y2\nA,0,0,1,1\n", encoding="utf-8")
    project = Project(project_path)
    with pytest.raises(ValueError) as exc:
        project.processROI({"type": "time", "filename": path.name}, DriveData())
    assert str(path) in str(exc.value)
    assert "time_start, time_end" in str(exc.value)
