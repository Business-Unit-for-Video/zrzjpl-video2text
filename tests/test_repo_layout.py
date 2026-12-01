from pathlib import Path


def test_transcription_pipeline_layout() -> None:
    assert Path("scripts/transcribe_youtube_channel.py").is_file()
    assert Path("scripts/transcription_integrity.py").is_file()
    assert Path(".github/workflows/transcribe_youtube_channel.yml").is_file()


def test_default_channel_is_zrzjpl() -> None:
    workflow = Path(".github/workflows/transcribe_youtube_channel.yml").read_text(encoding="utf-8")
    assert "https://www.youtube.com/@zrzjpl" in workflow
    assert "政经鲁社长" in workflow
    assert "YOUTUBE_SOURCE_COOKIE_FILE_VIDEO2TEXT" in workflow
    assert "Cookie normalization status" in workflow
    assert 'force_retranscribe="${FORCE_RETRANSCRIBE}"' in workflow


def test_queue_completion_reports_skipped_failures(monkeypatch) -> None:
    import importlib.util
    import sys
    import time
    from types import ModuleType

    root = Path(__file__).resolve().parents[1]
    scripts = root / "scripts"
    monkeypatch.syspath_prepend(str(scripts))

    faster_whisper = ModuleType("faster_whisper")
    faster_whisper.WhisperModel = object
    monkeypatch.setitem(sys.modules, "faster_whisper", faster_whisper)

    spec = importlib.util.spec_from_file_location(
        "transcribe_youtube_channel_under_test",
        scripts / "transcribe_youtube_channel.py",
    )
    pipeline = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(pipeline)
    monkeypatch.setattr(pipeline, "is_item_completed", lambda item: item["id"] == "completed")

    status, note = pipeline.queue_completion_state(
        [{"id": "failed"}, {"id": "completed"}],
        done={"completed"},
        failed={"failed", "completed"},
    )

    assert status == "finished_with_errors"
    assert note == "1 failed item(s) remain; retry with force_retranscribe"
    assert pipeline.is_upcoming({"live_status": "is_upcoming"})
    assert pipeline.is_upcoming({"release_timestamp": time.time() + 60})
    assert not pipeline.is_upcoming({"release_timestamp": time.time() - 60})


def test_cookie_normalizer_converts_browser_json(tmp_path) -> None:
    from scripts.normalize_youtube_cookies import normalize

    cookie_file = tmp_path / "cookies.txt"
    cookie_file.write_text(
        '[{"domain":"youtube.com","name":"SID","value":"redacted",'
        '"path":"/","secure":true,"expirationDate":1700000000}]',
        encoding="utf-8",
    )

    assert normalize(cookie_file) == "converted-json:1"
    lines = cookie_file.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "# Netscape HTTP Cookie File"
    assert lines[2].startswith(".youtube.com\tTRUE\t/\tTRUE\t1700000000\tSID\t")


def test_cookie_normalizer_converts_request_header(tmp_path) -> None:
    from scripts.normalize_youtube_cookies import normalize

    cookie_file = tmp_path / "cookies.txt"
    cookie_file.write_text("Cookie: SID=redacted; SAPISID=also-redacted", encoding="utf-8")

    assert normalize(cookie_file) == "converted-header:2"
    assert "\tSID\tredacted" in cookie_file.read_text(encoding="utf-8")


def test_cookie_normalizer_converts_python_literal(tmp_path) -> None:
    from scripts.normalize_youtube_cookies import normalize

    cookie_file = tmp_path / "cookies.txt"
    cookie_file.write_text(
        "[{'domain': '.youtube.com', 'name': 'SID', 'value': 'redacted', 'path': '/'}]",
        encoding="utf-8",
    )

    assert normalize(cookie_file) == "converted-json:1"


def test_cookie_normalizer_accepts_standard_netscape_export(tmp_path) -> None:
    from scripts.normalize_youtube_cookies import normalize

    cookie_file = tmp_path / "cookies.txt"
    cookie_file.write_text(
        "# Netscape HTTP Cookie File\n"
        "# https://curl.haxx.se/rfc/cookie_spec.html\n"
        "# This is a generated file! Do not edit.\n"
        ".youtube.com\tTRUE\t/\tFALSE\t1822179525\tHSID\tredacted\n"
        ".youtube.com\tTRUE\t/\tTRUE\t1822179525\t__Secure-1PSID\talso-redacted\n",
        encoding="utf-8",
    )

    assert normalize(cookie_file) == "netscape"
    lines = cookie_file.read_text(encoding="utf-8").splitlines()
    assert lines[0] == "# Netscape HTTP Cookie File"
    assert len([line for line in lines if line and not line.startswith("#")]) == 2


def test_cookie_normalizer_unwraps_escaped_netscape_secret(tmp_path) -> None:
    from scripts.normalize_youtube_cookies import normalize

    cookie_file = tmp_path / "cookies.txt"
    cookie_file.write_text(
        r"# Netscape HTTP Cookie File\n.youtube.com\tTRUE\t/\tTRUE\t0\tSID\tredacted",
        encoding="utf-8",
    )

    assert normalize(cookie_file) == "netscape"
    assert "\tSID\tredacted" in cookie_file.read_text(encoding="utf-8")
