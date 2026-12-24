from datetime import datetime
from zoneinfo import ZoneInfo

import pytest

from media_server.errors import MoveRuleViolation, NamingRuleViolation
from media_server.normalization import (
    Candidate,
    CandidateLists,
    CaptureDate,
    FormatFix,
    LocalTimeCamera,
    Location,
    Misplaced,
    RenameProposal,
    build_lists,
    candidate,
    capture_date,
    check_move_folder,
    find_format_fixes,
    locate,
    normalized_name,
    normalized_stem,
    prefix_date,
    repair_mojibake,
    required_name,
)

WARSAW = ZoneInfo("Europe/Warsaw")


# Dated folder zones


@pytest.mark.parametrize(
    ("path", "zone"),
    [
        ("2003/08/HPIM0225.JPG", "month"),
        ("2003/08/wakacje/HPIM0230.JPG", "event"),
        ("2003/HPIM0001.JPG", "reserved"),
        ("2003/08/wakacje/dzien1/a.jpg", "event"),
        ("2003/08/wakacje/dzien1/rano/a.jpg", "event"),
        ("2003/13/wakacje/dzien1/a.jpg", "free"),
        ("dokumenty/skan 01.PDF", "free"),
        ("2003/13/a.jpg", "free"),
        ("2003/8/a.jpg", "free"),
        ("2003/00/a.jpg", "free"),
        ("Wakacje/2003/08/a.jpg", "free"),
        ("a.jpg", "free"),
    ],
)
def test_zone_of_each_path(path: str, zone: str) -> None:
    assert locate(path).zone == zone


def test_location_of_an_event_file() -> None:
    assert locate("2003/08/wakacje/HPIM0230.JPG") == Location("event", 2003, 8, "2003/08/wakacje", "HPIM0230.JPG")


# Allowed capture months per folder


def test_month_folder_allows_only_its_month() -> None:
    location = locate("2003/08/a.jpg")
    assert location.allows(datetime(2003, 8, 31, 23, 59, 59))
    assert not location.allows(datetime(2003, 9, 1))
    assert not location.allows(datetime(2003, 7, 31))


def test_event_folder_allows_the_previous_and_the_next_month() -> None:
    location = locate("2003/08/wakacje/a.jpg")
    assert location.allows(datetime(2003, 7, 1)) and location.allows(datetime(2003, 9, 30, 23, 59, 59))
    assert not location.allows(datetime(2003, 10, 1)) and not location.allows(datetime(2003, 6, 30, 23, 59, 59))


def test_event_folder_year_boundary() -> None:
    location = locate("2006/12/sylwester/a.jpg")
    assert location.allowed_months == ((2006, 11), (2006, 12), (2007, 1))
    assert location.allows(datetime(2007, 1, 1, 0, 52, 57))
    january = locate("2007/01/sylwester/a.jpg")
    assert january.allowed_months == ((2006, 12), (2007, 1), (2007, 2))
    assert january.allows(datetime(2006, 12, 31, 23, 10))


@pytest.mark.parametrize("path", ["2003/HPIM0001.JPG", "dokumenty/a.jpg"])
def test_undated_zones_allow_no_month(path: str) -> None:
    assert locate(path).allowed_months == ()


# Mis-decoded UTF-8 names are repaired


@pytest.mark.parametrize(
    ("garbled", "repaired"), [("Obraz Å¼Ã³Å‚w", "Obraz żółw"), ("zaÅ¼Ã³Å‚Ä‡ gÄ™Å›lÄ… jaÅºÅ„", "zażółć gęślą jaźń"), ("Å\x81Ã³dÅº", "Łódź")]
)
def test_garbled_polish_letters_are_repaired(garbled: str, repaired: str) -> None:
    assert repair_mojibake(garbled) == repaired


@pytest.mark.parametrize("stem", ["IMG_1234", "Café", "żółw", "Å\ufffdÃ³dÅº", "naïve", ""])
def test_correct_names_are_not_changed(stem: str) -> None:
    assert repair_mojibake(stem) == stem


# Normalized stem


@pytest.mark.parametrize(
    ("stem", "expected"),
    [
        ("Moje   wakacje", "Moje_wakacje"),
        ("Obraz 002  ", "Obraz_002"),
        (" foto ", "foto"),
        ("a\u00a0b", "a_b"),
        ("a \t b", "a_b"),
        ("Kraków żółw", "Kraków_żółw"),
        ("Obraz Å¼Ã³Å‚w", "Obraz_żółw"),
        ("caÂ\u00a0va", "ca_va"),
        ("zo\u0301lw", "zólw"),
        ("IMG_1234", "IMG_1234"),
    ],
)
def test_normalized_stem(stem: str, expected: str) -> None:
    assert normalized_stem(stem) == expected


def test_nfc_composes_decomposed_letters() -> None:
    assert normalized_stem("zo\u0301lw") == "z\u00f3lw"


def test_empty_stem_has_no_normalized_name() -> None:
    assert normalized_stem("   ") == ""
    assert normalized_name("   .jpg", datetime(2020, 5, 12), set()) is None


# Rename candidates are selected by path


def test_camera_file_in_month_folder_is_a_candidate() -> None:
    assert candidate("2020/05/IMG_1234.JPG") == Candidate("2020/05/IMG_1234.JPG", 2020, 5, "IMG_1234.JPG")


@pytest.mark.parametrize(
    "path", ["2020/05/20200512-143015.IMG_1234.jpg", "2020/05/20200512-143015-1.IMG 1234.JPG", "2020/05/20201399-000000.x.jpg"]
)
def test_already_normalized_names_are_not_candidates(path: str) -> None:
    assert candidate(path) is None


@pytest.mark.parametrize(
    "path",
    [
        "Wakacje/2020/05/IMG_1.jpg",
        "2020/IMG_2.jpg",
        "2020/13/IMG_3.jpg",
        "2020/00/IMG_5.jpg",
        "20/05/IMG_6.jpg",
        "2020/5/IMG_7.jpg",
        "IMG_8.jpg",
    ],
)
def test_files_outside_a_root_level_month_folder_are_not_candidates(path: str) -> None:
    assert candidate(path) is None


def test_camera_file_in_an_event_folder_is_a_candidate() -> None:
    item = candidate("2020/05/event/IMG_4.jpg")
    assert item == Candidate("2020/05/event/IMG_4.jpg", 2020, 5, "IMG_4.jpg")
    assert item.folder == "2020/05/event"


@pytest.mark.parametrize("folder", ["2020/05/event/day1", "2020/05/event/day1/morning/camera"])
def test_camera_file_in_a_deeper_folder_is_a_candidate(folder: str) -> None:
    item = candidate(f"{folder}/IMG_4.jpg")
    assert item == Candidate(f"{folder}/IMG_4.jpg", 2020, 5, "IMG_4.jpg")
    assert item.folder == folder


@pytest.mark.parametrize("folder", ["2020/05/event/day1", "2020/05/event/day1/morning/camera"])
def test_deeper_folders_take_the_months_of_their_year_and_month(folder: str) -> None:
    location = locate(f"{folder}/a.jpg")
    assert location.allowed_months == ((2020, 4), (2020, 5), (2020, 6))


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


@pytest.mark.parametrize(
    ("tags", "moment", "source"),
    [
        ({"Nikon:DateTimeOriginal": "2010:08:06 17:50:55"}, datetime(2010, 8, 6, 17, 50, 55), "Nikon:DateTimeOriginal"),
        ({"RIFF:DateTimeOriginal": "2008:07:17 12:20:02"}, datetime(2008, 7, 17, 12, 20, 2), "RIFF:DateTimeOriginal"),
        (
            {"RIFF:DateCreated": "2011:01:28", "RIFF:TimeCreated": "21:53:40.000"},
            datetime(2011, 1, 28, 21, 53, 40),
            "RIFF:DateCreated+TimeCreated",
        ),
        (
            {"PNG:CreationTime": "2020:05:12 14:30:15", "Nikon:DateTimeOriginal": "2010:08:06 17:50:55"},
            datetime(2020, 5, 12, 14, 30, 15),
            "PNG:CreationTime",
        ),
    ],
)
def test_nikon_and_riff_dates_are_the_last_fallbacks(tags: dict[str, str], moment: datetime, source: str) -> None:
    assert capture_date(tags, ZoneInfo("Europe/Warsaw")) == CaptureDate(moment, source)


@pytest.mark.parametrize("key", ["RIFF:DateCreated", "RIFF:TimeCreated"])
def test_half_of_the_riff_date_pair_is_no_capture_date(key: str) -> None:
    value = "2011:01:28" if key == "RIFF:DateCreated" else "21:53:40.000"
    assert capture_date({key: value}, ZoneInfo("Europe/Warsaw")) is None


@pytest.mark.parametrize("key", ["QuickTime:CreateDate", "Track1:MediaCreateDate", "H264:DateTimeOriginal"])
def test_xmp_date_corrects_a_wrong_video_date(key: str) -> None:
    tags = {key: "2022:07:31 22:17:58", "XMP-photoshop:DateCreated": "2022:07:31 22:17:28+02:00"}
    date = capture_date(tags, WARSAW)
    assert date == CaptureDate(datetime(2022, 7, 31, 22, 17, 28), "XMP-photoshop:DateCreated")
    assert locate("2022/07/clip.MP4").allows(date.time)
    assert normalized_name("clip.MP4", date.time, set()) == "20220731-221728.clip.mp4"


@pytest.mark.parametrize("key", ["ExifIFD:DateTimeOriginal", "Keys:CreationDate", "ExifIFD:CreateDate"])
def test_exif_and_keys_dates_precede_xmp(key: str) -> None:
    tags = {"XMP-photoshop:DateCreated": "2019:01:01 10:00:00", key: "2020:05:12 14:30:15"}
    assert capture_date(tags, WARSAW) == CaptureDate(datetime(2020, 5, 12, 14, 30, 15), key)


def test_userdata_time_replaces_a_noon_xmp_date_on_the_same_day() -> None:
    # 2020/01/20200125 IMG_1328.mp4: the day was corrected in XMP, the iPhone time is in UserData
    tags = {
        "QuickTime:CreateDate": "2020:10:29 19:27:07",
        "UserData:DateTimeOriginal": "2020:01:25 14:21:56+01:00",
        "XMP-photoshop:DateCreated": "2020:01:25 12:00:00+01:00",
    }
    assert capture_date(tags, WARSAW) == CaptureDate(datetime(2020, 1, 25, 14, 21, 56), "UserData:DateTimeOriginal")


@pytest.mark.parametrize(
    ("xmp", "user_data"),
    [
        ("2020:01:25 12:00:00+01:00", "2020:01:24 14:21:56+01:00"),
        ("2020:01:25 12:00:01+01:00", "2020:01:25 14:21:56+01:00"),
        ("2020:01:25 12:00:00+01:00", None),
    ],
)
def test_xmp_date_is_kept_unless_noon_with_userdata_on_the_same_day(xmp: str, user_data: str | None) -> None:
    tags = {"XMP-photoshop:DateCreated": xmp, "QuickTime:CreateDate": "2020:10:29 19:27:07"}
    if user_data is not None:
        tags["UserData:DateTimeOriginal"] = user_data
    assert capture_date(tags, WARSAW).source_tag == "XMP-photoshop:DateCreated"


def test_xmp_date_without_a_time_is_skipped() -> None:
    tags = {"XMP-photoshop:DateCreated": "2019:08:10", "QuickTime:CreateDate": "2020:11:09 11:00:28"}
    assert capture_date(tags, WARSAW).source_tag == "QuickTime:CreateDate"


@pytest.mark.parametrize("key", ["QuickTime:CreateDate", "Track1:MediaCreateDate", "H264:DateTimeOriginal"])
def test_userdata_date_corrects_a_converted_video(key: str) -> None:
    tags = {key: "2020:11:09 11:00:28", "UserData:DateTimeOriginal": "2019:08:10 17:51:36+03:00"}
    date = capture_date(tags, WARSAW)
    assert date == CaptureDate(datetime(2019, 8, 10, 17, 51, 36), "UserData:DateTimeOriginal")
    assert locate("2019/08/IMG_0927.MP4").allows(date.time)
    assert normalized_name("IMG_0927.MP4", date.time, set()) == "20190810-175136.IMG_0927.mp4"


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("ExifIFD:DateTimeOriginal", "2019:11:10 09:43:11"),
        ("Keys:CreationDate", "2019:11:10 09:43:11+01:00"),
        ("ExifIFD:CreateDate", "2019:11:10 09:43:11"),
        ("XMP-photoshop:DateCreated", "2019:11:10 09:43:11+01:00"),
    ],
)
def test_primary_and_xmp_dates_precede_userdata(key: str, value: str) -> None:
    tags = {"UserData:DateTimeOriginal": "2019:11:10 09:40:00+01:00", key: value}
    assert capture_date(tags, WARSAW) == CaptureDate(datetime(2019, 11, 10, 9, 43, 11), key)


def test_userdata_date_without_a_time_is_skipped() -> None:
    tags = {"UserData:DateTimeOriginal": "2019:08:10", "QuickTime:CreateDate": "2020:11:09 11:00:28"}
    assert capture_date(tags, WARSAW).source_tag == "QuickTime:CreateDate"


def test_listed_camera_does_not_change_the_userdata_date() -> None:
    tags = {
        "UserData:DateTimeOriginal": "2006:12:31 23:52:57+01:00",
        "QuickTime:CreateDate": "2006:12:31 20:00:00",
        "Nikon:Make": "NIKON DIGITAL CAMERA",
        "Nikon:Model": "S3",
    }
    assert capture_date(tags, WARSAW, NIKON_S3) == CaptureDate(datetime(2006, 12, 31, 23, 52, 57), "UserData:DateTimeOriginal")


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


# Android recordings: the name holds the start, QuickTime CreateDate the end in UTC (real files from 2017/04 and 2018/11).


@pytest.mark.parametrize(
    ("name", "created", "duration", "start"),
    [
        ("20170422_151029.mp4", "2017:04:22 13:11:31", "60.65", datetime(2017, 4, 22, 15, 10, 29)),
        ("VID_20170423_092541.mp4", "2017:04:23 07:25:54", "12.672", datetime(2017, 4, 23, 9, 25, 41)),
        ("20181116_205241.mp4", "2018:11:16 19:53:33", "49.898", datetime(2018, 11, 16, 20, 52, 41)),
        ("20170423_091504 (2).mp4", "2017:04:23 07:15:10", "5.013", datetime(2017, 4, 23, 9, 15, 4)),
        # Phones of 2022 and 2023 name a video up to five seconds before the computed start (real files).
        ("20231007_134558.mp4", "2023:10:07 11:48:55", "173.8", datetime(2023, 10, 7, 13, 45, 58)),
        ("20230522_115722.mp4", "2023:05:22 10:00:08", "160.7", datetime(2023, 5, 22, 11, 57, 22)),
        ("20221224_195223.mp4", "2022:12:24 18:53:17", "50.5", datetime(2022, 12, 24, 19, 52, 23)),
        # Six seconds is the edge.
        ("20170423_091458.mp4", "2017:04:23 07:15:09", "5.0", datetime(2017, 4, 23, 9, 14, 58)),
        # The date and time without `_`, as another phone video app names it (real file from 2023/07).
        ("20230719225127.mp4", "2023:07:19 20:51:42", "13.0", datetime(2023, 7, 19, 22, 51, 27)),
        ("VID_20230719225127.mp4", "2023:07:19 20:51:42", "13.0", datetime(2023, 7, 19, 22, 51, 27)),
    ],
)
def test_android_video_takes_the_start_time_from_its_name(name: str, created: str, duration: str, start: datetime) -> None:
    tags = {"QuickTime:CreateDate": created, "QuickTime:Duration": duration}
    assert capture_date(tags, WARSAW, name=name) == CaptureDate(start, "QuickTime:CreateDate - QuickTime:Duration")


@pytest.mark.parametrize(
    ("name", "tags"),
    [
        # A Lumia writes the start: the date minus the length is half a minute before the name.
        ("20170112_17_33_39_Pro.mp4", {"QuickTime:CreateDate": "2017:01:12 16:33:40", "QuickTime:Duration": "36.4240625"}),
        ("20170112_173339.mp4", {"QuickTime:CreateDate": "2017:01:12 16:33:40", "QuickTime:Duration": "36.4240625"}),
        # Seven seconds apart is too far, before or after.
        ("20170423_091458.mp4", {"QuickTime:CreateDate": "2017:04:23 07:15:10", "QuickTime:Duration": "5.013"}),
        ("20170423_091512.mp4", {"QuickTime:CreateDate": "2017:04:23 07:15:10", "QuickTime:Duration": "5.013"}),
        # A real file of 2023/01 is half a minute off: the time in its name is not the start.
        ("20230128_174633.mp4", {"QuickTime:CreateDate": "2023:01:28 16:47:10", "QuickTime:Duration": "6.93"}),
        # Digits right after the compact date and time are no time.
        ("202307192251271.mp4", {"QuickTime:CreateDate": "2023:07:19 20:51:42", "QuickTime:Duration": "13.0"}),
        ("20170423_091504.mp4", {"QuickTime:CreateDate": "2017:04:23 07:15:10"}),
        ("20170423_091504.mp4", {"QuickTime:CreateDate": "2017:04:23 07:15:10", "QuickTime:Duration": "unknown"}),
        ("20170423_091504.mp4", {"QuickTime:CreateDate": "2017:04:23 07:15:10", "QuickTime:Duration": "0"}),
        ("20170431_091504.mp4", {"QuickTime:CreateDate": "2017:04:23 07:15:10", "QuickTime:Duration": "5.013"}),
        ("clip_20170423_091504.mp4", {"QuickTime:CreateDate": "2017:04:23 07:15:10", "QuickTime:Duration": "5.013"}),
    ],
)
def test_video_keeps_its_quicktime_time_without_a_confirmed_start(name: str, tags: dict[str, str]) -> None:
    date = capture_date(tags, WARSAW, name=name)
    assert date is not None
    assert date.source_tag == "QuickTime:CreateDate"


