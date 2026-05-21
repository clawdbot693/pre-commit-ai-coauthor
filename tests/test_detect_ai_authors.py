"""Tests for ``detect_ai_authors``.

Covers all three modes (warn / block / strip), the "Anthony Real Human"
false-positive guard, word-boundary matching, the match scope (only
Co-Authored-By trailers), and the configurable allowlist.
"""
import detect_ai_authors as dai


def _write(tmp_path, text):
    """Write a commit message to a temp file and return its path."""
    path = tmp_path / "COMMIT_EDITMSG"
    path.write_text(text, encoding="utf-8")
    return path


AI_COMMIT = (
    "Add streaming parser\n"
    "\n"
    "Implements incremental parsing of the event stream.\n"
    "\n"
    "Co-authored-by: Claude <noreply@anthropic.com>\n"
)

HUMAN_COMMIT = (
    "Fix typo in onboarding docs\n"
    "\n"
    "Co-authored-by: Anthony Real Human <anthony@realhumans.example>\n"
)

MIXED_COMMIT = (
    "Refactor auth module\n"
    "\n"
    "Co-authored-by: Anthony Real Human <anthony@realhumans.example>\n"
    "Co-authored-by: Claude <noreply@anthropic.com>\n"
)


# --- warn mode ------------------------------------------------------------

def test_warn_mode_flags_ai_coauthor(tmp_path, capsys):
    msg = _write(tmp_path, AI_COMMIT)
    rc = dai.main(["--mode", "warn", str(msg)])
    err = capsys.readouterr().err
    assert rc == 0
    assert "found AI co-author" in err
    assert "anthropic.com" in err
    # warn must never modify the commit message
    assert msg.read_text(encoding="utf-8") == AI_COMMIT


def test_warn_is_the_default_mode(tmp_path, capsys):
    msg = _write(tmp_path, AI_COMMIT)
    rc = dai.main([str(msg)])  # no --mode flag
    assert rc == 0
    assert "found AI co-author" in capsys.readouterr().err


# --- block mode -----------------------------------------------------------

def test_block_mode_returns_nonzero(tmp_path, capsys):
    msg = _write(tmp_path, AI_COMMIT)
    rc = dai.main(["--mode", "block", str(msg)])
    err = capsys.readouterr().err
    assert rc != 0
    assert "blocked" in err
    assert msg.read_text(encoding="utf-8") == AI_COMMIT


# --- strip mode -----------------------------------------------------------

def test_strip_mode_removes_ai_trailer(tmp_path):
    msg = _write(tmp_path, AI_COMMIT)
    rc = dai.main(["--mode", "strip", str(msg)])
    result = msg.read_text(encoding="utf-8")
    assert rc == 0
    assert "anthropic.com" not in result
    assert "Co-authored-by" not in result
    # body content is preserved
    assert "Add streaming parser" in result
    assert "Implements incremental parsing" in result


def test_strip_keeps_human_coauthor(tmp_path):
    msg = _write(tmp_path, MIXED_COMMIT)
    rc = dai.main(["--mode", "strip", str(msg)])
    result = msg.read_text(encoding="utf-8")
    assert rc == 0
    # the human trailer is kept, only the AI trailer is removed
    assert "Anthony Real Human" in result
    assert "anthropic.com" not in result
    assert result.count("Co-authored-by") == 1


# --- false-positive guard -------------------------------------------------

def test_anthony_real_human_not_flagged_in_any_mode(tmp_path, capsys):
    for mode in ("warn", "block", "strip"):
        msg = _write(tmp_path, HUMAN_COMMIT)
        rc = dai.main(["--mode", mode, str(msg)])
        captured = capsys.readouterr()
        assert rc == 0, f"mode={mode}: a human co-author must not be flagged"
        assert captured.err == "", f"mode={mode}: must stay silent for a human"
        assert msg.read_text(encoding="utf-8") == HUMAN_COMMIT


