from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from media_server.normalization import (
    Candidate,
    CandidateLists,
    CaptureDate,
    Misplaced,
    RenameProposal,
    build_lists,
    candidate,
    capture_date,
    proposed_name,
)

WARSAW = ZoneInfo("Europe/Warsaw")


# Rename candidates are selected by path


def test_camera_file_in_month_folder_is_a_candidate() -> None:
    assert candidate("2020/05/IMG_1234.JPG") == Candidate("2020/05/IMG_1234.JPG", 2020, 5, "IMG_1234.JPG")


@pytest.mark.parametrize("path", ["2020/05/20200512-143015.IMG_1234.jpg", "2020/05/20200512-143015-1.IMG_1234.jpg"])
def test_already_normalized_names_are_not_candidates(path: str) -> None:
    assert candidate(path) is None


@pytest.mark.parametrize(
    "path",
    [
        "Wakacje/2020/05/IMG_1.jpg",
        "2020/IMG_2.jpg",
        "2020/13/IMG_3.jpg",
        "2020/05/event/IMG_4.jpg",
        "2020/00/IMG_5.jpg",
        "20/05/IMG_6.jpg",
        "2020/5/IMG_7.jpg",
        "IMG_8.jpg",
    ],
)
def test_files_outside_a_root_level_month_folder_are_not_candidates(path: str) -> None:
    assert candidate(path) is None


def test_name_with_another_date_format_is_still_a_candidate() -> None:
    assert candidate("2020/05/IMG_20200512_143015.jpg") is not None
    assert candidate("2020/05/20200512_143015.jpg") is not None
    assert candidate("2020/05/20200512-1430.jpg") is not None


# Capture date comes from embedded metadata with ordered fallbacks


def test_primary_tag_wins_over_fallbacks() -> None:
    tags = {
        "XMP-photoshop:DateCreated": "2019:01:01 10:00:00",
        "ExifIFD:CreateDate": "2020:05:12 14:30:16",
        "ExifIFD:DateTimeOriginal": "2020:05:12 14:30:15",
    }
    assert capture_date(tags, WARSAW) == CaptureDate(datetime(2020, 5, 12, 14, 30, 15), "ExifIFD:DateTimeOriginal")


def test_keys_creation_date_precedes_exif_create_date() -> None:
    tags = {"ExifIFD:CreateDate": "2020:05:12 10:00:00", "Keys:CreationDate": "2020:05:12 14:30:15+02:00"}
    assert capture_date(tags, WARSAW).source_tag == "Keys:CreationDate"


def test_fallback_used_when_primary_tags_are_absent() -> None:
    tags = {"Track2:MediaCreateDate": "2020:05:12 13:00:00", "Track1:MediaCreateDate": "2020:05:12 12:30:15"}
    assert capture_date(tags, WARSAW) == CaptureDate(datetime(2020, 5, 12, 14, 30, 15), "Track1:MediaCreateDate")


@pytest.mark.parametrize("value", ["0000:00:00 00:00:00", "2020:13:01 00:00:00", "2020:05:12", "garbage", "", 20200512, None])
def test_zero_or_malformed_dates_are_ignored(value: object) -> None:
    tags = {"ExifIFD:DateTimeOriginal": value, "ExifIFD:CreateDate": "2020:05:12 14:30:15"}
    assert capture_date(tags, WARSAW) == CaptureDate(datetime(2020, 5, 12, 14, 30, 15), "ExifIFD:CreateDate")


def test_zero_quicktime_date_falls_back_to_media_create_date() -> None:
    tags = {"QuickTime:CreateDate": "0000:00:00 00:00:00", "Track1:MediaCreateDate": "2020:05:12 12:30:15"}
    assert capture_date(tags, WARSAW).source_tag == "Track1:MediaCreateDate"