def test_start_in_the_name_does_not_override_a_local_or_primary_date() -> None:
    android = {"QuickTime:CreateDate": "2017:04:23 07:15:10", "QuickTime:Duration": "5.013"}
    xmp = android | {"XMP-photoshop:DateCreated": "2017:04:23 09:15:07"}
    assert capture_date(xmp, WARSAW, name="20170423_091504.mp4") == CaptureDate(
        datetime(2017, 4, 23, 9, 15, 7), "XMP-photoshop:DateCreated"
    )
    nikon = android | {"Nikon:Make": "NIKON DIGITAL CAMERA", "Nikon:Model": "S3"}
    assert capture_date(nikon, WARSAW, NIKON_S3, "20170423_071505.mp4").source_tag == "QuickTime:CreateDate"


# Android videos recorded on a trip: the name holds the local start, QuickTime CreateDate the start in UTC (real files
# from 2019/08, recorded in Cyprus at UTC+03:00 while the configured zone is Europe/Warsaw at UTC+02:00).


@pytest.mark.parametrize(
    ("name", "created", "duration", "start"),
    [
        ("20190804_111512.mp4", "2019:08:04 08:15:12", "8.759", datetime(2019, 8, 4, 11, 15, 12)),
        ("20190805_110803.mp4", "2019:08:05 08:08:03", "60.217", datetime(2019, 8, 5, 11, 8, 3)),
        ("20190806_132352.mp4", "2019:08:06 10:23:52", "6.228", datetime(2019, 8, 6, 13, 23, 52)),
        ("20190806_132438.mp4", "2019:08:06 10:24:38", "11.79", datetime(2019, 8, 6, 13, 24, 38)),
        ("20190809_213228.mp4", "2019:08:09 18:32:28", "15.531", datetime(2019, 8, 9, 21, 32, 28)),
        ("20190809_213311.mp4", "2019:08:09 18:33:11", "18.352", datetime(2019, 8, 9, 21, 33, 11)),
        ("20190809_222408.mp4", "2019:08:09 19:24:08", "20.24", datetime(2019, 8, 9, 22, 24, 8)),
        ("20190810_194026.mp4", "2019:08:10 16:40:26", "14.288", datetime(2019, 8, 10, 19, 40, 26)),
        ("20190804_111512.mp4", "2019:08:04 08:15:14", None, datetime(2019, 8, 4, 11, 15, 12)),
    ],
)
def test_android_video_takes_the_start_time_from_its_name_in_another_zone(
    name: str, created: str, duration: str | None, start: datetime
) -> None:
    tags = {"QuickTime:CreateDate": created} | ({"QuickTime:Duration": duration} if duration else {})
    assert capture_date(tags, WARSAW, name=name) == CaptureDate(start, "QuickTime:CreateDate at UTC+03:00")


@pytest.mark.parametrize(
    ("name", "created", "duration", "zone", "start", "source"),
    [
        # The end of recording in UTC, as at home, but the phone was at UTC+03:00.
        (
            "VID_20190804_111512.mp4",
            "2019:08:04 08:15:21",
            "8.759",
            WARSAW,
            datetime(2019, 8, 4, 11, 15, 12),
            "QuickTime:CreateDate - QuickTime:Duration at UTC+03:00",
        ),
        # Half an hour and west of UTC.
        (
            "20190804_134512.mp4",
            "2019:08:04 08:15:12",
            "8.759",
            WARSAW,
            datetime(2019, 8, 4, 13, 45, 12),
            "QuickTime:CreateDate at UTC+05:30",
        ),
        (
            "20190804_041512.mp4",
            "2019:08:04 08:15:12",
            "8.759",
            WARSAW,
            datetime(2019, 8, 4, 4, 15, 12),
            "QuickTime:CreateDate at UTC-04:00",
        ),
        # A wildlife camera that writes local time as UTC (real file from 2024/04).
        (
            "20240416_192119_028.MP4",
            "2024:04:16 19:21:49",
            "30.1",
            WARSAW,
            datetime(2024, 4, 16, 19, 21, 19),
            "QuickTime:CreateDate - QuickTime:Duration at UTC+00:00",
        ),
        # A trip to Warsaw with New York configured.
        (
            "20190804_101512.mp4",
            "2019:08:04 08:15:12",
            "8.759",
            ZoneInfo("America/New_York"),
            datetime(2019, 8, 4, 10, 15, 12),
            "QuickTime:CreateDate at UTC+02:00",
        ),
    ],
)
def test_android_video_start_is_judged_at_any_quarter_hour_offset(
    name: str, created: str, duration: str, zone: ZoneInfo, start: datetime, source: str
) -> None:
    tags = {"QuickTime:CreateDate": created, "QuickTime:Duration": duration}
    assert capture_date(tags, zone, name=name) == CaptureDate(start, source)


@pytest.mark.parametrize(
    ("name", "tags"),
    [
        # Seven seconds from the start at UTC+03:00 is too far, both from the date and from the date minus the length.
        ("20190804_111512.mp4", {"QuickTime:CreateDate": "2019:08:04 08:15:28", "QuickTime:Duration": "8.759"}),
        ("20190804_111512.mp4", {"QuickTime:CreateDate": "2019:08:04 08:15:05"}),
        # More than fourteen hours ahead of UTC is no time zone.
        ("20190805_001512.mp4", {"QuickTime:CreateDate": "2019:08:04 08:15:12"}),
        # A name that only matches at a minute that is not a quarter hour.
        ("20190804_112212.mp4", {"QuickTime:CreateDate": "2019:08:04 08:15:12"}),
        # Voice recordings are named in the configured zone only.
        ("2019-08-04-111512.m4a", {"QuickTime:CreateDate": "2019:08:04 08:15:12", "QuickTime:Duration": "8.759"}),
    ],
)
def test_video_keeps_its_quicktime_time_without_a_start_in_any_zone(name: str, tags: dict[str, str]) -> None:
    date = capture_date(tags, WARSAW, name=name)
    assert date is not None
    assert date.source_tag == "QuickTime:CreateDate"


def test_android_video_from_another_zone_gets_the_start_time_name() -> None:
    tags = {"QuickTime:CreateDate": "2019:08:04 08:15:12", "QuickTime:Duration": "8.759"}
    date = capture_date(tags, WARSAW, name="20190804_111512.mp4")
    assert date is not None
    assert normalized_name("20190804_111512.mp4", date.time, set()) == "20190804-111512.mp4"


def test_android_video_gets_the_start_time_name_without_a_repeated_date() -> None:
    date = capture_date(
        {"QuickTime:CreateDate": "2017:04:23 07:25:54", "QuickTime:Duration": "12.672"}, WARSAW, name="VID_20170423_092541.mp4"
    )
    assert date is not None
    assert normalized_name("VID_20170423_092541.mp4", date.time, set()) == "20170423-092541.mp4"
    assert normalized_name("20170423_092541.mp4", date.time, set()) == "20170423-092541.mp4"
    assert normalized_name("20170423092541.mp4", date.time, set()) == "20170423-092541.mp4"


# The make and model a real Coolpix S3 video reports: `exiftool -a -G1 -Make -Model DSCN1853.MOV`.
NIKON_S3 = frozenset({LocalTimeCamera("NIKON DIGITAL CAMERA", "S3")})


def test_listed_camera_keeps_its_local_video_time() -> None:
    tags = {"QuickTime:CreateDate": "2006:12:31 23:52:57", "Nikon:Make": "NIKON DIGITAL CAMERA", "Nikon:Model": "S3"}
    date = capture_date(tags, WARSAW, NIKON_S3)
    assert date == CaptureDate(datetime(2006, 12, 31, 23, 52, 57), "QuickTime:CreateDate")
    assert locate("2006/12/DSCN1853.MOV").allows(date.time)


def test_listed_camera_media_create_date_fallback_is_kept() -> None:
    tags = {"Track1:MediaCreateDate": "2006:12:31 23:52:57", "Nikon:Make": "NIKON DIGITAL CAMERA", "Nikon:Model": "S3"}
    assert capture_date(tags, WARSAW, NIKON_S3) == CaptureDate(datetime(2006, 12, 31, 23, 52, 57), "Track1:MediaCreateDate")


def test_camera_matching_ignores_case_and_surrounding_spaces() -> None:
    cameras = frozenset({LocalTimeCamera("Nikon Digital Camera", "S3")})
    tags = {"QuickTime:CreateDate": "2006:12:31 23:52:57", "Nikon:Make": "NIKON DIGITAL CAMERA ", "Nikon:Model": "s3"}
    assert capture_date(tags, WARSAW, cameras).time == datetime(2006, 12, 31, 23, 52, 57)


def test_camera_is_normalized_however_it_is_built() -> None:
    assert LocalTimeCamera(" NIKON DIGITAL CAMERA ", "S3 ") == LocalTimeCamera("nikon digital camera", "s3")
    tags = {"QuickTime:CreateDate": "2006:12:31 23:52:57", "Nikon:Make": "NIKON DIGITAL CAMERA", "Nikon:Model": "S3"}
    cameras = frozenset({LocalTimeCamera(" NIKON DIGITAL CAMERA ", "S3 ")})
    assert capture_date(tags, WARSAW, cameras).time == datetime(2006, 12, 31, 23, 52, 57)


def test_make_and_model_may_come_from_different_groups() -> None:
    tags = {"QuickTime:CreateDate": "2006:12:31 23:52:57", "IFD0:Make": "NIKON DIGITAL CAMERA", "Nikon:Model": "S3"}
    assert capture_date(tags, WARSAW, NIKON_S3).time == datetime(2006, 12, 31, 23, 52, 57)


def test_numeric_model_is_matched() -> None:
    cameras = frozenset({LocalTimeCamera("Kodak", "5000")})
    tags = {"QuickTime:CreateDate": "2006:12:31 23:52:57", "UserData:Make": "Kodak", "UserData:Model": 5000}
    assert capture_date(tags, WARSAW, cameras).time == datetime(2006, 12, 31, 23, 52, 57)


@pytest.mark.parametrize(
    "camera",
    [{"Nikon:Make": "NIKON DIGITAL CAMERA", "Nikon:Model": "S10"}, {"Nikon:Model": "S3"}, {"Nikon:Make": "NIKON DIGITAL CAMERA"}, {}],
)
def test_unlisted_camera_is_still_converted(camera: dict[str, str]) -> None:
    tags = {"QuickTime:CreateDate": "2006:12:31 22:52:57", **camera}
    assert capture_date(tags, WARSAW, NIKON_S3).time == datetime(2006, 12, 31, 23, 52, 57)


def test_listed_camera_other_tags_are_unaffected() -> None:
    camera = {"Nikon:Make": "NIKON DIGITAL CAMERA", "Nikon:Model": "S3"}
    keys = {"Keys:CreationDate": "2006:12:31 23:52:57+01:00", "QuickTime:CreateDate": "2006:12:31 20:00:00", **camera}
    assert capture_date(keys, WARSAW, NIKON_S3) == CaptureDate(datetime(2006, 12, 31, 23, 52, 57), "Keys:CreationDate")
    exif = {"ExifIFD:DateTimeOriginal": "2006:12:31 23:52:57", "QuickTime:CreateDate": "2006:12:31 20:00:00", **camera}
    assert capture_date(exif, WARSAW, NIKON_S3) == CaptureDate(datetime(2006, 12, 31, 23, 52, 57), "ExifIFD:DateTimeOriginal")


# Normalized file name


def test_name_and_extension_case() -> None:
    assert normalized_name("IMG_1234.JPG", datetime(2020, 5, 12, 14, 30, 15), set()) == "20200512-143015.IMG_1234.jpg"


def test_spaces_and_extension_in_one_name() -> None:
    assert normalized_name("Obraz 002.JPG", datetime(2006, 10, 19, 8, 22, 40), set()) == "20061019-082240.Obraz_002.jpg"


def test_name_uses_24_hour_time_and_keeps_inner_dots() -> None:
    assert normalized_name("clip.v2.MOV", datetime(2020, 5, 12, 9, 5, 1), set()) == "20200512-090501.clip.v2.mov"
    assert normalized_name("README", datetime(2020, 5, 12, 23, 0, 0), set()) == "20200512-230000.README"


def test_collision_uses_lowest_free_suffix_case_insensitively() -> None:
    taken = {"20200512-143015.img_1234.jpg", "20200512-143015-1.img_1234.jpg"}
    assert normalized_name("IMG_1234.JPG", datetime(2020, 5, 12, 14, 30, 15), taken) == "20200512-143015-2.IMG_1234.jpg"


def test_prefix_date() -> None:
    assert prefix_date("20061019-082240.Obraz 002.JPG") == datetime(2006, 10, 19, 8, 22, 40)
    assert prefix_date("20061019-082240-3.x.jpg") == datetime(2006, 10, 19, 8, 22, 40)
    assert prefix_date("20031399-000000.x.jpg") is None
    assert prefix_date("IMG_20061019_082240.jpg") is None
    assert prefix_date("20061019-0822.x.jpg") is None


def test_prefixed_name_keeps_its_date() -> None:
    assert find_format_fixes(["2006/10/20061019-082240.Obraz 002.JPG"]).format_fixes == [
        FormatFix("2006/10/20061019-082240.Obraz 002.JPG", "20061019-082240.Obraz_002.jpg")
    ]


def test_a_file_does_not_collide_with_itself() -> None:
    assert find_format_fixes(["2020/05/20200512-143015.IMG_1234.JPG"]).format_fixes == [
        FormatFix("2020/05/20200512-143015.IMG_1234.JPG", "20200512-143015.IMG_1234.jpg")
    ]


def test_suffix_is_dropped_when_the_name_without_it_is_free() -> None:
    fixes = find_format_fixes(["2020/05/20200512-143015-1.IMG 1.jpg"]).format_fixes
    assert fixes == [FormatFix("2020/05/20200512-143015-1.IMG 1.jpg", "20200512-143015.IMG_1.jpg")]


def test_suffix_is_kept_while_the_name_without_it_is_taken() -> None:
    paths = ["2020/05/20200512-143015-1.IMG_1.jpg", "2020/05/20200512-143015.IMG_1.jpg"]
    assert find_format_fixes(paths).format_fixes == []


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


def test_more_than_a_hundred_qualifying_files_are_truncated_in_path_order() -> None:
    paths = sorted(f"2020/05/IMG_{index:03d}.jpg" for index in range(130))
    lists = build_lists(paths, _lookup(dict.fromkeys(paths, datetime(2020, 5, 1, 12, 0, 0))))
    assert [proposal.relative_path for proposal in lists.rename_candidates] == paths[:100]
    assert lists.rename_candidates_truncated and not lists.misplaced_truncated


def test_walk_stops_after_the_batch_in_which_both_lists_are_truncated() -> None:
    good = [f"2020/05/A_{index:03d}.jpg" for index in range(101)]
    wrong = [f"2020/05/B_{index:03d}.jpg" for index in range(101)]
    later = [f"2021/01/C_{index:03d}.jpg" for index in range(100)]
    dates = {**dict.fromkeys(good, datetime(2020, 5, 1)), **dict.fromkeys(wrong, datetime(2019, 1, 1))}
    dates.update(dict.fromkeys(later, datetime(2021, 1, 1)))
    calls: list[list[str]] = []
    lists = build_lists(sorted(good + wrong + later), _lookup(dates, calls), batch_size=5)
    assert lists.rename_candidates_truncated and lists.misplaced_truncated
    assert len(lists.rename_candidates) == len(lists.misplaced) == 100
    assert sum(len(call) for call in calls) == 205


def test_every_candidate_is_read_while_a_list_is_not_truncated() -> None:
    good = [f"2020/05/A_{index:03d}.jpg" for index in range(110)]
    wrong = ["2020/05/B_000.jpg"]
    dates = {**dict.fromkeys(good, datetime(2020, 5, 1)), **dict.fromkeys(wrong, datetime(2019, 1, 1))}
    calls: list[list[str]] = []
    lists = build_lists(sorted(good + wrong), _lookup(dates, calls), batch_size=5)
    assert lists.rename_candidates_truncated and not lists.misplaced_truncated and len(lists.misplaced) == 1
    assert sum(len(call) for call in calls) == 111


def test_progress_reports_copies_after_each_batch() -> None:
    paths = [f"2020/05/IMG_{index:03d}.jpg" for index in range(125)]
    seen: list[CandidateLists] = []
    lists = build_lists(paths, _lookup(dict.fromkeys(paths, datetime(2020, 5, 1))), batch_size=10, progress=seen.append)
    assert [len(item.rename_candidates) for item in seen] == [0, 10, 20, 30, 40, 50, 60, 70, 80, 90, 100, 100, 100, 100]
    assert not seen[10].rename_candidates_truncated and seen[11].rename_candidates_truncated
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


# Proposed names in lists: event folders, spaces and mojibake


def test_event_folder_candidate_is_proposed_with_next_month_capture() -> None:
    path = "2003/08/wakacje/HPIM0300.JPG"
    lists = build_lists([path], _lookup({path: datetime(2003, 9, 2, 10, 0, 0)}))
    assert lists.rename_candidates == [
        RenameProposal(path, "20030902-100000.HPIM0300.jpg", "2003-09-02T10:00:00", "ExifIFD:DateTimeOriginal")
    ]


