"""The G9 grade and schedule rules. Pure, no database."""

from datetime import date, timedelta

import pytest

from premove.sessions.retests import (
    EXPECTED_MOVE_MS,
    MAX_DAYS,
    Card,
    card_names,
    expected_ms,
    grade,
    motif_of,
    new_card,
    next_card,
    seed_keys,
)
from premove_chess.fsrs import AGAIN, EASY, GOOD, HARD, first_state, review
from premove_chess.similarity import Keys

DAY = date(2026, 12, 17)


class TestExpectedMs:
    def test_counts_only_the_solver_moves(self) -> None:
        assert expected_ms(("e2e4",)) == EXPECTED_MOVE_MS
        assert expected_ms(("e2e4", "e7e5", "g1f3")) == 2 * EXPECTED_MOVE_MS
        assert expected_ms(("e2e4", "e7e5", "g1f3", "b8c6")) == 2 * EXPECTED_MOVE_MS

    def test_is_one_move_for_an_empty_line(self) -> None:
        assert expected_ms(()) == EXPECTED_MOVE_MS


class TestGrade:
    line = ("e2e4", "e7e5", "g1f3")  # Two solver moves: 10 s expected.

    def test_a_miss_is_again_however_fast(self) -> None:
        assert grade(False, 0, self.line) == AGAIN

    def test_within_the_expected_time_is_easy(self) -> None:
        assert grade(True, 10_000, self.line) == EASY

    def test_within_three_times_is_good(self) -> None:
        assert grade(True, 10_001, self.line) == GOOD
        assert grade(True, 30_000, self.line) == GOOD

    def test_slower_is_hard(self) -> None:
        assert grade(True, 30_001, self.line) == HARD

    def test_a_partial_score_is_hard_however_fast(self) -> None:
        assert grade(True, 0, self.line, score=0.5) == HARD
        assert grade(True, 0, self.line, score=0.99) == HARD

    def test_full_credit_keeps_the_time_bands(self) -> None:
        assert grade(True, 10_000, self.line, score=1.0) == EASY
        assert grade(True, 10_001, self.line, score=None) == GOOD


class TestNewCard:
    def test_starts_from_a_lapse_and_returns_next_day(self) -> None:
        card = new_card(DAY)
        assert (card.stability, card.difficulty) == first_state(AGAIN)
        assert (card.reviews, card.lapses) == (0, 0)
        assert card.reviewed_on == DAY
        assert card.due_on == DAY + timedelta(days=1)


class TestNextCard:
    card = Card(stability=6.0, difficulty=5.0, reviews=2, lapses=0, reviewed_on=DAY, due_on=DAY)

    def test_a_pass_follows_fsrs_with_whole_days(self) -> None:
        later = DAY + timedelta(days=6)
        after = next_card(self.card, GOOD, later)
        s, d = review(6.0, 5.0, 6.0, GOOD)
        assert (after.stability, after.difficulty) == pytest.approx((s, d))
        assert (after.reviews, after.lapses) == (3, 0)
        assert after.reviewed_on == later
        assert after.due_on == later + timedelta(days=round(s))

    def test_a_lapse_counts_and_comes_back_sooner(self) -> None:
        later = DAY + timedelta(days=6)
        passed = next_card(self.card, GOOD, later)
        lapsed = next_card(self.card, AGAIN, later)
        assert (lapsed.reviews, lapsed.lapses) == (3, 1)
        assert lapsed.due_on < passed.due_on

    def test_a_same_day_review_uses_zero_days(self) -> None:
        after = next_card(self.card, GOOD, DAY)
        assert after.stability == pytest.approx(review(6.0, 5.0, 0.0, GOOD)[0])
        assert after.due_on > DAY

    def test_the_due_day_is_capped(self) -> None:
        strong = Card(400.0, 1.0, 9, 0, DAY, DAY)
        after = next_card(strong, EASY, DAY + timedelta(days=400))
        assert after.due_on == after.reviewed_on + timedelta(days=MAX_DAYS)


BACK_RANK = "6k1/5ppp/8/8/8/8/8/R5K1 w - -"
"""Detector themes: backRankMate and mateIn1. Rook and king against a king and pawns."""
MIDDLEGAME = "r1bqk2r/pppp1ppp/2n2n2/2b1p3/2B1P3/2N2N2/PPPP1PPP/R1BQK2R w KQkq -"


class TestSeedKeys:
    def test_narrow_to_the_card_theme(self) -> None:
        keys = seed_keys("mateIn1", BACK_RANK, ("a1a8",), ply=1, stored=None)

        assert keys is not None
        assert keys.themes == ("mateIn1",)
        assert keys.phase == "endgame"

    def test_an_own_game_seed_reads_the_move_number_from_its_ply(self) -> None:
        early = seed_keys("fork", MIDDLEGAME, ("e1g1",), ply=9, stored=None)
        late = seed_keys("fork", MIDDLEGAME, ("e1g1",), ply=41, stored=None)

        assert early is not None and early.phase == "opening"
        assert late is not None and late.phase == "middlegame"

    def test_a_puzzle_seed_uses_its_stored_keys(self) -> None:
        stored = Keys(("backRankMate", "mateIn1"), ("iqp:own",), "RvM", "middlegame")

        keys = seed_keys("mateIn1", BACK_RANK, ("a1a8",), ply=None, stored=stored)

        assert keys == Keys(("mateIn1",), ("iqp:own",), "RvM", "middlegame")

    def test_an_illegal_line_has_no_keys(self) -> None:
        assert seed_keys("fork", BACK_RANK, ("e2e4",), ply=1, stored=None) is None

    def test_a_motif_card_drops_the_themes(self) -> None:
        keys = seed_keys("motif:sacrifice", BACK_RANK, ("a1a8",), ply=1, stored=None)

        assert keys is not None
        assert keys.themes == ()


class TestCardNames:
    def test_a_puzzle_with_no_detector_theme_opens_its_motifs(self) -> None:
        names, opens = card_names((), ("sacrifice", "quietMove", "short", "endgame"))

        assert names == opens == {"motif:sacrifice", "motif:quietMove"}

    def test_a_detector_theme_reviews_motifs_but_opens_none(self) -> None:
        names, opens = card_names(("fork",), ("fork", "sacrifice"))

        assert names == {"fork", "motif:fork", "motif:sacrifice"}
        assert opens == {"fork"}

    def test_no_theme_and_no_motif_has_no_card(self) -> None:
        assert card_names((), ("short", "endgame")) == (frozenset(), frozenset())

    def test_motif_of_reads_the_prefix(self) -> None:
        assert motif_of("motif:fork") == "fork"
        assert motif_of("fork") is None