def test_no_usable_date() -> None:
    assert capture_date({"SourceFile": "x.jpg", "File:FileModifyDate": "2020:05:12 14:30:15+02:00"}, WARSAW) is None


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("H264:DateTimeOriginal", "2020:05:12 14:30:15+02:00"),
        ("XMP-photoshop:DateCreated", "2020:05:12 14:30:15"),
        ("XMP-xmp:DateCreated", "2020:05:12 14:30:15.25+02:00"),
        ("PNG:CreationTime", "2020:05:12 14:30:15"),
    ],
)
def test_less_common_fallbacks_are_used_as_written(key: str, value: str) -> None:
    assert capture_date({key: value}, WARSAW) == CaptureDate(datetime(2020, 5, 12, 14, 30, 15), key)


# Capture time is expressed in local time


def test_tag_with_an_explicit_offset_keeps_its_wall_time() -> None:
    assert capture_date({"Keys:CreationDate": "2020:05:12 14:30:15+02:00"}, ZoneInfo("UTC")).time == datetime(2020, 5, 12, 14, 30, 15)


def test_utc_video_time_is_converted() -> None:
    assert capture_date({"QuickTime:CreateDate": "2020:05:12 12:30:15"}, WARSAW).time == datetime(2020, 5, 12, 14, 30, 15)


def test_winter_utc_video_time_uses_standard_time() -> None:
    assert capture_date({"QuickTime:CreateDate": "2020:01:12 12:30:15"}, WARSAW).time == datetime(2020, 1, 12, 13, 30, 15)


def test_conversion_crosses_a_month_boundary() -> None:
    assert capture_date({"Track1:MediaCreateDate": "2020:05:31 23:30:00"}, WARSAW).time == datetime(2020, 6, 1, 1, 30)


def test_configured_zone_is_used_for_conversion() -> None:
    zone = ZoneInfo("America/New_York")
    assert capture_date({"QuickTime:CreateDate": "2020:05:12 12:30:15"}, zone).time == datetime(2020, 5, 12, 8, 30, 15)


# Proposed name format


def test_name_and_extension_case() -> None:
    assert proposed_name("IMG_1234.JPG", datetime(2020, 5, 12, 14, 30, 15), set()) == "20200512-143015.IMG_1234.jpg"


def test_name_uses_24_hour_time_and_keeps_inner_dots() -> None:
    assert proposed_name("clip.v2.MOV", datetime(2020, 5, 12, 9, 5, 1), set()) == "20200512-090501.clip.v2.mov"
    assert proposed_name("README", datetime(2020, 5, 12, 23, 0, 0), set()) == "20200512-230000.README"


def test_collision_uses_lowest_free_suffix_case_insensitively() -> None:
    taken = {"20200512-143015.img_1234.jpg", "20200512-143015-1.img_1234.jpg"}
    assert proposed_name("IMG_1234.JPG", datetime(2020, 5, 12, 14, 30, 15), taken) == "20200512-143015-2.IMG_1234.jpg"


# Bounded, deterministic candidate lists, misplaced files


def _lookup(dates: dict[str, datetime], calls: list[list[str]] | None = None):
    def lookup(batch: list[Candidate]) -> dict[str, CaptureDate | None]:
        if calls is not None:
            calls.append([item.relative_path for item in batch])
        return {
            item.relative_path: CaptureDate(dates[item.relative_path], "ExifIFD:DateTimeOriginal") if item.relative_path in dates else None
            for item in batch
        }

    return lookup


def test_collision_with_existing_file_in_index() -> None:
    paths = ["2020/05/20200512-143015.IMG_1234.jpg", "2020/05/IMG_1234.JPG"]
    lists = build_lists(paths, _lookup({"2020/05/IMG_1234.JPG": datetime(2020, 5, 12, 14, 30, 15)}))
    assert [proposal.proposed_name for proposal in lists.rename_candidates] == ["20200512-143015-1.IMG_1234.jpg"]


def test_collision_between_two_proposals_in_one_run() -> None:
    paths = ["2020/05/IMG_1.JPG", "2020/05/IMG_1.jpg"]
    moment = datetime(2020, 5, 12, 14, 30, 15)
    lists = build_lists(paths, _lookup(dict.fromkeys(paths, moment)))
    assert [proposal.proposed_name for proposal in lists.rename_candidates] == ["20200512-143015.IMG_1.jpg", "20200512-143015-1.IMG_1.jpg"]