def test_spaces_and_mojibake_proposal() -> None:
    path = "2006/12/Obraz Å¼Ã³Å‚w.JPG"
    lists = build_lists([path], _lookup({path: datetime(2006, 12, 24, 18, 0, 0)}))
    assert [proposal.proposed_name for proposal in lists.rename_candidates] == ["20061224-180000.Obraz_żółw.jpg"]


def test_collision_counts_names_of_the_event_folder_only() -> None:
    paths = ["2020/05/20200512-143015.IMG_1.jpg", "2020/05/event/IMG_1.JPG"]
    lists = build_lists(paths, _lookup({"2020/05/event/IMG_1.JPG": datetime(2020, 5, 12, 14, 30, 15)}))
    assert [proposal.proposed_name for proposal in lists.rename_candidates] == ["20200512-143015.IMG_1.jpg"]


def test_candidate_with_empty_stem_is_not_proposed() -> None:
    path = "2020/05/   .jpg"
    lists = build_lists([path], _lookup({path: datetime(2020, 5, 1)}))
    assert lists.rename_candidates == [] and lists.misplaced == []


# Misplaced files in event folders and by prefix


@pytest.mark.parametrize("folder", ["2020/05/event/day1", "2020/05/event/day1/morning/camera"])
def test_deeper_folders_get_proposals_misplaced_entries_and_format_fixes(folder: str) -> None:
    paths = sorted([f"{folder}/20200512-143015.a.jpg", f"{folder}/a.jpg", f"{folder}/b.jpg", f"{folder}/c d/20200512-143015.a b.jpg"])
    dates = {f"{folder}/a.jpg": datetime(2020, 5, 12, 14, 30, 15), f"{folder}/b.jpg": datetime(2019, 3, 2, 10, 0, 0)}
    lists = build_lists(paths, _lookup(dates))
    assert [item.proposed_name for item in lists.rename_candidates] == ["20200512-143015-1.a.jpg"]
    assert [item.relative_path for item in lists.misplaced] == [f"{folder}/b.jpg"]
    assert lists.format_fixes == [FormatFix(f"{folder}/c d/20200512-143015.a b.jpg", "20200512-143015.a_b.jpg")]


def test_event_folder_outside_its_two_months_is_misplaced() -> None:
    path = "2003/08/wakacje/IMG_7.jpg"
    lists = build_lists([path], _lookup({path: datetime(2003, 10, 1, 9, 0, 0)}))
    assert lists.misplaced == [Misplaced(path, "2003-10-01T09:00:00", None, "ExifIFD:DateTimeOriginal", ("2003/07", "2003/08", "2003/09"))]


def test_prefixed_file_in_the_wrong_month_is_misplaced_without_lookup() -> None:
    path = "2006/12/20070101-005257.DSCN1853.mov"
    calls: list[list[str]] = []
    lists = build_lists([path, "2006/12/20061224-180000.ok.jpg"], _lookup({}, calls))
    assert calls == []
    assert lists.misplaced == [Misplaced(path, "2007-01-01T00:52:57", "2007/01", "filename")]


def test_prefixed_file_in_an_event_folder_next_month_is_not_misplaced() -> None:
    lists = build_lists(["2006/12/sylwester/20070101-005257.DSCN1853.mov"], _lookup({}))
    assert lists.misplaced == []


def test_misplaced_keeps_path_order_across_prefixed_and_looked_up_files() -> None:
    paths = ["2020/05/20190101-000000.a.jpg", "2020/05/b.jpg", "2020/05/20190101-000000.c.jpg"]
    lists = build_lists(paths, _lookup({"2020/05/b.jpg": datetime(2019, 2, 1)}))
    assert [item.relative_path for item in lists.misplaced] == paths


# Format fixes


def test_prefixed_name_with_spaces_is_a_format_fix() -> None:
    lists = find_format_fixes(["2006/10/20061019-082240.Obraz 002.jpg"])
    assert lists.format_fixes == [FormatFix("2006/10/20061019-082240.Obraz 002.jpg", "20061019-082240.Obraz_002.jpg")]
    assert lists.format_fixes_total == 1 and not lists.format_fixes_truncated


def test_already_normalized_name_is_in_no_group() -> None:
    paths = ["2003/08/20030825-155628.HPIM0225.jpg"]
    lists = build_lists(paths, _lookup({}))
    assert lists == CandidateLists()


def test_format_fix_total_count() -> None:
    paths = sorted(f"2020/05/20200501-00{index // 60:02d}{index % 60:02d}.IMG {index}.jpg" for index in range(113))
    lists = find_format_fixes(paths)
    assert [fix.relative_path for fix in lists.format_fixes] == paths[:100]
    assert lists.format_fixes_truncated and lists.format_fixes_total == 113


def test_format_fixes_skip_disallowed_prefix_months_and_undated_zones() -> None:
    paths = ["2003/20030101-000000.a b.jpg", "2020/05/20190101-000000.a b.jpg", "x/20200501-000000.a b.jpg"]
    assert find_format_fixes(paths) == CandidateLists()


def test_format_fixes_are_reported_before_any_lookup() -> None:
    paths = ["2020/05/20200501-000000.a b.jpg", "2020/05/x.jpg"]
    seen: list[CandidateLists] = []

    def lookup(batch: list[Candidate]) -> dict[str, CaptureDate | None]:
        assert seen and seen[0].format_fixes_total == 1
        return dict.fromkeys((item.relative_path for item in batch), None)

    lists = build_lists(paths, lookup, progress=seen.append)
    assert lists.format_fixes == [FormatFix("2020/05/20200501-000000.a b.jpg", "20200501-000000.a_b.jpg")]


# Review findings: shared folder names, suffix rule, names with only an extension


def test_format_fixes_in_one_folder_get_distinct_names() -> None:
    paths = ["2020/05/20200501-120000-1.a b.jpg", "2020/05/20200501-120000.a b.jpg"]
    assert [fix.proposed_name for fix in find_format_fixes(paths).format_fixes] == ["20200501-120000.a_b.jpg", "20200501-120000-1.a_b.jpg"]


def test_rename_proposal_avoids_a_format_fix_name() -> None:
    paths = ["2020/05/20200501-120000.a b.jpg", "2020/05/a b.JPG"]
    lists = build_lists(paths, _lookup({"2020/05/a b.JPG": datetime(2020, 5, 1, 12, 0, 0)}))
    assert [fix.proposed_name for fix in lists.format_fixes] == ["20200501-120000.a_b.jpg"]
    assert [proposal.proposed_name for proposal in lists.rename_candidates] == ["20200501-120000-1.a_b.jpg"]


def test_folder_names_are_built_once_per_folder(monkeypatch: pytest.MonkeyPatch) -> None:
    from media_server import normalization

    calls: list[str] = []
    original = normalization._folder_names
    monkeypatch.setattr(normalization, "_folder_names", lambda paths, folder: calls.append(folder) or original(paths, folder))
    paths = sorted([f"2020/05/20200501-1200{index:02d}.a b.jpg" for index in range(50)] + ["2020/05/x.jpg", "2020/05/y.jpg"])
    build_lists(paths, _lookup(dict.fromkeys(["2020/05/x.jpg", "2020/05/y.jpg"], datetime(2020, 5, 2))))
    assert calls == ["2020/05"]


@pytest.mark.parametrize("name", ["20200501-120000.JPG", "20200512-230000.README"])
def test_prefix_followed_only_by_a_word_is_left_as_it_is(name: str) -> None:
    assert find_format_fixes([f"2020/05/{name}"]) == CandidateLists()
    with pytest.raises(NamingRuleViolation, match="no extension after its date prefix"):
        required_name(f"2020/05/{name}", lambda: None, lambda: {name})


def test_name_rule_accepts_any_free_suffix() -> None:
    rule = required_name(
        "2020/05/a .jpg",
        lambda: CaptureDate(datetime(2020, 5, 12, 14, 30, 15), "ExifIFD:DateTimeOriginal"),
        lambda: {"a .jpg", "20200512-143015-2.a.jpg"},
    )
    assert rule is not None and rule.expected == "20200512-143015.a.jpg"
    assert rule.accepts("20200512-143015.a.jpg") and rule.accepts("20200512-143015-1.a.jpg") and rule.accepts("20200512-143015-7.a.jpg")
    assert not rule.accepts("20200512-143015-2.a.jpg")  # taken
    assert not rule.accepts("20200512-143015-0.a.jpg") and not rule.accepts("20200512-143015-01.a.jpg")
    assert not rule.accepts("20200512-143016-1.a.jpg") and not rule.accepts("20200512-143015-1.a.JPG")


# A stem that repeats the name date is left out

PHONE_MOMENT = datetime(2026, 12, 2, 23, 3, 15)


def test_stem_that_repeats_the_capture_date_is_left_out() -> None:
    assert normalized_name("20261202_230315.JPG", PHONE_MOMENT, set()) == "20261202-230315.jpg"


def test_short_name_collides_with_another_file() -> None:
    assert normalized_name("20261202_230315.jpg", PHONE_MOMENT, {"20261202-230315.jpg"}) == "20261202-230315-1.jpg"


def test_stem_date_differs_from_the_capture_date() -> None:
    later = datetime(2026, 12, 2, 23, 3, 26)
    assert normalized_name("20261202_230315.jpg", later, set()) == "20261202-230326.20261202_230315.jpg"


@pytest.mark.parametrize(
    ("name", "expected"),
    [("20261202_230315_001.jpg", "20261202-230315.001.jpg"), ("Foto_20261202_230315.jpg", "20261202-230315.Foto_20261202_230315.jpg")],
)
def test_stem_with_more_than_the_date(name: str, expected: str) -> None:
    assert normalized_name(name, PHONE_MOMENT, set()) == expected


def test_stem_that_repeats_only_the_day_is_left_out() -> None:
    assert normalized_name("20261202.jpg", PHONE_MOMENT, set()) == "20261202-230315.jpg"


def test_name_without_an_extension_keeps_its_stem() -> None:
    assert normalized_name("20261202_230315", PHONE_MOMENT, set()) == "20261202-230315.20261202_230315"


def test_short_name_is_proposed() -> None:
    path = "2026/12/20261202_230315.JPG"
    lists = build_lists([path], _lookup({path: PHONE_MOMENT}))
    assert [proposal.proposed_name for proposal in lists.rename_candidates] == ["20261202-230315.jpg"]


def test_name_renamed_under_the_earlier_rule_is_a_format_fix() -> None:
    path = "2026/12/20261202-230315.20261202_230315.jpg"
    assert find_format_fixes([path]).format_fixes == [FormatFix(path, "20261202-230315.jpg")]
    rule = required_name(path, lambda: None, lambda: {"20261202-230315.20261202_230315.jpg"})
    assert rule is not None and rule.accepts("20261202-230315.jpg")


def test_short_name_is_left_as_it_is() -> None:
    paths = ["2026/12/20261202-230315.jpg"]
    assert build_lists(paths, _lookup({})) == CandidateLists()
    with pytest.raises(NamingRuleViolation, match="no extension after its date prefix"):
        required_name(paths[0], lambda: None, lambda: {"20261202-230315.jpg"})


def test_name_rule_for_a_short_name() -> None:
    rule = required_name(
        "2026/12/20261202_230315.jpg",
        lambda: CaptureDate(PHONE_MOMENT, "ExifIFD:DateTimeOriginal"),
        lambda: {"20261202_230315.jpg", "20261202-230315-2.jpg"},
    )
    assert rule is not None and rule.expected == "20261202-230315.jpg"
    assert rule.accepts("20261202-230315.jpg") and rule.accepts("20261202-230315-1.jpg")
    assert not rule.accepts("20261202-230315-2.jpg")  # taken
    assert not rule.accepts("20261202-230315.20261202_230315.jpg") and not rule.accepts("20261202-230315.JPG")


# A leading date in the stem that matches the name date is left out

CAMERA_MOMENT = datetime(2006, 10, 20, 20, 11, 54)

LEADING_DATE_NAMES = [
    # The day, with any separators after it
    ("20061020_DSCN1111.MOV", CAMERA_MOMENT, "20061020-201154.DSCN1111.mov"),
    ("20061020-DSCN1111.jpg", CAMERA_MOMENT, "20061020-201154.DSCN1111.jpg"),
    ("20061020_20061020_DSCN1111.jpg", CAMERA_MOMENT, "20061020-201154.DSCN1111.jpg"),
    ("20061020_DSCN1111.MOV", datetime(2006, 10, 21, 0, 30), "20061021-003000.20061020_DSCN1111.mov"),
    ("200610201234.jpg", CAMERA_MOMENT, "20061020-201154.200610201234.jpg"),
    ("20061020DSCN1111.jpg", CAMERA_MOMENT, "20061020-201154.20061020DSCN1111.jpg"),
    ("20061020.DSCN1111.jpg", CAMERA_MOMENT, "20061020-201154.20061020.DSCN1111.jpg"),
    # A time after the day
    ("20061020_2011_DSCN1111.jpg", CAMERA_MOMENT, "20061020-201154.2011_DSCN1111.jpg"),
    ("20061020_20_DSCN1111.jpg", CAMERA_MOMENT, "20061020-201154.20_DSCN1111.jpg"),
    ("20061020_20.jpg", CAMERA_MOMENT, "20061020-201154.20.jpg"),
    ("20061020_20-22_Wycieczka.jpg", CAMERA_MOMENT, "20061020-201154.20-22_Wycieczka.jpg"),
    ("20061020_201154_001.jpg", CAMERA_MOMENT, "20061020-201154.001.jpg"),
    ("20061020_201158_001.jpg", CAMERA_MOMENT, "20061020-201154.20061020_201158_001.jpg"),
    ("20061020_201143_001.jpg", CAMERA_MOMENT, "20061020-201154.20061020_201143_001.jpg"),
    # A full time up to three seconds later or ten seconds earlier still repeats the capture time, even across midnight
    ("20061020_201152_001.jpg", CAMERA_MOMENT, "20061020-201154.001.jpg"),
    # The Lenovo K6 Note names a photo two seconds before its EXIF time (2017/04)
    ("20170422_085713.jpg", datetime(2017, 4, 22, 8, 57, 15), "20170422-085715.jpg"),
    ("IMG_20170422_134726.jpg", datetime(2017, 4, 22, 13, 47, 28), "20170422-134728.jpg"),
    # The Mi Note 10 Pro names a photo when the shutter is pressed, up to six seconds before its EXIF time (2020/03)
    ("20200318_200837.jpg", datetime(2020, 3, 18, 20, 8, 40), "20200318-200840.jpg"),
    ("20200324_135207.jpg", datetime(2020, 3, 24, 13, 52, 13), "20200324-135213.jpg"),
    ("20061020_201144_001.jpg", CAMERA_MOMENT, "20061020-201154.001.jpg"),
    ("20061020_235955_x.jpg", datetime(2006, 10, 21, 0, 0, 5), "20061021-000005.x.jpg"),
    ("20061020_201155_001.jpg", CAMERA_MOMENT, "20061020-201154.001.jpg"),
    ("20061020_201157_001.jpg", CAMERA_MOMENT, "20061020-201154.001.jpg"),
    ("20061020_201153_001.jpg", CAMERA_MOMENT, "20061020-201154.001.jpg"),
    ("20061020_201155.jpg", CAMERA_MOMENT, "20061020-201154.jpg"),
    ("20061020 201155.jpg", CAMERA_MOMENT, "20061020-201154.jpg"),
    ("20061021_000000_x.jpg", datetime(2006, 10, 20, 23, 59, 59), "20061020-235959.x.jpg"),
    ("20061021_000002_x.jpg", datetime(2006, 10, 20, 23, 59, 59), "20061020-235959.x.jpg"),
    ("20061020_235959_x.jpg", datetime(2006, 10, 21, 0, 0, 0), "20061021-000000.x.jpg"),
    ("20061021_x.jpg", datetime(2006, 10, 20, 23, 59, 59), "20061020-235959.20061021_x.jpg"),
    ("20061021_000003_x.jpg", datetime(2006, 10, 20, 23, 59, 59), "20061020-235959.20061021_000003_x.jpg"),
    ("20061020_201154(0).jpg", CAMERA_MOMENT, "20061020-201154.0.jpg"),
    ("20061020_201158.1.jpg", CAMERA_MOMENT, "20061020-201154.20061020_201158.1.jpg"),
    ("20061020_0012.jpg", CAMERA_MOMENT, "20061020-201154.0012.jpg"),
    ("20061020_201.jpg", CAMERA_MOMENT, "20061020-201154.201.jpg"),
    # A range of days
    ("20061020-21_Wycieczka.jpg", datetime(2006, 10, 20, 21, 15), "20061020-211500.20061020-21_Wycieczka.jpg"),
    ("20061020-20061022_Wycieczka.jpg", CAMERA_MOMENT, "20061020-201154.20061020-20061022_Wycieczka.jpg"),
    ("20061020_-_20061022_Wycieczka.jpg", CAMERA_MOMENT, "20061020-201154.20061020_-_20061022_Wycieczka.jpg"),
    ("20061020-201154_DSCN1111.jpg", CAMERA_MOMENT, "20061020-201154.DSCN1111.jpg"),
    ("20061020-20061020_DSCN1111.jpg", CAMERA_MOMENT, "20061020-201154.DSCN1111.jpg"),
    # Nothing but the date, or a number after it
    ("20061020.jpg", CAMERA_MOMENT, "20061020-201154.jpg"),
    ("20061020 201154.jpg", CAMERA_MOMENT, "20061020-201154.jpg"),
    ("20061020_2011.jpg", CAMERA_MOMENT, "20061020-201154.2011.jpg"),
]