def test_word_boundary_bot_does_not_match_robert_abbott(tmp_path, capsys):
    # "Abbott" contains the substring "bot"; the word-boundary guard keeps it
    # from matching the "bot" marker (the classic "Robert" false-positive).
    commit = "Update changelog\n\nCo-authored-by: Robert Abbott <robert@example.com>\n"
    msg = _write(tmp_path, commit)
    rc = dai.main(["--mode", "block", str(msg)])
    assert rc == 0
    assert capsys.readouterr().err == ""


def test_bracketed_bot_account_is_flagged(tmp_path, capsys):
    # A genuine bot account such as "dependabot[bot]" must still match "bot".
    commit = "Bump dependency\n\nCo-authored-by: dependabot[bot] <support@github.com>\n"
    msg = _write(tmp_path, commit)
    rc = dai.main(["--mode", "block", str(msg)])
    assert rc != 0
    assert "bot" in capsys.readouterr().err


# --- match scope: only Co-Authored-By -------------------------------------

def test_author_line_and_body_text_not_matched(tmp_path, capsys):
    # An "Author:" line and an AI marker in body text are out of scope.
    commit = (
        "Document the release process\n"
        "\n"
        "Author: Claude <noreply@anthropic.com>\n"
        "See anthropic.com for the changelog.\n"
    )
    msg = _write(tmp_path, commit)
    rc = dai.main(["--mode", "block", str(msg)])
    assert rc == 0
    assert capsys.readouterr().err == ""


# --- configurable allowlist -----------------------------------------------

GEMINI_COMMIT = (
    "Tune ranking weights\n"
    "\n"
    "Co-authored-by: Gemini <gemini@google.example>\n"
)


def test_custom_allowlist_matches_new_marker(tmp_path, capsys):
    msg = _write(tmp_path, GEMINI_COMMIT)
    # the default allowlist does NOT include "gemini"
    rc_default = dai.main(["--mode", "block", str(msg)])
    assert rc_default == 0
    assert capsys.readouterr().err == ""
    # a custom allowlist DOES
    rc_custom = dai.main(
        ["--mode", "block", "--allowlist", "gemini,bard", str(msg)]
    )
    assert rc_custom != 0
    assert "gemini" in capsys.readouterr().err.lower()


def test_custom_allowlist_can_exclude_defaults(tmp_path, capsys):
    # Restricting the allowlist to just openai.com means a Claude/anthropic
    # trailer is no longer flagged -- proving the allowlist is honored.
    msg = _write(tmp_path, AI_COMMIT)
    rc = dai.main(["--mode", "block", "--allowlist", "openai.com", str(msg)])
    assert rc == 0
    assert capsys.readouterr().err == ""


def test_default_allowlist_flags_known_ai_markers(tmp_path, capsys):
    for trailer in (
        "Co-authored-by: Claude <noreply@anthropic.com>",
        "Co-authored-by: Copilot <copilot@users.noreply.github.com>",
        "Co-authored-by: Some Helper <helper@openai.com>",
    ):
        msg = _write(tmp_path, f"Subject line\n\n{trailer}\n")
        rc = dai.main(["--mode", "block", str(msg)])
        assert rc != 0, f"expected {trailer!r} to be flagged"
        capsys.readouterr()


# --- misc -----------------------------------------------------------------

def test_no_trailer_is_silent_and_passes(tmp_path, capsys):
    msg = _write(tmp_path, "Plain commit with no co-authors\n")
    for mode in ("warn", "block", "strip"):
        rc = dai.main(["--mode", mode, str(msg)])
        assert rc == 0
        assert capsys.readouterr().err == ""


def test_trailer_key_and_marker_are_case_insensitive(tmp_path, capsys):
    commit = "Subject\n\nCO-AUTHORED-BY: CLAUDE <NOREPLY@ANTHROPIC.COM>\n"
    msg = _write(tmp_path, commit)
    rc = dai.main(["--mode", "block", str(msg)])
    assert rc != 0
    capsys.readouterr()