def test_wrong_month_folder_is_misplaced() -> None:
    lists = build_lists(["2020/05/IMG_9.jpg"], _lookup({"2020/05/IMG_9.jpg": datetime(2019, 3, 2, 10, 0, 0)}))
    assert lists.rename_candidates == []
    assert lists.misplaced == [Misplaced("2020/05/IMG_9.jpg", "2019-03-02T10:00:00", "2019/03", "ExifIFD:DateTimeOriginal")]


def test_more_than_ten_qualifying_files_are_truncated_in_path_order() -> None:
    paths = sorted(f"2020/05/IMG_{index:03d}.jpg" for index in range(50))
    lists = build_lists(paths, _lookup(dict.fromkeys(paths, datetime(2020, 5, 1, 12, 0, 0))))
    assert [proposal.relative_path for proposal in lists.rename_candidates] == paths[:10]
    assert lists.rename_candidates_truncated and not lists.misplaced_truncated


def test_walk_stops_after_the_batch_in_which_both_lists_are_truncated() -> None:
    good = [f"2020/05/A_{index:03d}.jpg" for index in range(11)]
    wrong = [f"2020/05/B_{index:03d}.jpg" for index in range(11)]
    later = [f"2021/01/C_{index:03d}.jpg" for index in range(100)]
    dates = {**dict.fromkeys(good, datetime(2020, 5, 1)), **dict.fromkeys(wrong, datetime(2019, 1, 1))}
    dates.update(dict.fromkeys(later, datetime(2021, 1, 1)))
    calls: list[list[str]] = []
    lists = build_lists(sorted(good + wrong + later), _lookup(dates, calls), batch_size=5)
    assert lists.rename_candidates_truncated and lists.misplaced_truncated
    assert len(lists.rename_candidates) == len(lists.misplaced) == 10
    assert sum(len(call) for call in calls) == 25


def test_every_candidate_is_read_while_a_list_is_not_truncated() -> None:
    good = [f"2020/05/A_{index:03d}.jpg" for index in range(30)]
    wrong = ["2020/05/B_000.jpg"]
    dates = {**dict.fromkeys(good, datetime(2020, 5, 1)), **dict.fromkeys(wrong, datetime(2019, 1, 1))}
    calls: list[list[str]] = []
    lists = build_lists(sorted(good + wrong), _lookup(dates, calls), batch_size=5)
    assert lists.rename_candidates_truncated and not lists.misplaced_truncated and len(lists.misplaced) == 1
    assert sum(len(call) for call in calls) == 31


def test_progress_reports_copies_after_each_batch() -> None:
    paths = [f"2020/05/IMG_{index:03d}.jpg" for index in range(25)]
    seen: list[CandidateLists] = []
    lists = build_lists(paths, _lookup(dict.fromkeys(paths, datetime(2020, 5, 1))), batch_size=10, progress=seen.append)
    assert [len(item.rename_candidates) for item in seen] == [10, 10, 10]
    assert not seen[0].rename_candidates_truncated and seen[1].rename_candidates_truncated
    assert seen[-1] == lists and seen[-1].rename_candidates is not lists.rename_candidates


def test_files_without_dates_are_in_neither_list_and_non_candidates_are_not_looked_up() -> None:
    paths = ["2020/05/20200501-000000.done.jpg", "2020/05/nodate.jpg", "2020/05/ok.jpg", "other/IMG.jpg"]
    calls: list[list[str]] = []
    lists = build_lists(paths, _lookup({"2020/05/ok.jpg": datetime(2020, 5, 1, 8, 0, 0)}, calls))
    assert calls == [["2020/05/nodate.jpg", "2020/05/ok.jpg"]]
    assert lists.rename_candidates == [
        RenameProposal("2020/05/ok.jpg", "20200501-080000.ok.jpg", "2020-05-01T08:00:00", "ExifIFD:DateTimeOriginal")
    ]
    assert lists.misplaced == []


def test_stable_lists_without_changes() -> None:
    paths = sorted(f"2020/0{month}/IMG_{index}.jpg" for month in (4, 5) for index in range(15))
    lookup = _lookup(dict.fromkeys(paths, datetime(2020, 5, 3)))
    assert build_lists(paths, lookup) == build_lists(paths, lookup)