@pytest.mark.parametrize(("name", "moment", "expected"), LEADING_DATE_NAMES)
def test_leading_date_that_matches_is_left_out(name: str, moment: datetime, expected: str) -> None:
    assert normalized_name(name, moment, set()) == expected


@pytest.mark.parametrize(("name", "moment", "expected"), LEADING_DATE_NAMES)
def test_name_with_a_leading_date_left_out_is_stable(name: str, moment: datetime, expected: str) -> None:
    proposed = normalized_name(name, moment, set())
    assert find_format_fixes([f"2006/10/{proposed}"]) == CandidateLists()


PIXEL_UTC_NAMES = [
    # The Pixel 2 names photos with the UTC time and milliseconds (2020/12, 2021/01, UTC+1 in winter)
    ("20210113_090544479.jpg", datetime(2021, 1, 13, 10, 5, 44), "20210113-100544.jpg"),
    ("20210113_163012966.jpg", datetime(2021, 1, 13, 17, 30, 13), "20210113-173013.jpg"),
    ("20201204_190319447.NIGHT.jpg", datetime(2020, 12, 4, 20, 3, 19), "20201204-200319.NIGHT.jpg"),
    ("20061020_181154123.jpg", CAMERA_MOMENT, "20061020-201154.jpg"),
    ("20061020_221154123_PORTRAIT.jpg", datetime(2006, 10, 21, 0, 11, 54), "20061021-001154.PORTRAIT.jpg"),
    # A time that does not match after the conversion is judged as written
    ("20061020_201154123.jpg", CAMERA_MOMENT, "20061020-201154.201154123.jpg"),
    ("20061020_171154123.jpg", CAMERA_MOMENT, "20061020-201154.171154123.jpg"),
    ("20061020_1811541234.jpg", CAMERA_MOMENT, "20061020-201154.1811541234.jpg"),
]


@pytest.mark.parametrize(("name", "moment", "expected"), PIXEL_UTC_NAMES)
def test_pixel_utc_time(name: str, moment: datetime, expected: str) -> None:
    assert normalized_name(name, moment, set()) == expected


@pytest.mark.parametrize(("name", "moment", "expected"), PIXEL_UTC_NAMES)
def test_name_without_pixel_utc_time_is_stable(name: str, moment: datetime, expected: str) -> None:
    assert find_format_fixes([f"{moment:%Y/%m}/{expected}"]) == CandidateLists()


BURST_AND_COUNTER_NAMES = [
    # Google Camera burst and portrait photos repeat the capture time after BURST (2019/07, 2020/04)
    (
        "20190801 00000PORTRAIT_00000_BURST20190801190731812.jpg",
        datetime(2019, 8, 1, 19, 7, 31),
        "20190801-190731.00000PORTRAIT_00000_BURST.jpg",
    ),
    (
        "20190801 00100dPORTRAIT_00100_BURST20190801190731812_COVER.jpg",
        datetime(2019, 8, 1, 19, 7, 31),
        "20190801-190731.00100dPORTRAIT_00100_BURST_COVER.jpg",
    ),
    ("00000PORTRAIT_00000_BURST20200423195010987.jpg", datetime(2020, 4, 23, 19, 50, 11), "20200423-195011.00000PORTRAIT_00000_BURST.jpg"),
    ("00000IMG_00000_BURST20061020201144123_COVER.jpg", CAMERA_MOMENT, "20061020-201154.00000IMG_00000_BURST_COVER.jpg"),
    ("00000IMG_00000_BURST20061020201157999_COVER.jpg", CAMERA_MOMENT, "20061020-201154.00000IMG_00000_BURST_COVER.jpg"),
    # A burst time outside the window, or without its milliseconds, is kept
    ("00000IMG_00000_BURST20061020201143123.jpg", CAMERA_MOMENT, "20061020-201154.00000IMG_00000_BURST20061020201143123.jpg"),
    ("00000IMG_00000_BURST20061020201158000.jpg", CAMERA_MOMENT, "20061020-201154.00000IMG_00000_BURST20061020201158000.jpg"),
    ("IMG_BURST20061020201154.jpg", CAMERA_MOMENT, "20061020-201154.IMG_BURST20061020201154.jpg"),
    ("IMG20240926174339_BURST001.jpg", datetime(2024, 9, 26, 17, 43, 39), "20240926-174339.IMG20240926174339_BURST001.jpg"),
    # A counter after the day and a hyphen (2020/02, 2020/05)
    ("20200216-1.JPEG", datetime(2020, 2, 16, 22, 15, 38), "20200216-221538.1.jpeg"),
    ("20200531-003.jpg", datetime(2020, 5, 31, 16, 20, 27), "20200531-162027.003.jpg"),
    ("20061020-20.jpg", CAMERA_MOMENT, "20061020-201154.20.jpg"),
    ("20102006-07.jpg", CAMERA_MOMENT, "20061020-201154.07.jpg"),
    # A greater number ends a range of days, a counter must end the stem, and the day must match
    ("20061020-21.jpg", CAMERA_MOMENT, "20061020-201154.20061020-21.jpg"),
    ("20061020-5_Wycieczka.jpg", CAMERA_MOMENT, "20061020-201154.20061020-5_Wycieczka.jpg"),
    ("20061020-0001.jpg", CAMERA_MOMENT, "20061020-201154.20061020-0001.jpg"),
    ("20061020_-_1.jpg", CAMERA_MOMENT, "20061020-201154.20061020_-_1.jpg"),
    ("20210523-1.jpg", datetime(2021, 5, 22, 12, 3, 55), "20210522-120355.20210523-1.jpg"),
]


@pytest.mark.parametrize(("name", "moment", "expected"), BURST_AND_COUNTER_NAMES)
def test_burst_time_and_day_counter(name: str, moment: datetime, expected: str) -> None:
    assert normalized_name(name, moment, set()) == expected


@pytest.mark.parametrize(("name", "moment", "expected"), BURST_AND_COUNTER_NAMES)
def test_name_without_burst_time_or_day_is_stable(name: str, moment: datetime, expected: str) -> None:
    assert find_format_fixes([f"{moment:%Y/%m}/{expected}"]) == CandidateLists()


SPACED_DATE_NAMES = [
    ("20061020 Wakacje.jpg", "20061020-201154.Wakacje.jpg"),
    ("20061020 - Wakacje.jpg", "20061020-201154.Wakacje.jpg"),
    ("20061020_ Wakacje.jpg", "20061020-201154.Wakacje.jpg"),
    ("20061020 IMG-0101.JPG", "20061020-201154.IMG-0101.jpg"),
    ("20061020 IMG_0145.mp4", "20061020-201154.IMG_0145.mp4"),
    ("20061020 0905.jpg", "20061020-201154.0905.jpg"),
    ("20061020_201154 001.jpg", "20061020-201154.001.jpg"),
    ("20061020_201154_ foo.jpg", "20061020-201154.foo.jpg"),
    ("20061020_201154_ - foo.jpg", "20061020-201154.foo.jpg"),
    ("20061020_201155 001.jpg", "20061020-201154.001.jpg"),
    ("20061020_201158 001.jpg", "20061020-201154.20061020_201158_001.jpg"),
    # Four seconds later is a later save time, with a space as with `_`.
    ("20061020 201158.jpg", "20061020-201154.jpg"),
    ("20061020 - 21 Wycieczka.jpg", "20061020-201154.20061020_-_21_Wycieczka.jpg"),
    ("20061021 Wakacje.jpg", "20061020-201154.20061021_Wakacje.jpg"),
]


@pytest.mark.parametrize(("name", "expected"), SPACED_DATE_NAMES)
def test_space_separates_a_leading_date(name: str, expected: str) -> None:
    assert normalized_name(name, CAMERA_MOMENT, set()) == expected


@pytest.mark.parametrize(("name", "expected"), SPACED_DATE_NAMES)
def test_name_with_a_spaced_leading_date_is_stable(name: str, expected: str) -> None:
    assert find_format_fixes([f"2006/10/{expected}"]) == CandidateLists()


def test_name_renamed_with_a_day_before_a_space_is_a_format_fix() -> None:
    path = "2006/10/20061020-201154.20061020_Wakacje.jpg"
    assert find_format_fixes([path]).format_fixes == [FormatFix(path, "20061020-201154.Wakacje.jpg")]


def test_name_without_a_leading_day_is_proposed() -> None:
    path = "2006/10/20061020_DSCN1111.MOV"
    lists = build_lists([path], _lookup({path: CAMERA_MOMENT}))
    assert [proposal.proposed_name for proposal in lists.rename_candidates] == ["20061020-201154.DSCN1111.mov"]


def test_name_renamed_with_a_repeated_day_is_a_format_fix() -> None:
    path = "2006/10/20061020-201154.20061020_DSCN1111.mov"
    assert find_format_fixes([path]).format_fixes == [FormatFix(path, "20061020-201154.DSCN1111.mov")]
    rule = required_name(path, lambda: None, lambda: {"20061020-201154.20061020_DSCN1111.mov"})
    assert rule is not None and rule.accepts("20061020-201154.DSCN1111.mov")


def test_name_renamed_with_a_time_three_seconds_later_is_a_format_fix() -> None:
    path = "2006/10/20061020-201154.20061020_201157_001.jpg"
    assert find_format_fixes([path]).format_fixes == [FormatFix(path, "20061020-201154.001.jpg")]
    rule = required_name(path, lambda: None, lambda: {"20061020-201154.20061020_201157_001.jpg"})
    assert rule is not None and rule.accepts("20061020-201154.001.jpg")


def test_name_rule_for_a_name_with_a_leading_day() -> None:
    rule = required_name(
        "2006/10/20061020_DSCN1111.MOV", lambda: CaptureDate(CAMERA_MOMENT, "QuickTime:CreateDate"), lambda: {"20061020_DSCN1111.MOV"}
    )
    assert rule is not None and rule.expected == "20061020-201154.DSCN1111.mov"
    assert rule.accepts("20061020-201154.DSCN1111.mov") and rule.accepts("20061020-201154-1.DSCN1111.mov")
    assert not rule.accepts("20061020-201154.20061020_DSCN1111.mov")


# A leading day written as ddMMyyyy, and a counter in parentheses after a leading day

PHONE_2008_MOMENT = datetime(2008, 8, 4, 21, 8, 38)
COUNTER_MOMENT = datetime(2008, 8, 5, 18, 15, 58)

DAY_AND_COUNTER_NAMES = [
    # ddMMyyyy
    ("04082008.jpg", PHONE_2008_MOMENT, "20080804-210838.jpg"),
    ("04082008_DSCN1111.jpg", PHONE_2008_MOMENT, "20080804-210838.DSCN1111.jpg"),
    ("04082008.jpg", datetime(2008, 8, 5, 0, 10), "20080805-001000.04082008.jpg"),
    ("04082008_210838_001.jpg", PHONE_2008_MOMENT, "20080804-210838.001.jpg"),
    ("04082008-05082008_Wycieczka.jpg", PHONE_2008_MOMENT, "20080804-210838.04082008-05082008_Wycieczka.jpg"),
    ("04082008-20080804_DSCN1111.jpg", PHONE_2008_MOMENT, "20080804-210838.DSCN1111.jpg"),
    # A counter in parentheses
    ("20080805(002).jpg", COUNTER_MOMENT, "20080805-181558.002.jpg"),
    ("04082008(002).jpg", datetime(2008, 8, 4, 21, 9, 7), "20080804-210907.002.jpg"),
    ("20080805(002)_plaza.jpg", COUNTER_MOMENT, "20080805-181558.002_plaza.jpg"),
    ("20080805(kopia).jpg", COUNTER_MOMENT, "20080805-181558.20080805(kopia).jpg"),
    ("20080805().jpg", COUNTER_MOMENT, "20080805-181558.20080805().jpg"),
    ("20080805_(002).jpg", COUNTER_MOMENT, "20080805-181558.(002).jpg"),
    ("20080805(002).jpg", datetime(2008, 8, 6, 0, 10), "20080806-001000.20080805(002).jpg"),
    # After a matching full time, as Samsung galleries name a copy (2018/08); another time keeps the stem.
    ("20180830_082214(0).jpg", datetime(2018, 8, 30, 8, 22, 14), "20180830-082214.0.jpg"),
    ("20180830_082214(1)_plaza.jpg", datetime(2018, 8, 30, 8, 22, 15), "20180830-082215.1_plaza.jpg"),
    ("20180830_082214(0).jpg", datetime(2018, 8, 30, 8, 25), "20180830-082500.20180830_082214(0).jpg"),
    ("20180830_082214(kopia).jpg", datetime(2018, 8, 30, 8, 22, 14), "20180830-082214.20180830_082214(kopia).jpg"),
]


@pytest.mark.parametrize(("name", "moment", "expected"), DAY_AND_COUNTER_NAMES)
def test_day_as_ddmmyyyy_or_before_a_counter_is_left_out(name: str, moment: datetime, expected: str) -> None:
    assert normalized_name(name, moment, set()) == expected


@pytest.mark.parametrize(("name", "moment", "expected"), DAY_AND_COUNTER_NAMES)
def test_name_without_a_day_before_a_counter_is_stable(name: str, moment: datetime, expected: str) -> None:
    proposed = normalized_name(name, moment, set())
    assert find_format_fixes([f"2008/08/{proposed}"]) == CandidateLists()


def test_space_after_a_ddmmyyyy_day_separates_it() -> None:
    assert normalized_name("04082008 Wakacje.jpg", PHONE_2008_MOMENT, set()) == "20080804-210838.Wakacje.jpg"


def test_name_with_a_counter_is_proposed_without_the_day() -> None:
    path = "2008/08/20080805(002).jpg"
    lists = build_lists([path], _lookup({path: COUNTER_MOMENT}))
    assert [proposal.proposed_name for proposal in lists.rename_candidates] == ["20080805-181558.002.jpg"]


def test_name_renamed_with_a_day_before_a_counter_is_a_format_fix() -> None:
    path = "2008/08/20080805-181558.20080805(002).jpg"
    assert find_format_fixes([path]).format_fixes == [FormatFix(path, "20080805-181558.002.jpg")]
    rule = required_name(path, lambda: None, lambda: {"20080805-181558.20080805(002).jpg"})
    assert rule is not None and rule.accepts("20080805-181558.002.jpg")


def test_name_rule_for_a_name_with_a_counter() -> None:
    rule = required_name(
        "2008/08/20080805(002).jpg", lambda: CaptureDate(COUNTER_MOMENT, "ExifIFD:DateTimeOriginal"), lambda: {"20080805(002).jpg"}
    )
    assert rule is not None and rule.expected == "20080805-181558.002.jpg"
    assert rule.accepts("20080805-181558.002.jpg")
    assert not rule.accepts("20080805-181558.20080805(002).jpg")


# A leading date and time written as yyyy-MM-dd HH.mm.ss, and a counter after a dot

DROPBOX_MOMENT = datetime(2010, 8, 28, 17, 59, 38)
DOT_COUNTER_MOMENT = datetime(2010, 8, 26, 18, 35, 4)

DASHED_DATE_TIME_NAMES = [
    ("2010-08-28 17.59.38.jpg", DROPBOX_MOMENT, "20100828-175938.jpg"),
    ("2010-08-28 17.59.38_DSCN1111.jpg", DROPBOX_MOMENT, "20100828-175938.DSCN1111.jpg"),
    ("2010-08-27 17.19.26.jpg", datetime(2010, 8, 27, 17, 19, 25), "20100827-171925.jpg"),
    ("2010-08-27 17.19.28.jpg", datetime(2010, 8, 27, 17, 19, 25), "20100827-171925.jpg"),
    ("2010-08-27 17.19.29.jpg", datetime(2010, 8, 27, 17, 19, 25), "20100827-171925.2010-08-27_17.19.29.jpg"),
    ("2010-08-27 17.19.14.jpg", datetime(2010, 8, 27, 17, 19, 25), "20100827-171925.2010-08-27_17.19.14.jpg"),
    ("2010-08-28 17.59.38.jpg", datetime(2010, 8, 29, 0, 10), "20100829-001000.2010-08-28_17.59.38.jpg"),
    ("2010-08-28.jpg", DROPBOX_MOMENT, "20100828-175938.2010-08-28.jpg"),
    ("2010-08-28 Wakacje.jpg", DROPBOX_MOMENT, "20100828-175938.2010-08-28_Wakacje.jpg"),
    ("2010-08-28 17.59.385.jpg", DROPBOX_MOMENT, "20100828-175938.2010-08-28_17.59.385.jpg"),
]

ANDROID_MOMENT = datetime(2011, 11, 16, 23, 0, 40)

PHONE_DATE_TIME_NAMES = [
    ("IMG_20111116_230040.jpg", ANDROID_MOMENT, "20111116-230040.jpg"),
    ("IMG_20111116_230041.jpg", ANDROID_MOMENT, "20111116-230040.jpg"),
    ("VID_20111116_230039.mp4", ANDROID_MOMENT, "20111116-230040.mp4"),
    ("IMG_20111116_230040_HDR.jpg", ANDROID_MOMENT, "20111116-230040.HDR.jpg"),
    ("IMG_20111116_230042.jpg", ANDROID_MOMENT, "20111116-230040.jpg"),
    ("IMG_20111116_230043.jpg", ANDROID_MOMENT, "20111116-230040.jpg"),
    ("IMG_20111116_230044.jpg", ANDROID_MOMENT, "20111116-230040.IMG_20111116_230044.jpg"),
    ("IMG_20111116.jpg", ANDROID_MOMENT, "20111116-230040.IMG_20111116.jpg"),
    ("IMG_20111116_2300401.jpg", ANDROID_MOMENT, "20111116-230040.IMG_20111116_2300401.jpg"),
    ("IMG_20111117_230040.jpg", ANDROID_MOMENT, "20111116-230040.IMG_20111117_230040.jpg"),
    ("PXL_20111116_230040.jpg", ANDROID_MOMENT, "20111116-230040.PXL_20111116_230040.jpg"),
    ("data-2011-11-6-17-50-58.3gp", datetime(2011, 11, 6, 17, 50, 59), "20111106-175059.3gp"),
    ("data-2011-11-27-22-39-37.3gp", datetime(2011, 11, 27, 22, 39, 37), "20111127-223937.3gp"),
    ("data-2011-11-6-7-5-8_x.3gp", datetime(2011, 11, 6, 7, 5, 8), "20111106-070508.x.3gp"),
    ("data-2011-11-6-17-50-48.3gp", datetime(2011, 11, 6, 17, 50, 59), "20111106-175059.data-2011-11-6-17-50-48.3gp"),
    ("2011-11-16 23-00-40 (phone) Ola.m4a", ANDROID_MOMENT, "20111116-230040.(phone)_Ola.m4a"),
    ("2011-11-16 23-00-44 (phone) Ola.m4a", ANDROID_MOMENT, "20111116-230040.2011-11-16_23-00-44_(phone)_Ola.m4a"),
    ("data-2011-11-6-17-50-588.3gp", datetime(2011, 11, 6, 17, 50, 58), "20111106-175058.data-2011-11-6-17-50-588.3gp"),
    ("20111116230040.mp4", ANDROID_MOMENT, "20111116-230040.mp4"),
    ("20111116230037_x.mp4", ANDROID_MOMENT, "20111116-230040.x.mp4"),
    ("20111116230044.mp4", ANDROID_MOMENT, "20111116-230040.20111116230044.mp4"),
    ("201111162300401.mp4", ANDROID_MOMENT, "20111116-230040.201111162300401.mp4"),
]

DOT_COUNTER_NAMES = [
    ("20100826.2.JPG", DOT_COUNTER_MOMENT, "20100826-183504.2.jpg"),
    ("26082010.3.jpg", datetime(2010, 8, 26, 18, 34, 55), "20100826-183455.3.jpg"),
    ("20100826.DSCN1111.jpg", DOT_COUNTER_MOMENT, "20100826-183504.20100826.DSCN1111.jpg"),
    ("20100826.2_kopia.jpg", DOT_COUNTER_MOMENT, "20100826-183504.20100826.2_kopia.jpg"),
    ("20100826.2.jpg", datetime(2010, 8, 27, 0, 10), "20100827-001000.20100826.2.jpg"),
]


@pytest.mark.parametrize(("name", "moment", "expected"), DASHED_DATE_TIME_NAMES)
def test_dashed_date_and_time_that_matches_is_left_out(name: str, moment: datetime, expected: str) -> None:
    assert normalized_name(name, moment, set()) == expected


@pytest.mark.parametrize(("name", "moment", "expected"), DOT_COUNTER_NAMES)
def test_number_after_a_dot_is_kept_as_a_counter(name: str, moment: datetime, expected: str) -> None:
    assert normalized_name(name, moment, set()) == expected


@pytest.mark.parametrize(("name", "moment", "expected"), DASHED_DATE_TIME_NAMES + DOT_COUNTER_NAMES)
def test_name_with_a_dashed_date_or_dot_counter_is_stable(name: str, moment: datetime, expected: str) -> None:
    proposed = normalized_name(name, moment, set())
    assert find_format_fixes([f"2010/08/{proposed}"]) == CandidateLists()


@pytest.mark.parametrize(
    ("path", "fixed"),
    [
        ("2010/08/20100828-175938.2010-08-28_17.59.38.jpg", "20100828-175938.jpg"),
        ("2010/08/20100827-171925.2010-08-27_17.19.26.jpg", "20100827-171925.jpg"),
        ("2010/08/20100826-183504.20100826.2.jpg", "20100826-183504.2.jpg"),
    ],
)
def test_name_renamed_with_a_dashed_date_or_dot_counter_is_a_format_fix(path: str, fixed: str) -> None:
    assert find_format_fixes([path]).format_fixes == [FormatFix(path, fixed)]
    rule = required_name(path, lambda: None, lambda: {path.rsplit("/", 1)[1]})
    assert rule is not None and rule.accepts(fixed)


@pytest.mark.parametrize(("name", "moment", "expected"), PHONE_DATE_TIME_NAMES)
def test_phone_date_and_time_that_matches_is_left_out(name: str, moment: datetime, expected: str) -> None:
    assert normalized_name(name, moment, set()) == expected


@pytest.mark.parametrize(("name", "moment", "expected"), PHONE_DATE_TIME_NAMES)
def test_name_with_a_phone_date_is_stable(name: str, moment: datetime, expected: str) -> None:
    proposed = normalized_name(name, moment, set())
    assert find_format_fixes([f"2011/11/{proposed}"]) == CandidateLists()


@pytest.mark.parametrize(
    ("path", "fixed"),
    [
        ("2011/11/20111116-230040.IMG_20111116_230041.jpg", "20111116-230040.jpg"),
        ("2011/11/20111106-175059.data-2011-11-6-17-50-58.3gp", "20111106-175059.3gp"),
    ],
)
def test_name_renamed_with_a_phone_date_is_a_format_fix(path: str, fixed: str) -> None:
    assert find_format_fixes([path]).format_fixes == [FormatFix(path, fixed)]
    rule = required_name(path, lambda: None, lambda: {path.rsplit("/", 1)[1]})
    assert rule is not None and rule.accepts(fixed)


def test_name_with_a_phone_date_is_proposed_without_it() -> None:
    path = "2011/11/IMG_20111116_230041.jpg"
    lists = build_lists([path], _lookup({path: ANDROID_MOMENT}))
    assert [proposal.proposed_name for proposal in lists.rename_candidates] == ["20111116-230040.jpg"]


# A leading UTC date and time as OneDrive names iPhone camera uploads

WARSAW = ZoneInfo("Europe/Warsaw")
IOS_MOMENT = datetime(2013, 1, 21, 16, 2, 39)

IOS_UTC_NAMES = [
    ("20130121_150239000_iOS.jpg", IOS_MOMENT, WARSAW, "20130121-160239.jpg"),
    ("20100320_105157000_iOS.jpg", datetime(2010, 3, 20, 11, 51, 57), WARSAW, "20100320-115157.jpg"),
    ("20130721_150239000_iOS.jpg", datetime(2013, 7, 21, 17, 2, 39), WARSAW, "20130721-170239.jpg"),
    ("20131231_233000000_iOS.jpg", datetime(2014, 1, 1, 0, 30), WARSAW, "20140101-003000.jpg"),
    ("20130121_150240000_iOS.jpg", IOS_MOMENT, WARSAW, "20130121-160239.jpg"),
    ("20130121_150239000_iOS_HDR.jpg", IOS_MOMENT, WARSAW, "20130121-160239.HDR.jpg"),
    ("20130121_160239000_iOS.jpg", IOS_MOMENT, WARSAW, "20130121-160239.20130121_160239000_iOS.jpg"),
    ("20130121_150239000_iOS.jpg", datetime(2013, 1, 21, 15, 2, 39), ZoneInfo("UTC"), "20130121-150239.jpg"),
    ("20130121_150239000_iOS.jpg", datetime(2013, 1, 21, 15, 2, 39), WARSAW, "20130121-150239.20130121_150239000_iOS.jpg"),
    ("20130121_150239_iOS.jpg", IOS_MOMENT, WARSAW, "20130121-160239.20130121_150239_iOS.jpg"),
    ("20131321_150239000_iOS.jpg", IOS_MOMENT, WARSAW, "20130121-160239.20131321_150239000_iOS.jpg"),
]


@pytest.mark.parametrize(("name", "moment", "zone", "expected"), IOS_UTC_NAMES)
def test_ios_utc_date_and_time_that_matches_is_left_out(name: str, moment: datetime, zone: ZoneInfo, expected: str) -> None:
    assert normalized_name(name, moment, set(), zone) == expected


@pytest.mark.parametrize(("name", "moment", "zone", "expected"), IOS_UTC_NAMES)
def test_name_with_an_ios_utc_date_is_stable(name: str, moment: datetime, zone: ZoneInfo, expected: str) -> None:
    proposed = normalized_name(name, moment, set(), zone)
    assert find_format_fixes([f"{moment:%Y/%m}/{proposed}"], zone=zone) == CandidateLists()


def test_name_renamed_with_an_ios_utc_date_is_a_format_fix() -> None:
    path = "2013/01/20130121-160239.150239000_iOS.jpg"
    assert find_format_fixes([path]).format_fixes == []
    path = "2013/01/20130121-160239.20130121_150239000_iOS.jpg"
    assert find_format_fixes([path], zone=WARSAW).format_fixes == [FormatFix(path, "20130121-160239.jpg")]
    rule = required_name(path, lambda: None, lambda: {path.rsplit("/", 1)[1]}, WARSAW)
    assert rule is not None and rule.accepts("20130121-160239.jpg")


def test_name_with_an_ios_utc_date_is_proposed_in_the_given_zone() -> None:
    path = "2013/01/20130121_150239000_iOS.jpg"
    lists = build_lists([path], _lookup({path: IOS_MOMENT}), zone=WARSAW)
    assert [proposal.proposed_name for proposal in lists.rename_candidates] == ["20130121-160239.jpg"]
    later = datetime(2013, 1, 21, 16, 12, 39)
    utc = build_lists([path], _lookup({path: later}), zone=ZoneInfo("UTC"))
    assert [proposal.proposed_name for proposal in utc.rename_candidates] == ["20130121-161239.20130121_150239000_iOS.jpg"]


def test_name_rule_for_a_name_with_an_ios_utc_date() -> None:
    path = "2013/01/20130121_150239000_iOS.jpg"
    rule = required_name(path, lambda: CaptureDate(IOS_MOMENT, "ExifIFD:DateTimeOriginal"), lambda: {path.rsplit("/", 1)[1]}, WARSAW)
    assert rule is not None and rule.expected == "20130121-160239.jpg"


# An iPhone that took the time zone it was in

GREEK_MOMENT = datetime(2015, 8, 12, 16, 41, 19)

IOS_OTHER_ZONE_NAMES = [
    ("20150812_134119217_iOS.jpg", GREEK_MOMENT, WARSAW, "20150812-164119.jpg"),
    ("20150812_134119000_iOS.jpg", datetime(2015, 8, 12, 19, 26, 19), WARSAW, "20150812-192619.jpg"),
    ("20150812_134119000_iOS.jpg", datetime(2015, 8, 12, 8, 41, 19), WARSAW, "20150812-084119.jpg"),
    ("20150812_134120000_iOS.jpg", GREEK_MOMENT, WARSAW, "20150812-164119.jpg"),
    ("20150812_134122000_iOS.jpg", GREEK_MOMENT, WARSAW, "20150812-164119.jpg"),
    ("20150812_134118000_iOS.jpg", GREEK_MOMENT, WARSAW, "20150812-164119.jpg"),
    ("20150812_134108000_iOS.jpg", GREEK_MOMENT, WARSAW, "20150812-164119.20150812_134108000_iOS.jpg"),
    ("20150812_134123000_iOS.jpg", GREEK_MOMENT, WARSAW, "20150812-164119.20150812_134123000_iOS.jpg"),
    ("20150812_134119000_iOS.jpg", datetime(2015, 8, 13, 3, 41, 19), WARSAW, "20150813-034119.jpg"),
    ("20150812_134119000_iOS.jpg", datetime(2015, 8, 13, 4, 41, 19), WARSAW, "20150813-044119.20150812_134119000_iOS.jpg"),
    ("20150812_134119000_iOS.jpg", datetime(2015, 8, 12, 1, 41, 19), WARSAW, "20150812-014119.jpg"),
    ("20150812_134119000_iOS.jpg", datetime(2015, 8, 12, 0, 41, 19), WARSAW, "20150812-004119.20150812_134119000_iOS.jpg"),
    ("20150812_134119000_iOS.jpg", datetime(2015, 8, 12, 16, 51, 19), WARSAW, "20150812-165119.20150812_134119000_iOS.jpg"),
    ("20150812_134119000_iOS.jpg", datetime(2015, 8, 12, 13, 41, 19), WARSAW, "20150812-134119.20150812_134119000_iOS.jpg"),
    ("20150812_134119217_iOS_HDR.jpg", GREEK_MOMENT, WARSAW, "20150812-164119.HDR.jpg"),
    ("20150812_134119217_iOS.jpg", GREEK_MOMENT, ZoneInfo("UTC"), "20150812-164119.jpg"),
]


@pytest.mark.parametrize(("name", "moment", "zone", "expected"), IOS_OTHER_ZONE_NAMES)
def test_ios_utc_date_and_time_that_matches_in_another_zone_is_left_out(name: str, moment: datetime, zone: ZoneInfo, expected: str) -> None:
    assert normalized_name(name, moment, set(), zone) == expected


@pytest.mark.parametrize(("name", "moment", "zone", "expected"), IOS_OTHER_ZONE_NAMES)
def test_name_with_an_ios_utc_date_in_another_zone_is_stable(name: str, moment: datetime, zone: ZoneInfo, expected: str) -> None:
    proposed = normalized_name(name, moment, set(), zone)
    assert find_format_fixes([f"{moment:%Y/%m}/{proposed}"], zone=zone) == CandidateLists()


def test_name_with_an_ios_utc_date_in_another_zone_is_proposed_without_it() -> None:
    path = "2015/08/Grecja/20150812_134119217_iOS.jpg"
    lists = build_lists([path], _lookup({path: GREEK_MOMENT}), zone=WARSAW)
    assert [proposal.proposed_name for proposal in lists.rename_candidates] == ["20150812-164119.jpg"]
    found = CaptureDate(GREEK_MOMENT, "ExifIFD:DateTimeOriginal")
    rule = required_name(path, lambda: found, lambda: {"20150812_134119217_iOS.jpg"}, WARSAW)
    assert rule is not None and rule.accepts("20150812-164119.jpg")


def test_name_renamed_with_an_ios_utc_date_in_another_zone_is_a_format_fix() -> None:
    path = "2015/08/Grecja/20150812-164119.20150812_134119217_iOS.jpg"
    assert find_format_fixes([path], zone=WARSAW).format_fixes == [FormatFix(path, "20150812-164119.jpg")]
    rule = required_name(path, lambda: None, lambda: {path.rsplit("/", 1)[1]}, WARSAW)
    assert rule is not None and rule.accepts("20150812-164119.jpg")


def test_name_with_a_dashed_date_is_proposed_without_it() -> None:
    path = "2010/08/2010-08-28 17.59.38.jpg"
    lists = build_lists([path], _lookup({path: DROPBOX_MOMENT}))
    assert [proposal.proposed_name for proposal in lists.rename_candidates] == ["20100828-175938.jpg"]


def test_name_rule_for_a_name_with_a_dot_counter() -> None:
    rule = required_name(
        "2010/08/20100826.2.JPG", lambda: CaptureDate(DOT_COUNTER_MOMENT, "ExifIFD:DateTimeOriginal"), lambda: {"20100826.2.JPG"}
    )
    assert rule is not None and rule.expected == "20100826-183504.2.jpg"
    assert rule.accepts("20100826-183504.2.jpg")
    assert not rule.accepts("20100826-183504.20100826.2.jpg")


@pytest.mark.parametrize(
    ("source", "folder"),
    [
        ("2001/02/a.jpg", "2001/03"),
        ("2001/02/a.jpg", "1999/12"),
        ("2001/02/Sylwester/a.jpg", "2001/01/Sylwester"),
        ("2001/02/Sylwester/dzien1/a.jpg", "2001/01/Sylwester/dzien1"),
        ("import/a.jpg", "2001/02"),
        ("a.jpg", "2001/02"),
        ("2001/a.jpg", "2001/02"),
        ("2001/13/a.jpg", "2001/12"),
        ("2001/02/Syl\nwester/a.jpg", "2001/01/Syl\nwester"),
    ],
)
def test_move_may_change_the_month(source: str, folder: str) -> None:
    check_move_folder(source, folder)


@pytest.mark.parametrize(
    ("source", "folder", "required"),
    [
        ("2001/02/a.jpg", "2001/02/Sylwester", "yyyy/MM"),
        ("2001/02/a.jpg", "2001", "yyyy/MM"),
        ("2001/02/a.jpg", "import", "yyyy/MM"),
        ("2001/02/a.jpg", ".", "yyyy/MM"),
        ("2001/02/a.jpg", "2001/13", "yyyy/MM"),
        ("2001/02/a.jpg", "import/2001/03", "yyyy/MM"),
        ("2001/02/Sylwester/a.jpg", "2001/01", "yyyy/MM/Sylwester"),
        ("2001/02/Sylwester/a.jpg", "2001/01/Ferie", "yyyy/MM/Sylwester"),
        ("2001/02/Sylwester/a.jpg", "2001/01/sylwester", "yyyy/MM/Sylwester"),
        ("2001/02/Sylwester/a.jpg", "2001/01/Sylwester/dzien1", "yyyy/MM/Sylwester"),
        ("2001/02/Sylwester/dzien1/a.jpg", "2001/01/Sylwester", "yyyy/MM/Sylwester/dzien1"),
        ("2001/02/Syl\nwester/a.jpg", "2001/01", "yyyy/MM/Syl\nwester"),
        ("import/a.jpg", "archiwum", "yyyy/MM"),
        ("import/a.jpg", "2001/02/Sylwester", "yyyy/MM"),
        ("2001/a.jpg", "2002", "yyyy/MM"),
    ],
)
def test_move_may_not_change_the_level_or_event(source: str, folder: str, required: str) -> None:
    with pytest.raises(MoveRuleViolation, match=f"to a folder {required}, where"):
        check_move_folder(source, folder)


# A leading day and counter as Windows Phone cameras name photos

WP_MOMENT = datetime(2013, 3, 19, 9, 36, 16)

WINDOWS_PHONE_NAMES = [
    ("WP_20130319_001.jpg", WP_MOMENT, "20130319-093616.001.jpg"),
    ("WP_20130319_001_HDR.jpg", WP_MOMENT, "20130319-093616.001_HDR.jpg"),
    ("WP_20130320_001.jpg", WP_MOMENT, "20130319-093616.WP_20130320_001.jpg"),
    ("WP_20130319_0012.jpg", WP_MOMENT, "20130319-093616.WP_20130319_0012.jpg"),
    ("WP_20130319.jpg", WP_MOMENT, "20130319-093616.WP_20130319.jpg"),
    ("WP_20130319_09_36_16_Pro.jpg", WP_MOMENT, "20130319-093616.Pro.jpg"),
]


@pytest.mark.parametrize(("name", "moment", "expected"), WINDOWS_PHONE_NAMES)
def test_windows_phone_day_that_matches_leaves_the_counter(name: str, moment: datetime, expected: str) -> None:
    assert normalized_name(name, moment, set()) == expected


@pytest.mark.parametrize(("name", "moment", "expected"), WINDOWS_PHONE_NAMES)
def test_name_with_a_windows_phone_day_is_stable(name: str, moment: datetime, expected: str) -> None:
    assert find_format_fixes([f"{moment:%Y/%m}/{expected}"]) == CandidateLists()


def test_name_renamed_with_a_windows_phone_day_is_a_format_fix() -> None:
    path = "2013/03/20130319-093616.WP_20130319_001.jpg"
    assert find_format_fixes([path]).format_fixes == [FormatFix(path, "20130319-093616.001.jpg")]
    rule = required_name(path, lambda: None, lambda: {path.rsplit("/", 1)[1]})
    assert rule is not None and rule.accepts("20130319-093616.001.jpg")


def test_name_with_a_windows_phone_day_is_proposed_with_the_counter() -> None:
    path = "2013/03/WP_20130319_001.jpg"
    lists = build_lists([path], _lookup({path: WP_MOMENT}))
    assert [proposal.proposed_name for proposal in lists.rename_candidates] == ["20130319-093616.001.jpg"]


# A leading day and time as Windows Phone Smart Shoot saves its combined photos

SMART_SHOOT_MOMENT = datetime(2013, 7, 27, 16, 59, 47)

SMART_SHOOT_NAMES = [
    ("WP_20130727_17_00_11_SmartShoot.jpg", SMART_SHOOT_MOMENT, "20130727-165947.SmartShoot.jpg"),
    ("WP_20130727_16_59_46_SmartShoot.jpg", SMART_SHOOT_MOMENT, "20130727-165947.SmartShoot.jpg"),
    ("WP_20130727_17_00_47_SmartShoot.jpg", SMART_SHOOT_MOMENT, "20130727-165947.SmartShoot.jpg"),
    ("WP_20130727_17_00_11_SmartShoot_2.jpg", SMART_SHOOT_MOMENT, "20130727-165947.SmartShoot_2.jpg"),
    ("WP_20130727_17_00_48_SmartShoot.jpg", SMART_SHOOT_MOMENT, "20130727-165947.WP_20130727_17_00_48_SmartShoot.jpg"),
    ("WP_20130727_16_59_45_SmartShoot.jpg", SMART_SHOOT_MOMENT, "20130727-165947.WP_20130727_16_59_45_SmartShoot.jpg"),
    ("WP_20130728_17_00_11_SmartShoot.jpg", SMART_SHOOT_MOMENT, "20130727-165947.WP_20130728_17_00_11_SmartShoot.jpg"),
    ("WP_20130727_17_00_11_Pro.jpg", SMART_SHOOT_MOMENT, "20130727-165947.Pro.jpg"),
    ("WP_20130727_25_00_11_SmartShoot.jpg", SMART_SHOOT_MOMENT, "20130727-165947.WP_20130727_25_00_11_SmartShoot.jpg"),
]


@pytest.mark.parametrize(("name", "moment", "expected"), SMART_SHOOT_NAMES)
def test_smart_shoot_time_up_to_a_minute_later_leaves_smart_shoot(name: str, moment: datetime, expected: str) -> None:
    assert normalized_name(name, moment, set()) == expected


@pytest.mark.parametrize(("name", "moment", "expected"), SMART_SHOOT_NAMES)
def test_name_with_a_smart_shoot_time_is_stable(name: str, moment: datetime, expected: str) -> None:
    assert find_format_fixes([f"{moment:%Y/%m}/{expected}"]) == CandidateLists()


def test_name_renamed_with_a_smart_shoot_time_is_a_format_fix() -> None:
    path = "2013/07/20130727-165947.WP_20130727_17_00_11_SmartShoot.jpg"
    assert find_format_fixes([path]).format_fixes == [FormatFix(path, "20130727-165947.SmartShoot.jpg")]
    rule = required_name(path, lambda: None, lambda: {path.rsplit("/", 1)[1]})
    assert rule is not None and rule.accepts("20130727-165947.SmartShoot.jpg")


def test_two_smart_shoot_photos_of_one_second_get_a_suffix() -> None:
    paths = ["2013/07/WP_20130727_17_00_11_SmartShoot.jpg", "2013/07/WP_20130727_17_00_20_SmartShoot.jpg"]
    lists = build_lists(paths, _lookup(dict.fromkeys(paths, SMART_SHOOT_MOMENT)))
    names = sorted(proposal.proposed_name for proposal in lists.rename_candidates)
    assert names == ["20130727-165947-1.SmartShoot.jpg", "20130727-165947.SmartShoot.jpg"]


# A counter, a day or range of days and a title, as album exports name photos

ALBUM_MOMENT = datetime(2014, 8, 16, 13, 3, 20)

ALBUM_NAMES = [
    ("001_15-17.08.2014_Kazimierz.jpg", ALBUM_MOMENT, "20140816-130320.001.jpg"),
    ("001_15-17.08.2014_Kazimierz.jpg", datetime(2014, 8, 15, 13, 39, 49), "20140815-133949.001.jpg"),
    ("001_15-17.08.2014_Kazimierz.jpg", datetime(2014, 8, 17, 23, 59, 59), "20140817-235959.001.jpg"),
    ("001_16.8.2014.jpg", ALBUM_MOMENT, "20140816-130320.001.jpg"),
    ("001_16.08.2014_Wycieczka Kazimierz.jpg", ALBUM_MOMENT, "20140816-130320.001.jpg"),
    ("001_15-17.08.2014_Kazimierz.jpg", datetime(2014, 8, 18, 9, 0, 0), "20140818-090000.001_15-17.08.2014_Kazimierz.jpg"),
    ("001_15-17.08.2014_Kazimierz.jpg", datetime(2014, 8, 14, 9, 0, 0), "20140814-090000.001_15-17.08.2014_Kazimierz.jpg"),
    ("001_15-17.08.2013_Kazimierz.jpg", ALBUM_MOMENT, "20140816-130320.001_15-17.08.2013_Kazimierz.jpg"),
    ("001_15-32.08.2014_Kazimierz.jpg", ALBUM_MOMENT, "20140816-130320.001_15-32.08.2014_Kazimierz.jpg"),
    ("001_15-17.08.2014Kazimierz.jpg", ALBUM_MOMENT, "20140816-130320.001_15-17.08.2014Kazimierz.jpg"),
    ("Kazimierz_15-17.08.2014.jpg", ALBUM_MOMENT, "20140816-130320.Kazimierz_15-17.08.2014.jpg"),
]


@pytest.mark.parametrize(("name", "moment", "expected"), ALBUM_NAMES)
def test_album_counter_with_a_matching_day_range_keeps_the_counter(name: str, moment: datetime, expected: str) -> None:
    assert normalized_name(name, moment, set()) == expected


@pytest.mark.parametrize(("name", "moment", "expected"), ALBUM_NAMES)
def test_name_with_an_album_day_range_is_stable(name: str, moment: datetime, expected: str) -> None:
    assert find_format_fixes([f"{moment:%Y/%m}/{expected}"]) == CandidateLists()


def test_name_renamed_with_an_album_day_range_is_a_format_fix() -> None:
    path = "2014/08/Wycieczka Kazimierz/20140815-133949.001_15-17.08.2014_Kazimierz.jpg"
    assert find_format_fixes([path]).format_fixes == [FormatFix(path, "20140815-133949.001.jpg")]
    rule = required_name(path, lambda: None, lambda: {path.rsplit("/", 1)[1]})
    assert rule is not None and rule.accepts("20140815-133949.001.jpg")


def test_album_name_in_an_event_folder_is_proposed_with_the_counter() -> None:
    path = "2014/08/Wycieczka Kazimierz/014_15-17.08.2014_Kazimierz.jpg"
    lists = build_lists([path], _lookup({path: ALBUM_MOMENT}))
    assert [proposal.proposed_name for proposal in lists.rename_candidates] == ["20140816-130320.014.jpg"]


# A leading day and time as the Lumia Camera app names photos taken in a mode

MODE_MOMENT = datetime(2014, 10, 23, 21, 1, 52)

CAMERA_MODE_NAMES = [
    ("20141023_21_02_02_Selfie.jpg", MODE_MOMENT, "20141023-210152.Selfie.jpg"),
    ("20141023_21_30_36_Selfie.jpg", datetime(2014, 10, 23, 21, 29, 4), "20141023-212904.Selfie.jpg"),
    ("20141025_12_48_02_Smart.jpg", datetime(2014, 10, 25, 12, 47, 58), "20141025-124758.Smart.jpg"),
    ("20141025_12_48_56_Pro.jpg", datetime(2014, 10, 25, 12, 48, 54), "20141025-124854.Pro.jpg"),
    ("20141023_21_03_52_Selfie.jpg", MODE_MOMENT, "20141023-210152.Selfie.jpg"),
    ("20141023_21_01_51_Selfie.jpg", MODE_MOMENT, "20141023-210152.Selfie.jpg"),
    ("20141023_21_02_02_Selfie_2.jpg", MODE_MOMENT, "20141023-210152.Selfie_2.jpg"),
    ("20141023_21_03_53_Selfie.jpg", MODE_MOMENT, "20141023-210152.20141023_21_03_53_Selfie.jpg"),
    ("20141023_21_01_49_Selfie.jpg", MODE_MOMENT, "20141023-210152.Selfie.jpg"),
    ("20141023_21_01_48_Selfie.jpg", MODE_MOMENT, "20141023-210152.Selfie.jpg"),
    ("20141023_21_01_47_Selfie.jpg", MODE_MOMENT, "20141023-210152.20141023_21_01_47_Selfie.jpg"),
    ("20160731_12_31_53_Pro.jpg", datetime(2016, 7, 31, 12, 31, 57), "20160731-123157.Pro.jpg"),
    ("20141025_12_14_48_Selfie.jpg", datetime(2014, 10, 25, 11, 10, 18), "20141025-111018.20141025_12_14_48_Selfie.jpg"),
    ("20141024_21_02_02_Selfie.jpg", MODE_MOMENT, "20141023-210152.20141024_21_02_02_Selfie.jpg"),
    ("20141023_21_02_02_Selfies.jpg", MODE_MOMENT, "20141023-210152.21_02_02_Selfies.jpg"),
    ("20141023_21_02_02_Panorama.jpg", MODE_MOMENT, "20141023-210152.21_02_02_Panorama.jpg"),
    ("WP_20141023_21_02_02_Pro.jpg", MODE_MOMENT, "20141023-210152.Pro.jpg"),
    ("20160615_14_41_25_Pro.jpg", datetime(2016, 6, 15, 14, 41, 28), "20160615-144128.Pro.jpg"),
    ("WP_20141023_21_01_51_Selfie.jpg", MODE_MOMENT, "20141023-210152.Selfie.jpg"),
    ("WP_20141023_21_03_53_Pro.jpg", MODE_MOMENT, "20141023-210152.WP_20141023_21_03_53_Pro.jpg"),
    ("WP_20141024_21_02_02_Pro.jpg", MODE_MOMENT, "20141023-210152.WP_20141024_21_02_02_Pro.jpg"),
    ("WP_20141023_21_02_02_Panorama.jpg", MODE_MOMENT, "20141023-210152.WP_20141023_21_02_02_Panorama.jpg"),
    ("20161015_20_01_37_Rich.jpg", datetime(2016, 10, 15, 20, 1, 38), "20161015-200138.Rich.jpg"),
    ("WP_20161016_14_03_56_Rich.jpg", datetime(2016, 10, 16, 14, 3, 58), "20161016-140358.Rich.jpg"),
    ("20161015_20_01_37_Richer.jpg", datetime(2016, 10, 15, 20, 1, 38), "20161015-200138.20_01_37_Richer.jpg"),
]


@pytest.mark.parametrize(("name", "moment", "expected"), CAMERA_MODE_NAMES)
def test_camera_mode_time_up_to_two_minutes_later_leaves_the_mode(name: str, moment: datetime, expected: str) -> None:
    assert normalized_name(name, moment, set()) == expected


@pytest.mark.parametrize(("name", "moment", "expected"), CAMERA_MODE_NAMES)
def test_name_with_a_camera_mode_time_is_stable(name: str, moment: datetime, expected: str) -> None:
    assert find_format_fixes([f"{moment:%Y/%m}/{expected}"]) == CandidateLists()


def test_name_renamed_with_a_camera_mode_time_is_a_format_fix() -> None:
    path = "2014/10/20141023-210152.20141023_21_02_02_Selfie.jpg"
    assert find_format_fixes([path]).format_fixes == [FormatFix(path, "20141023-210152.Selfie.jpg")]
    rule = required_name(path, lambda: None, lambda: {path.rsplit("/", 1)[1]})
    assert rule is not None and rule.accepts("20141023-210152.Selfie.jpg")


def test_two_camera_mode_photos_of_one_second_get_a_suffix() -> None:
    paths = ["2014/10/20141023_21_31_18_Selfie.jpg", "2014/10/20141023_21_31_30_Selfie.jpg"]
    lists = build_lists(paths, _lookup(dict.fromkeys(paths, datetime(2014, 10, 23, 21, 31, 3))))
    names = sorted(proposal.proposed_name for proposal in lists.rename_candidates)
    assert names == ["20141023-213103-1.Selfie.jpg", "20141023-213103.Selfie.jpg"]


def test_phone_copy_of_a_camera_mode_photo_gets_a_suffix_next_to_the_renamed_one() -> None:
    folder = {"20160426-142146.pro.jpg"}
    assert normalized_name("WP_20160426_14_21_45_Pro.jpg", datetime(2016, 4, 26, 14, 21, 46), folder) == "20160426-142146-1.Pro.jpg"


def test_rich_photo_its_phone_copy_and_second_version_share_the_name_with_suffixes() -> None:
    moment = datetime(2016, 10, 15, 20, 1, 38)
    folder = {"20161015-200138.rich.jpg", "20161015-200138-1.rich.jpg"}
    assert normalized_name("20161015_20_01_37_Rich (2).jpg", moment, folder) == "20161015-200138-2.Rich.jpg"


def test_name_renamed_with_a_phone_copy_camera_mode_time_is_a_format_fix() -> None:
    path = "2016/04/20160426-142146.WP_20160426_14_21_45_Pro.jpg"
    assert find_format_fixes([path]).format_fixes == [FormatFix(path, "20160426-142146.Pro.jpg")]


# A day and time written yyyyMMdd HH.mm.ss

SPACED_TIME_NAMES = [
    ("20131031 19.46.52.jpg", datetime(2013, 10, 31, 19, 46, 51), "20131031-194651.jpg"),
    ("20131113 21.04.14.jpg", datetime(2013, 11, 13, 21, 4, 14), "20131113-210414.jpg"),
    ("20131113 21.04.14_DSCN1111.jpg", datetime(2013, 11, 13, 21, 4, 14), "20131113-210414.DSCN1111.jpg"),
    ("20131031 19.46.58.jpg", datetime(2013, 10, 31, 19, 46, 51), "20131031-194651.20131031_19.46.58.jpg"),
    ("20131030 19.46.52.jpg", datetime(2013, 10, 31, 19, 46, 51), "20131031-194651.20131030_19.46.52.jpg"),
]


@pytest.mark.parametrize(("name", "moment", "expected"), SPACED_TIME_NAMES)
def test_day_and_time_with_dots_after_a_space_count_as_the_compact_form(name: str, moment: datetime, expected: str) -> None:
    assert normalized_name(name, moment, set()) == expected


@pytest.mark.parametrize(("name", "moment", "expected"), SPACED_TIME_NAMES)
def test_name_with_a_spaced_time_is_stable(name: str, moment: datetime, expected: str) -> None:
    assert find_format_fixes([f"{moment:%Y/%m}/{expected}"]) == CandidateLists()


def test_name_renamed_with_a_spaced_time_is_a_format_fix() -> None:
    path = "2013/10/20131031-194651.20131031_19.46.52.jpg"
    assert find_format_fixes([path]).format_fixes == [FormatFix(path, "20131031-194651.jpg")]


# A Lumia Camera name without a mode, yyyyMMdd_HH_mm_ss

LUMIA_TIME_NAMES = [
    # The only such file in the library: a Lumia 640 XL photo of 2016/12, saved three seconds before its EXIF time.
    ("20161203_14_29_48.jpg", datetime(2016, 12, 3, 14, 29, 51), "20161203-142951.jpg"),
    ("20161203_14_29_47.jpg", datetime(2016, 12, 3, 14, 29, 51), "20161203-142951.jpg"),
    ("20161203_14_31_51.jpg", datetime(2016, 12, 3, 14, 29, 51), "20161203-142951.jpg"),
    # Outside the window, or more after the time, the stem is judged as before.
    ("20161203_14_29_46.jpg", datetime(2016, 12, 3, 14, 29, 51), "20161203-142951.14_29_46.jpg"),
    ("20161203_14_31_52.jpg", datetime(2016, 12, 3, 14, 29, 51), "20161203-142951.14_31_52.jpg"),
    ("20161203_14_29_48_x.jpg", datetime(2016, 12, 3, 14, 29, 51), "20161203-142951.14_29_48_x.jpg"),
    ("20161203_14_29_61.jpg", datetime(2016, 12, 3, 14, 29, 51), "20161203-142951.20161203_14_29_61.jpg"),
]
# A copy keeps its stem, as other copies whose stem would be empty do.
LUMIA_TIME_COPIES = [
    ("20161203_14_29_48 1.jpg", datetime(2016, 12, 3, 14, 29, 51), "20161203-142951.20161203_14_29_48_1.jpg"),
    ("20161203_14_29_48 (2).jpg", datetime(2016, 12, 3, 14, 29, 51), "20161203-142951.20161203_14_29_48_(2).jpg"),
]


@pytest.mark.parametrize(("name", "moment", "expected"), LUMIA_TIME_NAMES + LUMIA_TIME_COPIES)
def test_lumia_time_without_a_mode_is_left_out_in_the_camera_mode_window(name: str, moment: datetime, expected: str) -> None:
    assert normalized_name(name, moment, set()) == expected


@pytest.mark.parametrize(("name", "moment", "expected"), LUMIA_TIME_NAMES)
def test_name_with_a_lumia_time_is_stable(name: str, moment: datetime, expected: str) -> None:
    assert find_format_fixes([f"{moment:%Y/%m}/{expected}"]) == CandidateLists()


# A later save time, yyyyMMdd_HHmmss after the capture time

SAVED_LATER_NAMES = [
    # Redmi 4X gallery copies of 2017: the original keeps the name, the copy gets the next free -N suffix.
    ("20171025_181755.jpg", datetime(2017, 10, 25, 18, 17, 10), {"20171025-181710.jpg"}, "20171025-181710-1.jpg"),
    ("20190106_120317.jpg", datetime(2019, 1, 6, 12, 0, 34), {"20190106-120034.jpg", "20190106-120034-1.jpg"}, "20190106-120034-2.jpg"),
    # Saved days later, and the only version of the photo.
    ("20171107_073545.jpg", datetime(2017, 10, 13, 16, 11, 33), set(), "20171013-161133.jpg"),
    ("20171218_152951.jpeg", datetime(2017, 12, 18, 15, 29, 33), set(), "20171218-152933.jpeg"),
    # Four seconds later is the first time past the matching window.
    ("20171218_152937.jpg", datetime(2017, 12, 18, 15, 29, 33), set(), "20171218-152933.jpg"),
    # Within the window the date only repeats the capture time, as before.
    ("20171218_152936.jpg", datetime(2017, 12, 18, 15, 29, 33), set(), "20171218-152933.jpg"),
    ("20171218 152951.jpg", datetime(2017, 12, 18, 15, 29, 33), set(), "20171218-152933.jpg"),
]
# An earlier time, more text, another form or an invalid time keep the stem as before.
NOT_SAVED_LATER_NAMES = [
    ("20171218_152922.jpg", datetime(2017, 12, 18, 15, 29, 33), "20171218-152933.20171218_152922.jpg"),
    ("20171218_152951_x.jpg", datetime(2017, 12, 18, 15, 29, 33), "20171218-152933.20171218_152951_x.jpg"),
    ("IMG_20171218_152951.jpg", datetime(2017, 12, 18, 15, 29, 33), "20171218-152933.IMG_20171218_152951.jpg"),
    ("20171218_152951 1.jpg", datetime(2017, 12, 18, 15, 29, 33), "20171218-152933.20171218_152951_1.jpg"),
    ("20171218_156051.jpg", datetime(2017, 12, 18, 15, 29, 33), "20171218-152933.20171218_156051.jpg"),
]


@pytest.mark.parametrize(("name", "moment", "taken", "expected"), SAVED_LATER_NAMES)
def test_later_save_time_is_left_out(name: str, moment: datetime, taken: set[str], expected: str) -> None:
    assert normalized_name(name, moment, taken) == expected


@pytest.mark.parametrize(("name", "moment", "expected"), NOT_SAVED_LATER_NAMES)
def test_other_stems_are_not_a_later_save_time(name: str, moment: datetime, expected: str) -> None:
    assert normalized_name(name, moment, set()) == expected


@pytest.mark.parametrize(("name", "moment", "taken", "expected"), SAVED_LATER_NAMES)
def test_name_without_a_later_save_time_is_stable(name: str, moment: datetime, taken: set[str], expected: str) -> None:
    assert find_format_fixes([f"{moment:%Y/%m}/{expected}"]) == CandidateLists()


def test_name_renamed_with_a_later_save_time_is_a_format_fix() -> None:
    original, copy = "2017/10/20171025-181710.jpg", "2017/10/20171025-181710.20171025_181755.jpg"
    assert find_format_fixes([original, copy]).format_fixes == [FormatFix(copy, "20171025-181710-1.jpg")]


# A copy marker after a leading date

COPY_MOMENT = datetime(2014, 10, 26, 9, 46, 54)

COPY_NAMES = [
    ("20141026_006 1.jpg", COPY_MOMENT, {"20141026-094654.006.jpg"}, "20141026-094654-1.006.jpg"),
    ("20141026_006 1.jpg", COPY_MOMENT, set(), "20141026-094654.006.jpg"),
    ("20141026_006  12.jpg", COPY_MOMENT, set(), "20141026-094654.006.jpg"),
    ("20141026_07_44_23_Pro 1.jpg", datetime(2014, 10, 26, 7, 44, 22), {"20141026-074422.pro.jpg"}, "20141026-074422-1.Pro.jpg"),
    ("20141025_006 1.jpg", COPY_MOMENT, set(), "20141026-094654.20141025_006_1.jpg"),
    ("Wakacje 1.jpg", COPY_MOMENT, set(), "20141026-094654.Wakacje_1.jpg"),
    ("20141026_006 (2).jpg", COPY_MOMENT, set(), "20141026-094654.006.jpg"),
    ("20141026_006 (2).jpg", COPY_MOMENT, {"20141026-094654.006.jpg"}, "20141026-094654-1.006.jpg"),
    ("20141026_09_47_02_Pro (2).jpg", COPY_MOMENT, set(), "20141026-094654.Pro.jpg"),
    ("20141025_006 (2).jpg", COPY_MOMENT, set(), "20141026-094654.20141025_006_(2).jpg"),
    ("Wakacje (2).jpg", COPY_MOMENT, set(), "20141026-094654.Wakacje_(2).jpg"),
    ("20141026_006 (kopia).jpg", COPY_MOMENT, set(), "20141026-094654.006_(kopia).jpg"),
    # Nothing but the day before the marker: the space separates, and the digits are kept as with `_`.
    ("20141026 1.jpg", COPY_MOMENT, set(), "20141026-094654.1.jpg"),
]


@pytest.mark.parametrize(("name", "moment", "taken", "expected"), COPY_NAMES)
def test_copy_marker_is_left_out_with_the_date(name: str, moment: datetime, taken: set[str], expected: str) -> None:
    assert normalized_name(name, moment, taken) == expected


def test_copy_and_original_are_proposed_with_a_suffix() -> None:
    paths = ["2014/10/20141026_006 1.jpg", "2014/10/20141026_006.jpg"]
    lists = build_lists(paths, _lookup(dict.fromkeys(paths, COPY_MOMENT)))
    names = sorted(proposal.proposed_name for proposal in lists.rename_candidates)
    assert names == ["20141026-094654-1.006.jpg", "20141026-094654.006.jpg"]


def test_copy_next_to_a_renamed_original_may_take_the_suffix() -> None:
    path = "2014/10/20141026_006 1.jpg"
    rule = required_name(
        path, lambda: CaptureDate(COPY_MOMENT, "ExifIFD:DateTimeOriginal"), lambda: {"20141026_006 1.jpg", "20141026-094654.006.jpg"}
    )
    assert rule is not None and rule.accepts("20141026-094654-1.006.jpg")


def test_marked_copy_gets_the_suffix_whatever_the_path_order() -> None:
    # The space before a marker sorts before the dot, so the copy comes first in path order, but the original takes the name.
    paths = [
        "2024/07/20240728_114232 1.heic",
        "2024/07/20240728_114232.heic",
        "2024/03/20240307_125603 (2).jpg",
        "2024/03/20240307_125603.jpg",
    ]
    moments = {paths[0]: datetime(2024, 7, 28, 11, 42, 32), paths[2]: datetime(2024, 3, 7, 12, 56, 4)}
    dates = {path: moments.get(path, moments[paths[0] if "0728" in path else paths[2]]) for path in paths}
    lists = build_lists(paths, _lookup(dates))
    assert {proposal.relative_path: proposal.proposed_name for proposal in lists.rename_candidates} == {
        "2024/07/20240728_114232.heic": "20240728-114232.heic",
        "2024/07/20240728_114232 1.heic": "20240728-114232-1.heic",
        "2024/03/20240307_125603.jpg": "20240307-125604.jpg",
        "2024/03/20240307_125603 (2).jpg": "20240307-125604-1.jpg",
    }


# A copy marker after a day and full time that only repeat the capture time (2021/08, 2021/10, 2022/06)

FULL_TIME_COPY_NAMES = [
    ("20210818_145545 1.jpg", datetime(2021, 8, 18, 14, 55, 50), {"20210818-145550.jpg"}, "20210818-145550-1.jpg"),
    ("20210818_145545 (2).jpg", datetime(2021, 8, 18, 14, 55, 50), {"20210818-145550.jpg"}, "20210818-145550-1.jpg"),
    ("20211010_154130_1.jpg", datetime(2021, 10, 10, 15, 41, 32), {"20211010-154132.jpg"}, "20211010-154132-1.jpg"),
    ("20220323_211959_12.jpg", datetime(2022, 3, 23, 21, 20, 1), {"20220323-212001.jpg"}, "20220323-212001-1.jpg"),
    # The Google Photos editor marks an edited copy with ~2 (2020/01, 2020/07).
    ("20200122_171706~2.jpg", datetime(2020, 1, 22, 17, 17, 6), {"20200122-171706.jpg"}, "20200122-171706-1.jpg"),
    ("20200723_171420~2.jpg", datetime(2020, 7, 23, 17, 14, 20), {"20200723-171420.jpg"}, "20200723-171420-1.jpg"),
    # An Android IMG_ or VID_ prefix before the time (2023/06, Cyprus trip), also when the capture time is a second later.
    ("IMG_20230608_121610_1.jpg", datetime(2023, 6, 8, 12, 16, 10), {"20230608-121610.jpg"}, "20230608-121610-1.jpg"),
    ("IMG_20230607_082901_1.jpg", datetime(2023, 6, 7, 8, 29, 2), {"20230607-082901.jpg", "20230607-082902.jpg"}, "20230607-082902-1.jpg"),
    ("VID_20230612_053228 1.mp4", datetime(2023, 6, 12, 5, 32, 28), {"20230612-053228.mp4"}, "20230612-053228-1.mp4"),
    ("IMG_20230609_091423_1.jpg", datetime(2023, 6, 9, 9, 14, 23), set(), "20230609-091423.jpg"),
    # The only version keeps the capture time alone.
    ("20211023_140438_1.jpg", datetime(2021, 10, 23, 14, 4, 39), set(), "20211023-140439.jpg"),
    ("20200801_112818~2.jpg", datetime(2020, 8, 1, 11, 28, 20), set(), "20200801-112820.jpg"),
    ("20220608_113207~2.jpg", datetime(2022, 6, 8, 11, 32, 10), set(), "20220608-113210.jpg"),
]
# A time outside the window, a leading zero, a longer number, a lone day or more text keep the stem as before.
NOT_FULL_TIME_COPY_NAMES = [
    ("20200924_103156_01.jpg", datetime(2020, 9, 24, 10, 31, 56), "20200924-103156.01.jpg"),
    ("20200101_120000_123.jpg", datetime(2020, 1, 1, 12, 0, 0), "20200101-120000.123.jpg"),
    ("20061020_201154 001.jpg", datetime(2006, 10, 20, 20, 11, 54), "20061020-201154.001.jpg"),
    ("20211205_154825 1.jpg", datetime(2021, 12, 5, 15, 48, 36), "20211205-154836.20211205_154825_1.jpg"),
    ("20171218_152951 1.jpg", datetime(2017, 12, 18, 15, 29, 33), "20171218-152933.20171218_152951_1.jpg"),
    ("20141026 1.jpg", COPY_MOMENT, "20141026-094654.1.jpg"),
    ("20210818_145545_1_x.jpg", datetime(2021, 8, 18, 14, 55, 50), "20210818-145550.1_x.jpg"),
    ("20200122_171706~02.jpg", datetime(2020, 1, 22, 17, 17, 6), "20200122-171706.20200122_171706~02.jpg"),
    ("20200122_171706~2.jpg", datetime(2020, 1, 22, 17, 17, 30), "20200122-171730.20200122_171706~2.jpg"),
    ("20200122_171706~2x.jpg", datetime(2020, 1, 22, 17, 17, 6), "20200122-171706.20200122_171706~2x.jpg"),
    ("IMG_20230608_121610_01.jpg", datetime(2023, 6, 8, 12, 16, 10), "20230608-121610.01.jpg"),
    ("IMG_20230608_121610_1.jpg", datetime(2023, 6, 8, 12, 17, 40), "20230608-121740.IMG_20230608_121610_1.jpg"),
]


COMPACT_CAMERA_COPY_NAMES = [
    (
        "IMG20250329210112 1.jpg",
        datetime(2025, 3, 29, 21, 1, 12),
        {"20250329-210112.img20250329210112.jpg"},
        "20250329-210112-1.IMG20250329210112.jpg",
    ),
    ("IMG20250329210112 1.jpg", datetime(2025, 3, 29, 21, 1, 12), set(), "20250329-210112.IMG20250329210112.jpg"),
    (
        "IMG20250329210112 (2).jpg",
        datetime(2025, 3, 29, 21, 1, 12),
        {"20250329-210112.img20250329210112.jpg"},
        "20250329-210112-1.IMG20250329210112.jpg",
    ),
    (
        "VID20250329210112 1.mp4",
        datetime(2025, 3, 29, 21, 1, 12),
        {"20250329-210112.vid20250329210112.mp4"},
        "20250329-210112-1.VID20250329210112.mp4",
    ),
    (
        "IMG20250329210102 1.jpg",
        datetime(2025, 3, 29, 21, 1, 12),
        {"20250329-210112.img20250329210102.jpg"},
        "20250329-210112-1.IMG20250329210102.jpg",
    ),
    (
        "IMG20250329210115 1.jpg",
        datetime(2025, 3, 29, 21, 1, 12),
        {"20250329-210112.img20250329210115.jpg"},
        "20250329-210112-1.IMG20250329210115.jpg",
    ),
]
NOT_COMPACT_CAMERA_COPY_NAMES = [
    ("IMG20250329210101 1.jpg", datetime(2025, 3, 29, 21, 1, 12), "20250329-210112.IMG20250329210101_1.jpg"),
    ("IMG20250329210116 1.jpg", datetime(2025, 3, 29, 21, 1, 12), "20250329-210112.IMG20250329210116_1.jpg"),
    ("IMG20250329210112 01.jpg", datetime(2025, 3, 29, 21, 1, 12), "20250329-210112.IMG20250329210112_01.jpg"),
    ("IMG20250328210112 1.jpg", datetime(2025, 3, 29, 21, 1, 12), "20250329-210112.IMG20250328210112_1.jpg"),
    ("IMG202503292101121 1.jpg", datetime(2025, 3, 29, 21, 1, 12), "20250329-210112.IMG202503292101121_1.jpg"),
]


@pytest.mark.parametrize(("name", "moment", "taken", "expected"), COMPACT_CAMERA_COPY_NAMES)
def test_copy_marker_after_a_compact_camera_name_keeps_the_original_stem(
    name: str, moment: datetime, taken: set[str], expected: str
) -> None:
    assert normalized_name(name, moment, taken) == expected


@pytest.mark.parametrize(("name", "moment", "expected"), NOT_COMPACT_CAMERA_COPY_NAMES)
def test_other_compact_camera_copies_keep_the_marker(name: str, moment: datetime, expected: str) -> None:
    assert normalized_name(name, moment, set()) == expected


@pytest.mark.parametrize(("name", "moment", "taken", "expected"), FULL_TIME_COPY_NAMES)
def test_copy_marker_after_a_matching_full_time_is_left_out(name: str, moment: datetime, taken: set[str], expected: str) -> None:
    assert normalized_name(name, moment, taken) == expected


@pytest.mark.parametrize(("name", "moment", "expected"), NOT_FULL_TIME_COPY_NAMES)
def test_other_stems_keep_the_copy_marker(name: str, moment: datetime, expected: str) -> None:
    assert normalized_name(name, moment, set()) == expected


@pytest.mark.parametrize(("name", "moment", "taken", "expected"), FULL_TIME_COPY_NAMES)
def test_name_without_a_full_time_copy_marker_is_stable(name: str, moment: datetime, taken: set[str], expected: str) -> None:
    assert find_format_fixes([f"{moment:%Y/%m}/{expected}"]) == CandidateLists()


def test_full_time_copy_and_original_are_proposed_with_a_suffix() -> None:
    paths = ["2021/08/20210818_145545 1.jpg", "2021/08/20210818_145545.jpg"]
    lists = build_lists(paths, _lookup(dict.fromkeys(paths, datetime(2021, 8, 18, 14, 55, 50))))
    names = sorted(proposal.proposed_name for proposal in lists.rename_candidates)
    assert names == ["20210818-145550-1.jpg", "20210818-145550.jpg"]


# A day and full time saved again up to two minutes later, with a counter after it (Mi Note 10 Pro, 2020/09 to 2021/08)

SAVE_TIME_COUNTER_NAMES = [
    ("20200905_100800_01.jpg", datetime(2020, 9, 5, 10, 7, 34), set(), "20200905-100734.jpg"),
    ("20200924_103156_01.jpg", datetime(2020, 9, 24, 10, 31, 52), set(), "20200924-103152.jpg"),
    ("20210303_203519_01.jpg", datetime(2021, 3, 3, 20, 34, 16), set(), "20210303-203416.jpg"),
    ("20210821_161640_02.jpg", datetime(2021, 8, 21, 16, 16, 14), set(), "20210821-161614.jpg"),
    # Next to the original it takes the next free suffix.
    ("20210714_142154_01.jpg", datetime(2021, 7, 14, 14, 21, 50), {"20210714-142150.jpg"}, "20210714-142150-1.jpg"),
]
# A time that still repeats the capture time, is more than two minutes later or earlier, a counter of 10 or more, three
# digits or more text keep the stem as before.
NOT_SAVE_TIME_COUNTER_NAMES = [
    ("20200924_103156_01.jpg", datetime(2020, 9, 24, 10, 31, 54), "20200924-103154.01.jpg"),
    ("20200905_101000_01.jpg", datetime(2020, 9, 5, 10, 7, 34), "20200905-100734.20200905_101000_01.jpg"),
    ("20200905_100700_01.jpg", datetime(2020, 9, 5, 10, 7, 34), "20200905-100734.20200905_100700_01.jpg"),
    ("20200905_100800_10.jpg", datetime(2020, 9, 5, 10, 7, 34), "20200905-100734.20200905_100800_10.jpg"),
    ("20200905_100800_001.jpg", datetime(2020, 9, 5, 10, 7, 34), "20200905-100734.20200905_100800_001.jpg"),
    ("20200905_100800_01_x.jpg", datetime(2020, 9, 5, 10, 7, 34), "20200905-100734.20200905_100800_01_x.jpg"),
]


@pytest.mark.parametrize(("name", "moment", "taken", "expected"), SAVE_TIME_COUNTER_NAMES)
def test_save_time_with_a_counter_is_left_out(name: str, moment: datetime, taken: set[str], expected: str) -> None:
    assert normalized_name(name, moment, taken) == expected


@pytest.mark.parametrize(("name", "moment", "expected"), NOT_SAVE_TIME_COUNTER_NAMES)
def test_other_stems_keep_the_save_time_and_counter(name: str, moment: datetime, expected: str) -> None:
    assert normalized_name(name, moment, set()) == expected


@pytest.mark.parametrize(("name", "moment", "taken", "expected"), SAVE_TIME_COUNTER_NAMES)
def test_name_without_a_save_time_counter_is_stable(name: str, moment: datetime, taken: set[str], expected: str) -> None:
    assert find_format_fixes([f"{moment:%Y/%m}/{expected}"]) == CandidateLists()


# Android screenshots named by the time they were taken, saved with an EXIF time up to fifteen seconds later (2022/10 to
# 2024/11)

SCREENSHOT_NAMES = [
    ("Screenshot_20221017-213359_Maps.jpg", datetime(2022, 10, 17, 21, 33, 59), "20221017-213359.Screenshot_Maps.jpg"),
    ("Screenshot_20221019-090628_Maps.jpg", datetime(2022, 10, 19, 9, 6, 39), "20221019-090639.Screenshot_Maps.jpg"),
    ("Screenshot_20241018_081733_Zepp Life.jpg", datetime(2024, 10, 18, 8, 17, 34), "20241018-081734.Screenshot_Zepp_Life.jpg"),
    ("Screenshot_20230526_103437.jpg", datetime(2023, 5, 26, 10, 34, 37), "20230526-103437.Screenshot.jpg"),
    ("Screenshot_20221019-000758_Maps.jpg", datetime(2022, 10, 19, 0, 8, 13), "20221019-000813.Screenshot_Maps.jpg"),
    ("Screenshot_20221019-000758_Maps.jpg", datetime(2022, 10, 19, 0, 7, 55), "20221019-000755.Screenshot_Maps.jpg"),
]
# A time outside the window, a different day, digits right after the time or another word keep the stem as before.
NOT_SCREENSHOT_NAMES = [
    ("Screenshot_20221019-000758_Maps.jpg", datetime(2022, 10, 19, 0, 8, 14), "20221019-000814.Screenshot_20221019-000758_Maps.jpg"),
    ("Screenshot_20221019-000758_Maps.jpg", datetime(2022, 10, 19, 0, 7, 54), "20221019-000754.Screenshot_20221019-000758_Maps.jpg"),
    ("Screenshot_20221018-000758_Maps.jpg", datetime(2022, 10, 19, 0, 7, 58), "20221019-000758.Screenshot_20221018-000758_Maps.jpg"),
    ("Screenshot_20221019-0007581_Maps.jpg", datetime(2022, 10, 19, 0, 7, 58), "20221019-000758.Screenshot_20221019-0007581_Maps.jpg"),
    ("Screenshot_20221019-000758Maps.jpg", datetime(2022, 10, 19, 0, 7, 58), "20221019-000758.Screenshot_20221019-000758Maps.jpg"),
    ("Screen_20221019-000758_Maps.jpg", datetime(2022, 10, 19, 0, 7, 58), "20221019-000758.Screen_20221019-000758_Maps.jpg"),
]


@pytest.mark.parametrize(("name", "moment", "expected"), SCREENSHOT_NAMES)
def test_screenshot_time_is_left_out(name: str, moment: datetime, expected: str) -> None:
    assert normalized_name(name, moment, set()) == expected


@pytest.mark.parametrize(("name", "moment", "expected"), NOT_SCREENSHOT_NAMES)
def test_other_screenshot_names_keep_the_time(name: str, moment: datetime, expected: str) -> None:
    assert normalized_name(name, moment, set()) == expected


@pytest.mark.parametrize(("name", "moment", "expected"), SCREENSHOT_NAMES)
def test_name_without_a_screenshot_time_is_stable(name: str, moment: datetime, expected: str) -> None:
    assert find_format_fixes([f"{moment:%Y/%m}/{expected}"]) == CandidateLists()


def test_screenshot_next_to_another_at_the_same_time_takes_a_suffix() -> None:
    taken = {"20221017-213359.screenshot_maps.jpg"}
    assert normalized_name("Screenshot_20221017-213359_Maps.jpg", datetime(2022, 10, 17, 21, 33, 59), taken) == (
        "20221017-213359-1.Screenshot_Maps.jpg"
    )


# DJI Mimo app files named by the time they were saved, from ten seconds before the capture time to three seconds after it
# (2025/05 and 2025/06)

DJI_MIMO_NAMES = [
    ("dji_mimo_20250531_190116_0_1748714238879_photo.jpg", datetime(2025, 5, 31, 19, 1, 16), "20250531-190116.0_1748714238879_photo.jpg"),
    ("dji_mimo_20250622_131454_0_1750596595662_photo.jpg", datetime(2025, 6, 22, 13, 14, 53), "20250622-131453.0_1750596595662_photo.jpg"),
    ("dji_mimo_20250622_131454_0_1750596595662_photo.jpg", datetime(2025, 6, 22, 13, 14, 57), "20250622-131457.0_1750596595662_photo.jpg"),
    ("dji_mimo_20250622_131454_0_1750596595662_video.mp4", datetime(2025, 6, 22, 13, 14, 57), "20250622-131457.0_1750596595662_video.mp4"),
]
# A time outside the window, another day, digits after the time, no rest and another word keep the stem as before.
NOT_DJI_MIMO_NAMES = [
    ("dji_mimo_20250622_131454_0_1_photo.jpg", datetime(2025, 6, 22, 13, 15, 5), "20250622-131505.dji_mimo_20250622_131454_0_1_photo.jpg"),
    ("dji_mimo_20250622_131454_0_1_photo.jpg", datetime(2025, 6, 22, 13, 14, 50), "20250622-131450.dji_mimo_20250622_131454_0_1_photo.jpg"),
    ("dji_mimo_20250621_131454_0_1_photo.jpg", datetime(2025, 6, 22, 13, 14, 54), "20250622-131454.dji_mimo_20250621_131454_0_1_photo.jpg"),
    (
        "dji_mimo_20250622_1314541_0_1_photo.jpg",
        datetime(2025, 6, 22, 13, 14, 54),
        "20250622-131454.dji_mimo_20250622_1314541_0_1_photo.jpg",
    ),
    ("dji_mimo_20250622_131454_.jpg", datetime(2025, 6, 22, 13, 14, 54), "20250622-131454.dji_mimo_20250622_131454_.jpg"),
    (
        "dji_export_20250622_131454_1_editor.mp4",
        datetime(2025, 6, 22, 13, 14, 54),
        "20250622-131454.dji_export_20250622_131454_1_editor.mp4",
    ),
]


@pytest.mark.parametrize(("name", "moment", "expected"), DJI_MIMO_NAMES)
def test_dji_mimo_time_is_left_out(name: str, moment: datetime, expected: str) -> None:
    assert normalized_name(name, moment, set()) == expected


@pytest.mark.parametrize(("name", "moment", "expected"), NOT_DJI_MIMO_NAMES)
def test_other_dji_names_keep_the_time(name: str, moment: datetime, expected: str) -> None:
    assert normalized_name(name, moment, set()) == expected


@pytest.mark.parametrize(("name", "moment", "expected"), DJI_MIMO_NAMES)
def test_name_without_a_dji_mimo_time_is_stable(name: str, moment: datetime, expected: str) -> None:
    assert find_format_fixes([f"{moment:%Y/%m}/{expected}"]) == CandidateLists()


# DJI drone camera files named by the time recording started, from ten seconds before the capture time to three seconds after it
DJI_CAMERA_NAMES = [
    ("DJI_20260301143238_0001_D.MP4", datetime(2026, 3, 1, 14, 32, 39), "20260301-143239.0001_D.mp4"),
    ("DJI_20260301144447_0002_D.JPG", datetime(2026, 3, 1, 14, 44, 47), "20260301-144447.0002_D.jpg"),
    ("DJI_20260221161018_0001_D.MP4", datetime(2026, 2, 21, 16, 10, 20), "20260221-161020.0001_D.mp4"),
    ("DJI_20260301143238_0001_D.MP4", datetime(2026, 3, 1, 14, 32, 35), "20260301-143235.0001_D.mp4"),
]
# A time outside the window, another day, digits after the time, no rest and another prefix keep the stem as before.
NOT_DJI_CAMERA_NAMES = [
    ("DJI_20260301143238_0001_D.MP4", datetime(2026, 3, 1, 14, 33, 30), "20260301-143330.DJI_20260301143238_0001_D.mp4"),
    ("DJI_20260301143238_0001_D.MP4", datetime(2026, 3, 1, 14, 32, 20), "20260301-143220.DJI_20260301143238_0001_D.mp4"),
    ("DJI_20260228143238_0001_D.MP4", datetime(2026, 3, 1, 14, 32, 38), "20260301-143238.DJI_20260228143238_0001_D.mp4"),
    ("DJI_202603011432381_0001_D.MP4", datetime(2026, 3, 1, 14, 32, 38), "20260301-143238.DJI_202603011432381_0001_D.mp4"),
    ("DJI_20260301143238_.MP4", datetime(2026, 3, 1, 14, 32, 38), "20260301-143238.DJI_20260301143238_.mp4"),
    ("DJI_20260301143238.MP4", datetime(2026, 3, 1, 14, 32, 38), "20260301-143238.DJI_20260301143238.mp4"),
]


@pytest.mark.parametrize(("name", "moment", "expected"), DJI_CAMERA_NAMES)
def test_dji_camera_time_is_left_out(name: str, moment: datetime, expected: str) -> None:
    assert normalized_name(name, moment, set()) == expected


@pytest.mark.parametrize(("name", "moment", "expected"), NOT_DJI_CAMERA_NAMES)
def test_other_dji_camera_names_keep_the_time(name: str, moment: datetime, expected: str) -> None:
    assert normalized_name(name, moment, set()) == expected


@pytest.mark.parametrize(("name", "moment", "expected"), DJI_CAMERA_NAMES)
def test_name_without_a_dji_camera_time_is_stable(name: str, moment: datetime, expected: str) -> None:
    assert find_format_fixes([f"{moment:%Y/%m}/{expected}"]) == CandidateLists()


# iPhone voice recorder exports: the name holds the local start, QuickTime CreateDate (UTC) the end or a time up to a
# minute before the start (real files from 2018/09).
RECORDER_END = "QuickTime:CreateDate - QuickTime:Duration"
RECORDER_NEAR = "file name near QuickTime:CreateDate"


@pytest.mark.parametrize(
    ("name", "created", "duration", "start", "source"),
    [
        ("2018-09-08-120331.m4a", "2018:09:08 10:08:48", "317.0", datetime(2018, 9, 8, 12, 3, 31), RECORDER_END),
        ("2018-09-08-123047.m4a", "2018:09:08 10:32:39", "112.0", datetime(2018, 9, 8, 12, 30, 47), RECORDER_END),
        ("2018-09-09-105216.m4a", "2018:09:09 08:51:40", "72.0", datetime(2018, 9, 9, 10, 52, 16), RECORDER_NEAR),
        ("2018-09-09-194539.m4a", "2018:09:09 17:45:35", "9.98", datetime(2018, 9, 9, 19, 45, 39), RECORDER_NEAR),
        ("2018-09-15-113416.m4a", "2018:09:15 09:34:05", "297.0", datetime(2018, 9, 15, 11, 34, 16), RECORDER_NEAR),
        ("2018-09-18-092716.M4A", "2018:09:18 07:27:07", None, datetime(2018, 9, 18, 9, 27, 16), RECORDER_NEAR),
        # A call recorder that writes the day, a space and HH-mm-ss (real files from 2025/11).
        (
            "2025-11-30 22-03-40 (phone) Jan Kowalski (123 456 789) ↙.m4a",
            "2025:11:30 21:05:24",
            "103.392",
            datetime(2025, 11, 30, 22, 3, 40),
            RECORDER_END,
        ),
        (
            "2025-11-30 22-06-51 (phone) Jan Kowalski (123 456 789) ↙.m4a",
            "2025:11:30 21:08:10",
            "78.432",
            datetime(2025, 11, 30, 22, 6, 51),
            RECORDER_END,
        ),
        ("2025-11-30 22-06-51.m4a", "2025:11:30 21:06:30", "78.432", datetime(2025, 11, 30, 22, 6, 51), RECORDER_NEAR),
    ],
)
def test_voice_recording_takes_the_start_time_from_its_name(
    name: str, created: str, duration: str | None, start: datetime, source: str
) -> None:
    tags = {"QuickTime:CreateDate": created} | ({"QuickTime:Duration": duration} if duration else {})
    assert capture_date(tags, WARSAW, name=name) == CaptureDate(start, source)


@pytest.mark.parametrize(
    ("name", "created"),
    [
        # More than a minute before the start, or more than three seconds after it, and not the end either.
        ("2018-09-09-105216.m4a", "2018:09:09 08:51:15"),
        ("2018-09-09-105216.m4a", "2018:09:09 08:52:20"),
        # Not a recording, or not that form.
        ("2018-09-09-105216.mp4", "2018:09:09 08:51:40"),
        ("2018-09-31-105216.m4a", "2018:09:09 08:51:40"),
        ("rec 2018-09-09-105216.m4a", "2018:09:09 08:51:40"),
        ("2018-09-09 10-52-16.mp4", "2018:09:09 08:51:40"),
        ("2018-09-09 25-52-16.m4a", "2018:09:09 08:51:40"),
    ],
)
def test_voice_recording_keeps_its_quicktime_time_without_a_confirmed_start(name: str, created: str) -> None:
    date = capture_date({"QuickTime:CreateDate": created, "QuickTime:Duration": "72.0"}, WARSAW, name=name)
    assert date is not None
    assert date.source_tag == "QuickTime:CreateDate"


def test_voice_recording_gets_the_start_time_name_without_a_repeated_date() -> None:
    tags = {"QuickTime:CreateDate": "2018:09:08 10:08:48", "QuickTime:Duration": "317.0"}
    date = capture_date(tags, WARSAW, name="2018-09-08-120331.m4a")
    assert date is not None
    assert normalized_name("2018-09-08-120331.m4a", date.time, set()) == "20180908-120331.m4a"
    assert normalized_name("2018-09-08-120331.m4a", datetime(2018, 9, 8, 12, 8, 48), set()) == "20180908-120848.2018-09-08-120331.m4a"
