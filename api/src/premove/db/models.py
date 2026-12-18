"""SQLAlchemy models for schema v1. Reference: `docs/reference/schema-v1.md`."""

from datetime import date, datetime, time
from typing import Any, ClassVar
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    MetaData,
    SmallInteger,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

# Fixed constraint names, so tests and later migrations can refer to them.
NAMING_CONVENTION = {
    "pk": "pk_%(table_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "ix": "ix_%(column_0_label)s",
}

UCI_MOVE = "[a-h][1-8][a-h][1-8][qrbn]?"
# Exactly one score: centipawns, or moves to mate.
ONE_SCORE = "(eval_cp IS NULL) <> (mate IS NULL)"
SNAKE_CASE = "[a-z][a-z0-9_]*"


class Base(DeclarativeBase):
    """Base of every model. Sets constraint names and column types."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)
    type_annotation_map: ClassVar[dict[Any, Any]] = {str: Text, datetime: DateTime(timezone=True)}


def uuidv7_pk() -> Mapped[UUID]:
    """Return a `uuidv7()` primary key column.

    `uuidv7()` is built into Postgres 18. IDs are time-ordered and not guessable.
    """
    return mapped_column(primary_key=True, server_default=text("uuidv7()"))


def created_at() -> Mapped[datetime]:
    """Return a column that Postgres sets to the insert time."""
    return mapped_column(server_default=func.now())


class User(Base):
    """A person with an account."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint("email = lower(email)", name="email_lowercase"),
        CheckConstraint("elo_attempts >= 0", name="elo_attempts_not_negative"),
    )

    id: Mapped[UUID] = uuidv7_pk()
    # Google's email for a Google sign-in. NULL when another user already holds it.
    email: Mapped[str | None] = mapped_column(unique=True)
    # Google's stable account id ("sub"). Set only for Google sign-in. Sign-in matches on it,
    # never on email.
    google_sub: Mapped[str | None] = mapped_column(unique=True)
    display_name: Mapped[str | None]
    # Canonical IANA zone such as Asia/Kolkata. The API maps aliases to it.
    timezone: Mapped[str] = mapped_column(server_default="Etc/UTC")
    # First time the user ticked "I am 18 or older" at sign-in. Never moved later.
    age_confirmed_at: Mapped[datetime | None]
    # Row G8: the user's rating is the game-rating prior plus this offset, in Elo points.
    elo_offset: Mapped[float] = mapped_column(server_default=text("0"))
    # Row G8: rated attempts behind the offset. The Elo step shrinks with it.
    elo_attempts: Mapped[int] = mapped_column(server_default=text("0"))
    created_at: Mapped[datetime] = created_at()


class AuthToken(Base):
    """A magic sign-in link.

    No FK to users: the email may not have an account yet.
    """

    __tablename__ = "auth_tokens"
    __table_args__ = (
        CheckConstraint("octet_length(token_hash) = 32", name="token_hash_sha256"),
        CheckConstraint("purpose IN ('sign_in')", name="purpose_known"),
        CheckConstraint("expires_at > created_at", name="expires_after_created"),
        CheckConstraint("email = lower(email)", name="email_lowercase"),
    )

    id: Mapped[UUID] = uuidv7_pk()
    email: Mapped[str]
    # SHA-256 of the token. The raw token is never stored.
    token_hash: Mapped[bytes] = mapped_column(unique=True)
    purpose: Mapped[str]
    expires_at: Mapped[datetime]
    used_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created_at()


class AuthSession(Base):
    """A signed-in browser. The cookie holds the raw token.

    Named to avoid a clash with `sessions`, the training sessions table.
    """

    __tablename__ = "auth_sessions"
    __table_args__ = (
        CheckConstraint("octet_length(token_hash) = 32", name="token_hash_sha256"),
        CheckConstraint("expires_at > created_at", name="expires_after_created"),
    )

    id: Mapped[UUID] = uuidv7_pk()
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # SHA-256 of the token. The raw token is never stored.
    token_hash: Mapped[bytes] = mapped_column(unique=True)
    # Pushed forward on use, at most once a day.
    expires_at: Mapped[datetime]
    created_at: Mapped[datetime] = created_at()


class GuestUpload(Base):
    """What a guest made before sign-in: the report and the first session's attempts.

    Stored once per `client_id`, the id the browser made. `sessions.guest.convert_guest_uploads`
    turns the attempts into one completed session with `items` and `attempts` rows, once the
    games they came from are stored. `attempts` stays as the raw record.
    """

    __tablename__ = "guest_uploads"
    __table_args__ = (
        UniqueConstraint("user_id", "client_id"),
        CheckConstraint("jsonb_typeof(report) = 'object'", name="report_object"),
        CheckConstraint("jsonb_typeof(attempts) = 'array'", name="attempts_array"),
    )

    id: Mapped[UUID] = uuidv7_pk()
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    client_id: Mapped[UUID]
    report: Mapped[dict[str, Any]] = mapped_column(JSONB)
    attempts: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, server_default=text("'[]'"))
    created_at: Mapped[datetime] = created_at()


class LinkedAccount(Base):
    """A user's account on a provider: Lichess, or a Chess.com username.

    For Chess.com, `provider_user_id` is the lowercased username.
    """

    __tablename__ = "linked_accounts"
    __table_args__ = (
        # One link per site per user.
        UniqueConstraint("user_id", "provider"),
        CheckConstraint("provider IN ('lichess', 'chesscom')", name="provider_known"),
        # A Lichess account signs in, so it belongs to one user. A Chess.com name has no
        # proof, so two users may link the same name.
        Index(
            "uq_linked_accounts_lichess_user",
            "provider",
            "provider_user_id",
            unique=True,
            postgresql_where=text("provider = 'lichess'"),
        ),
    )

    id: Mapped[UUID] = uuidv7_pk()
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str]
    provider_user_id: Mapped[str]
    username: Mapped[str]
    # Drives the incremental `since` import.
    last_synced_at: Mapped[datetime | None]
    created_at: Mapped[datetime] = created_at()


class Game(Base):
    """One game of one linked account.

    Two of our users who play each other each get a row.
    """

    __tablename__ = "games"
    __table_args__ = (
        UniqueConstraint("linked_account_id", "provider_game_id"),
        CheckConstraint(
            "speed IN ('ultra_bullet', 'bullet', 'blitz', 'rapid', 'classical', 'correspondence')",
            name="speed_known",
        ),
        CheckConstraint("color IN ('white', 'black')", name="color_known"),
        CheckConstraint("result IN ('win', 'loss', 'draw')", name="result_known"),
        CheckConstraint(
            "(analyzed_at IS NULL) = (engine_sha256 IS NULL)", name="analysis_complete"
        ),
        # Same range as `importer.sync`, which reads other values as missing.
        CheckConstraint("rating BETWEEN 0 AND 4000", name="rating_range"),
        # Answers "which games still need analysis", newest first.
        Index(
            "ix_games_pending",
            "linked_account_id",
            text("played_at DESC"),
            postgresql_where=text("analyzed_at IS NULL"),
        ),
        # Serves the stale check in `sessions.today`: analyzed since the session build.
        Index(
            "ix_games_analyzed",
            "linked_account_id",
            "analyzed_at",
            postgresql_where=text("analyzed_at IS NOT NULL"),
        ),
    )

    id: Mapped[UUID] = uuidv7_pk()
    linked_account_id: Mapped[UUID] = mapped_column(
        ForeignKey("linked_accounts.id", ondelete="CASCADE")
    )
    provider_game_id: Mapped[str]
    played_at: Mapped[datetime]
    speed: Mapped[str]
    # color and result are from the account owner's view.
    color: Mapped[str]
    result: Mapped[str]
    # The owner's rating at game time, from the export. All speeds. None when missing.
    rating: Mapped[int | None] = mapped_column(SmallInteger)
    # Store key of the raw export line (`game_exports` now, R2 at deploy).
    # Built from provider and game id, so a shared game is stored once.
    game_key: Mapped[str]
    # Set once, when the browser's analysis upload is stored. The hash names the engine build,
    # so a later engine upgrade can find old rows.
    analyzed_at: Mapped[datetime | None]
    engine_sha256: Mapped[str | None]
    created_at: Mapped[datetime] = created_at()


class GameExport(Base):
    """The raw Lichess export line of one game, as JSON text.

    `importer.store.PostgresGameStore` reads and writes it. R2 replaces this table at deploy.
    """

    __tablename__ = "game_exports"

    key: Mapped[str] = mapped_column(primary_key=True)
    body: Mapped[str]
    created_at: Mapped[datetime] = created_at()


class MoveAnalysis(Base):
    """Engine analysis of one move in a game.

    Evals are from White's view, after the played move. A mating move stores mate = 0.
    """

    __tablename__ = "move_analysis"
    __table_args__ = (
        CheckConstraint("ply >= 1", name="ply_positive"),
        CheckConstraint(ONE_SCORE, name="one_score"),
        CheckConstraint(f"move_uci ~ '^{UCI_MOVE}$'", name="move_uci_format"),
        CheckConstraint(f"best_move_uci ~ '^{UCI_MOVE}$'", name="best_move_uci_format"),
        CheckConstraint(
            "classification IN ('good', 'inaccuracy', 'mistake', 'blunder')",
            name="classification_known",
        ),
        CheckConstraint("clock_ms >= 0", name="clock_not_negative"),
        CheckConstraint("think_ms >= 0", name="think_not_negative"),
        CheckConstraint("jsonb_typeof(lines) = 'array'", name="lines_array"),
    )

    game_id: Mapped[UUID] = mapped_column(
        ForeignKey("games.id", ondelete="CASCADE"), primary_key=True
    )
    ply: Mapped[int] = mapped_column(primary_key=True)
    # Position before the move. best_move_uci is the engine's best move here.
    epd: Mapped[str]
    move_uci: Mapped[str]
    best_move_uci: Mapped[str]
    eval_cp: Mapped[int | None]
    mate: Mapped[int | None]
    clock_ms: Mapped[int | None]
    think_ms: Mapped[int | None]
    classification: Mapped[str]
    tags: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    # The engine lines before the move, as uploaded: eval and PV in UCI (ADR 0014).
    lines: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = created_at()


class EvalCache(Base):
    """Cached eval of a position, by EPD and depth.

    The eval is of `epd` itself, from White's view. Same key as the Lichess eval DB.
    """

    __tablename__ = "eval_cache"
    __table_args__ = (
        CheckConstraint("depth >= 1", name="depth_positive"),
        CheckConstraint(ONE_SCORE, name="one_score"),
        CheckConstraint(f"best_move_uci ~ '^{UCI_MOVE}$'", name="best_move_uci_format"),
        CheckConstraint("source IN ('lichess', 'stockfish')", name="source_known"),
    )

    epd: Mapped[str] = mapped_column(primary_key=True)
    depth: Mapped[int]
    eval_cp: Mapped[int | None]
    mate: Mapped[int | None]
    best_move_uci: Mapped[str]
    source: Mapped[str]
    created_at: Mapped[datetime] = created_at()


class Item(Base):
    """A position to solve, from the user's games or the Lichess puzzle DB.

    Rows are shared: one row per puzzle, and one per own-game move and kind. Per-user
    history lives in `sessions` and `attempts`, so queries filter those by user.
    """

    __tablename__ = "items"
    __table_args__ = (
        CheckConstraint("source IN ('user_game', 'lichess_puzzle')", name="source_known"),
        CheckConstraint(
            "(source = 'user_game') = (origin_game_id IS NOT NULL)", name="origin_matches_source"
        ),
        CheckConstraint(
            "(source = 'user_game') = (origin_ply IS NOT NULL)", name="origin_ply_matches_source"
        ),
        CheckConstraint(
            "(source = 'lichess_puzzle') = (puzzle_id IS NOT NULL)",
            name="puzzle_id_matches_source",
        ),
        CheckConstraint(
            "(source = 'lichess_puzzle') = (rating IS NOT NULL)", name="rating_matches_source"
        ),
        # The close item's `review` kind is never stored: it reuses an existing row.
        CheckConstraint(
            "kind IN ('better_move', 'which_blunder', 'anything_here', 'conversion', 'puzzle')",
            name="kind_known",
        ),
        CheckConstraint(
            "(kind = 'puzzle') = (source = 'lichess_puzzle')", name="kind_matches_source"
        ),
        # One or more UCI moves. An empty array joins to '' and fails.
        CheckConstraint(
            f"array_to_string(solution_uci, ' ') ~ '^{UCI_MOVE}( {UCI_MOVE})*$'",
            name="solution_uci_line",
        ),
        # Row G8: an item has an Elo rating exactly when a rated attempt moved it.
        CheckConstraint("(elo IS NULL) = (elo_attempts = 0)", name="elo_matches_attempts"),
        CheckConstraint("elo_attempts >= 0", name="elo_attempts_not_negative"),
        # Two sessions that offer the same move share one row, so its attempts add up.
        Index(
            "ix_items_user_game_move",
            "origin_game_id",
            "origin_ply",
            "kind",
            unique=True,
            postgresql_where=text("source = 'user_game'"),
        ),
    )

    id: Mapped[UUID] = uuidv7_pk()
    source: Mapped[str]
    # The question the item asks. Same names as the planner's kinds.
    kind: Mapped[str]
    epd: Mapped[str]
    solution_uci: Mapped[list[str]] = mapped_column(ARRAY(Text))
    themes: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    origin_game_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("games.id", ondelete="CASCADE"), index=True
    )
    # The ply of the move in `move_analysis`, for own-game items.
    origin_ply: Mapped[int | None] = mapped_column(SmallInteger)
    # No cascade: a puzzle reload must not delete items that attempts point to.
    puzzle_id: Mapped[str | None] = mapped_column(
        ForeignKey("lichess_puzzles.puzzle_id"), unique=True
    )
    # The puzzle rating. The rating estimate reads it from attempts. Row G8's item prior.
    rating: Mapped[int | None] = mapped_column(SmallInteger)
    # Row G8: the item's Elo rating after rated attempts. NULL means the prior still holds.
    elo: Mapped[float | None]
    # Row G8: rated attempts behind `elo`. The Elo step shrinks with it.
    elo_attempts: Mapped[int] = mapped_column(server_default=text("0"))
    created_at: Mapped[datetime] = created_at()


class LichessPuzzle(Base):
    """A puzzle from the Lichess puzzle DB, loaded by `premove.puzzles.load`.

    Raw Lichess form: `fen` is the position before the opponent's move, and the first
    move in `moves` is that move. The planner turns a puzzle into an `items` row.
    """

    __tablename__ = "lichess_puzzles"
    __table_args__ = (
        # The opponent's move and at least one reply.
        CheckConstraint(
            f"array_to_string(moves, ' ') ~ '^{UCI_MOVE}( {UCI_MOVE})+$'", name="moves_line"
        ),
        Index("ix_lichess_puzzles_themes", "themes", postgresql_using="gin"),
    )

    puzzle_id: Mapped[str] = mapped_column(primary_key=True)
    fen: Mapped[str]
    moves: Mapped[list[str]] = mapped_column(ARRAY(Text))
    rating: Mapped[int] = mapped_column(index=True)
    rating_deviation: Mapped[int]
    popularity: Mapped[int]
    nb_plays: Mapped[int]
    themes: Mapped[list[str]] = mapped_column(ARRAY(Text))


class PuzzleKeys(Base):
    """Similarity keys of one catalog puzzle (G7), from `premove_chess.similarity`.

    `premove.puzzles.keys` fills the table after a catalog load. Sibling retrieval reads it.
    """

    __tablename__ = "puzzle_keys"
    __table_args__ = (
        CheckConstraint("material ~ '^Q*R*M*vQ*R*M*$'", name="material_shape"),
        CheckConstraint("phase IN ('opening', 'middlegame', 'endgame')", name="phase_known"),
        CheckConstraint("version >= 1", name="version_positive"),
        Index("ix_puzzle_keys_themes", "themes", postgresql_using="gin"),
        Index("ix_puzzle_keys_material_phase", "material", "phase"),
    )

    puzzle_id: Mapped[str] = mapped_column(
        ForeignKey("lichess_puzzles.puzzle_id", ondelete="CASCADE"), primary_key=True
    )
    # Detector themes, sorted. Lichess labels never set them.
    themes: Mapped[list[str]] = mapped_column(ARRAY(Text))
    # "<kind>:own" or "<kind>:enemy", from the solver's side.
    structures: Mapped[list[str]] = mapped_column(ARRAY(Text))
    material: Mapped[str]
    phase: Mapped[str]
    # `KEYS_VERSION` of the rules that wrote the row. The backfill recomputes older rows.
    version: Mapped[int] = mapped_column(SmallInteger)


class Plan(Base):
    """The weekly hidden plan. `week_start` is a Monday in the user's timezone."""

    __tablename__ = "plans"
    __table_args__ = (
        UniqueConstraint("user_id", "week_start"),
        CheckConstraint("extract(isodow FROM week_start) = 1", name="week_start_monday"),
    )

    id: Mapped[UUID] = uuidv7_pk()
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    week_start: Mapped[date]
    focus_skills: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=text("'{}'"))
    focus_cue: Mapped[str | None]
    created_at: Mapped[datetime] = created_at()


class TrainingSettings(Base):
    """The user's setup choices: cue time, session length and weekly target.

    One row per user. The timezone lives on `users`. `plans` is the weekly hidden
    plan, so these values need their own row.
    """

    __tablename__ = "training_settings"
    __table_args__ = (
        CheckConstraint("session_minutes IN (5, 10)", name="session_minutes_known"),
        # The UI offers 3, 4 and 5. The wider range avoids a migration if that changes.
        CheckConstraint("weekly_target BETWEEN 1 AND 7", name="weekly_target_range"),
    )

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    # Local time in `users.timezone`. The reminder push goes out at this time.
    cue_time: Mapped[time]
    session_minutes: Mapped[int] = mapped_column(SmallInteger)
    weekly_target: Mapped[int] = mapped_column(SmallInteger)
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())


class TrainingSession(Base):
    """One training session: daily, a converted guest session, or a card session (design row D10).

    Named to avoid a clash with SQLAlchemy's `Session`. A daily row has neither
    `guest_upload_id` nor `concept_key`.
    """

    __tablename__ = "sessions"
    __table_args__ = (
        # One daily row per day. A guest row and one row per card may share its day. Also
        # serves the history range.
        UniqueConstraint(
            "user_id",
            "scheduled_for",
            "guest_upload_id",
            "concept_key",
            postgresql_nulls_not_distinct=True,
        ),
        CheckConstraint("guest_upload_id IS NULL OR concept_key IS NULL", name="one_kind"),
        # Target of the attempts FK, so an attempt's user matches its session's user.
        UniqueConstraint("id", "user_id"),
        CheckConstraint(
            "status IN ('scheduled', 'started', 'completed', 'missed')", name="status_known"
        ),
        CheckConstraint(
            "(status = 'completed') = (completed_at IS NOT NULL)",
            name="completed_at_matches_status",
        ),
        CheckConstraint("cardinality(item_ids) >= 1", name="item_ids_not_empty"),
        CheckConstraint(
            "cardinality(item_roles) = cardinality(item_ids)", name="item_roles_match_items"
        ),
        CheckConstraint(
            "item_roles <@ ARRAY['warm_up', 'core', 'stretch', 'close']", name="item_roles_known"
        ),
    )

    id: Mapped[UUID] = uuidv7_pk()
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # NULL before the first weekly plan exists. Replacing a plan keeps its sessions.
    plan_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("plans.id", ondelete="SET NULL"), index=True
    )
    # The user's local date.
    scheduled_for: Mapped[date]
    status: Mapped[str]
    # Ordered item list. Postgres cannot put a FK on array elements.
    item_ids: Mapped[list[UUID]] = mapped_column(ARRAY(Uuid))
    # The role of each item, in the same order: warm_up, core, stretch or close.
    item_roles: Mapped[list[str]] = mapped_column(ARRAY(Text))
    completed_at: Mapped[datetime | None]
    # Set on the session made from a guest upload. NULL on daily sessions, which today reads.
    guest_upload_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("guest_uploads.id", ondelete="CASCADE"), unique=True
    )
    # Set on a card session, an extra session of one card's idea. No FK: a deleted card must
    # not turn the row into a daily one.
    concept_key: Mapped[str | None]
    created_at: Mapped[datetime] = created_at()


class Attempt(Base):
    """The result of one item in a training session, saved when the item ends."""

    __tablename__ = "attempts"
    __table_args__ = (
        ForeignKeyConstraint(
            ["session_id", "user_id"], ["sessions.id", "sessions.user_id"], ondelete="CASCADE"
        ),
        # The hint ladder has three steps.
        CheckConstraint("hints_used BETWEEN 0 AND 3", name="hints_used_range"),
        CheckConstraint("time_ms >= 0", name="time_not_negative"),
        # A skip is never a solve.
        CheckConstraint("NOT (skipped AND correct)", name="skipped_not_correct"),
        # Design row D20: how sure the first try was. NULL outside the sure arm.
        CheckConstraint("confidence IN ('sure', 'guess')", name="confidence_known"),
        # Row G4: the why check arm, set when the browser built a check. NULL otherwise.
        CheckConstraint("why_arm IN ('on', 'off')", name="why_arm_known"),
        # The pick is stored exactly when the arm is on.
        CheckConstraint(
            "(why_right IS NULL) = (why_arm IS DISTINCT FROM 'on')", name="why_right_on_arm"
        ),
        # c9 PR A: the graded score is a share of a solve.
        CheckConstraint("score BETWEEN 0 AND 1", name="score_range"),
        CheckConstraint("score IS NULL OR score = 0 OR correct", name="score_needs_correct"),
        # One row per item per session. A retry of the same save inserts nothing.
        UniqueConstraint("session_id", "item_id"),
    )

    id: Mapped[UUID] = uuidv7_pk()
    # Copied from the session so ML queries skip a join. The composite FK keeps it in sync.
    user_id: Mapped[UUID] = mapped_column(index=True)
    session_id: Mapped[UUID] = mapped_column(index=True)
    item_id: Mapped[UUID] = mapped_column(ForeignKey("items.id", ondelete="CASCADE"), index=True)
    correct: Mapped[bool]
    # The hint ladder step reached: 0 none, 1 coach question, 2 marked squares, 3 the move.
    hints_used: Mapped[int]
    time_ms: Mapped[int]
    # The user chose to skip the item. A skip is left out of the rating estimate.
    skipped: Mapped[bool] = mapped_column(server_default=text("false"))
    # `sure` or `guess` in the D20 sure arm inside its trial, else NULL. The return rule reads it.
    confidence: Mapped[str | None]
    # Row G4: `on` or `off` when the browser built a why check, else NULL.
    why_arm: Mapped[str | None]
    # Row G4: whether the on-arm pick named the true reason. NULL in the off arm.
    why_right: Mapped[bool | None]
    # c9 PR A: the graded score of an own-game solve, with the flag on. NULL otherwise.
    score: Mapped[float | None]
    created_at: Mapped[datetime] = created_at()


class Concept(Base):
    """A verified concept card in the library. Migrations seed and edit every row.

    Tactics cards carry a Lichess puzzle as their example, in raw Lichess form: `example_fen`
    is the position before the opponent's move, and `example_uci` starts with that move.
    """

    __tablename__ = "concepts"
    __table_args__ = (
        CheckConstraint(
            "category IN ('tactics', 'middlegame', 'endgame', 'practical')",
            name="category_known",
        ),
    )

    key: Mapped[str] = mapped_column(primary_key=True)
    category: Mapped[str]
    title: Mapped[str]
    # A general definition of 1 to 2 sentences. It names no square, move or eval.
    summary: Mapped[str]
    example_fen: Mapped[str | None]
    example_uci: Mapped[list[str] | None] = mapped_column(ARRAY(Text))
    # Where the example comes from, such as `lichess-puzzle:<id>`, or `principle`.
    source: Mapped[str]
    created_at: Mapped[datetime] = created_at()


class UserConcept(Base):
    """A concept card a user has met in a played attempt. One row per user and card.

    The rule columns hold the user's own one-line rule for the card (design row D17).
    """

    __tablename__ = "user_concepts"
    __table_args__ = (
        CheckConstraint(
            "rule_text IS NULL OR char_length(rule_text) BETWEEN 1 AND 140", name="rule_length"
        ),
        CheckConstraint("(rule_text IS NULL) = (rule_saved_at IS NULL)", name="rule_dated"),
    )

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    concept_key: Mapped[str] = mapped_column(ForeignKey("concepts.key"), primary_key=True)
    # The item that unlocked the card. Kept as NULL when the item goes with its game.
    item_id: Mapped[UUID | None] = mapped_column(
        ForeignKey("items.id", ondelete="SET NULL"), index=True
    )
    first_met_at: Mapped[datetime] = mapped_column(server_default=func.now())
    # Plain text, cleaned by `concepts.rules.clean_rule`. Never graded.
    rule_text: Mapped[str | None]
    rule_saved_at: Mapped[datetime | None]
    # When a correct attempt first offered the rule prompt, in either arm.
    rule_offered_at: Mapped[datetime | None]


class RetestCard(Base):
    """The FSRS card of one theme the user missed (row G9). One row per user and theme.

    A miss opens the card. A later first try at an item with the theme reviews it. The
    planner re-tests a due card with a sibling puzzle. Days are the user's local days.
    """

    __tablename__ = "retest_cards"
    __table_args__ = (
        CheckConstraint("stability > 0", name="stability_positive"),
        CheckConstraint("difficulty BETWEEN 1 AND 10", name="difficulty_range"),
        CheckConstraint("reviews >= 0", name="reviews_not_negative"),
        CheckConstraint("lapses >= 0", name="lapses_not_negative"),
        CheckConstraint("due_on > reviewed_on", name="due_after_review"),
    )

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    # A detector theme from `premove_chess.themes`, or `motif:<name>` for a Lichess motif (c9).
    theme: Mapped[str] = mapped_column(primary_key=True)
    # The newest missed item with the theme. Its keys seed the sibling query.
    seed_item_id: Mapped[UUID] = mapped_column(
        ForeignKey("items.id", ondelete="CASCADE"), index=True
    )
    stability: Mapped[float]
    difficulty: Mapped[float]
    reviews: Mapped[int]
    lapses: Mapped[int]
    reviewed_on: Mapped[date]
    due_on: Mapped[date]


class UserFocus(Base):
    """A training focus the user agreed to for 7 local days.

    A change mid-week adds a row. The newest row by `agreed_at` that covers a day is that
    day's focus. Old rows stay as history for the transfer check (D7).
    """

    __tablename__ = "user_focus"
    __table_args__ = (
        CheckConstraint(
            "focus IN ('conversion', 'better_move', 'which_blunder', 'anything_here')",
            name="focus_known",
        ),
        # proposed: the top kind. alternative: another ranked kind. chosen: no proposal.
        CheckConstraint("source IN ('proposed', 'alternative', 'chosen')", name="source_known"),
        CheckConstraint("misses >= 0", name="misses_not_negative"),
        CheckConstraint("ends_on >= starts_on", name="ends_after_starts"),
        # Serves the active focus read and the stale check in `sessions.today`.
        Index("ix_user_focus_user_agreed", "user_id", "agreed_at"),
    )

    id: Mapped[UUID] = uuidv7_pk()
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    focus: Mapped[str]
    source: Mapped[str]
    # The kind's misses in the evidence window when the user agreed.
    misses: Mapped[int]
    # The user's local days. `ends_on` is `starts_on` plus 6.
    starts_on: Mapped[date]
    ends_on: Mapped[date]
    agreed_at: Mapped[datetime] = mapped_column(server_default=func.now())


FOCUS_KINDS = "('conversion', 'better_move', 'which_blunder', 'anything_here')"


class FocusOffer(Base):
    """Today's focus offer (design row D13): one row per user and local day it showed.

    The row logs the trial arm. `chosen` is the theme that steers the day's session.
    """

    __tablename__ = "focus_offers"
    __table_args__ = (
        # Serves the day read, the trial start and the stale check in `sessions.today`.
        UniqueConstraint("user_id", "day"),
        CheckConstraint("arm IN ('choice', 'assigned')", name="arm_known"),
        CheckConstraint(f"pick IN {FOCUS_KINDS}", name="pick_known"),
        CheckConstraint(f"other IN {FOCUS_KINDS}", name="other_known"),
        CheckConstraint("pick <> other", name="pick_not_other"),
        CheckConstraint("chosen IN (pick, other)", name="chosen_offered"),
        CheckConstraint(
            "arm = 'choice' OR chosen IS NOT DISTINCT FROM pick", name="assigned_is_pick"
        ),
        CheckConstraint("(chosen IS NULL) = (chosen_at IS NULL)", name="chosen_with_time"),
    )

    id: Mapped[UUID] = uuidv7_pk()
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # The user's local day.
    day: Mapped[date]
    arm: Mapped[str]
    pick: Mapped[str]
    other: Mapped[str]
    # The pick's evidence sentence, as shown.
    reason: Mapped[str]
    chosen: Mapped[str | None]
    offered_at: Mapped[datetime] = created_at()
    chosen_at: Mapped[datetime | None]


class SkillMastery(Base):
    """A user's score for one skill."""

    __tablename__ = "skill_mastery"
    __table_args__ = (
        CheckConstraint(f"skill_key ~ '^{SNAKE_CASE}$'", name="skill_key_format"),
        CheckConstraint("score BETWEEN 0 AND 1", name="score_range"),
        CheckConstraint("attempt_count >= 0", name="attempt_count_not_negative"),
    )

    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    skill_key: Mapped[str] = mapped_column(primary_key=True)
    score: Mapped[float]
    attempt_count: Mapped[int] = mapped_column(server_default=text("0"))
    # The code that writes the row sets it. The DB gives only the first value.
    updated_at: Mapped[datetime] = mapped_column(server_default=func.now())
    created_at: Mapped[datetime] = created_at()


class Event(Base):
    """A product analytics event. `props` must not hold personal data."""

    __tablename__ = "events"
    __table_args__ = (
        CheckConstraint(f"name ~ '^{SNAKE_CASE}$'", name="name_format"),
        CheckConstraint("jsonb_typeof(props) = 'object'", name="props_object"),
    )

    id: Mapped[UUID] = uuidv7_pk()
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    name: Mapped[str]
    props: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'"))
    created_at: Mapped[datetime] = created_at()


class PushSubscription(Base):
    """One browser that accepted web push reminders.

    The browser's push service gives the endpoint and the keys. Part 2 of D6 sends to it.
    """

    __tablename__ = "push_subscriptions"
    __table_args__ = (CheckConstraint("endpoint LIKE 'https://%'", name="endpoint_https"),)

    id: Mapped[UUID] = uuidv7_pk()
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    # The push service URL. It identifies one browser, so one row per endpoint.
    endpoint: Mapped[str] = mapped_column(unique=True)
    # The browser's encryption keys, base64url as the browser sends them.
    p256dh: Mapped[str]
    auth: Mapped[str]
    # The user's local day of the last reminder. The cue job claims a send with it.
    last_cue_on: Mapped[date | None]
    created_at: Mapped[datetime] = created_at()


class CueReminder(Base):
    """The daily reminder of design row D7: one row per user and local day it was due.

    The row logs the drawn arm and the message, sent or held. Every device sends `body`.
    """

    __tablename__ = "cue_reminders"
    __table_args__ = (
        # One draw per user-day, even with jobs for several devices at once.
        UniqueConstraint("user_id", "day"),
        CheckConstraint("arm IN ('send', 'hold')", name="arm_known"),
        CheckConstraint("message IN ('plain', 'held', 'missed')", name="message_known"),
        CheckConstraint("arm = 'send' OR opted_out_at IS NULL", name="opt_out_after_send"),
    )

    id: Mapped[UUID] = uuidv7_pk()
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # The user's local day of the cue.
    day: Mapped[date]
    arm: Mapped[str]
    message: Mapped[str]
    # The notification text, sent or held.
    body: Mapped[str]
    cue_at: Mapped[datetime]
    logged_at: Mapped[datetime] = created_at()
    # Set when a send left the user with no push subscription.
    opted_out_at: Mapped[datetime | None]


class ReminderChoice(Base):
    """One tap on the reminder control or the fade ask (design row D14).

    The reminder is on unless the user's latest `off` or `on` row is `off`. `keep` answers
    the fade ask without a change.
    """

    __tablename__ = "reminder_choices"
    __table_args__ = (
        CheckConstraint("choice IN ('off', 'on', 'keep')", name="choice_known"),
        # fade: the end screen ask after 5 early days. control: the on and off control.
        CheckConstraint("source IN ('fade', 'control')", name="source_known"),
        CheckConstraint(
            "(source = 'fade' AND choice IN ('off', 'keep'))"
            " OR (source = 'control' AND choice IN ('off', 'on'))",
            name="source_offers_choice",
        ),
        # Serves the latest choice read and the cue query.
        Index("ix_reminder_choices_user_chosen", "user_id", "chosen_at"),
    )

    id: Mapped[UUID] = uuidv7_pk()
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    choice: Mapped[str]
    source: Mapped[str]
    chosen_at: Mapped[datetime] = created_at()


class GameSeam(Base):
    """One seam of design row D22: a Not yet move mended by a later Held move.

    Both moves are certified receipts of the hanging-pieces cue and name the same piece kind.
    Rows are never updated, so a seam never fades. The lines are kept as they read when the
    pair was found, so a later rule change never rewrites one.
    """

    __tablename__ = "game_seams"
    __table_args__ = (
        ForeignKeyConstraint(
            ["missed_game_id", "missed_ply"],
            ["move_analysis.game_id", "move_analysis.ply"],
            ondelete="CASCADE",
        ),
        ForeignKeyConstraint(
            ["held_game_id", "held_ply"],
            ["move_analysis.game_id", "move_analysis.ply"],
            ondelete="CASCADE",
        ),
        # One to one: a move is in at most one seam, on either side.
        UniqueConstraint("missed_game_id", "missed_ply"),
        UniqueConstraint("held_game_id", "held_ply"),
        CheckConstraint("piece IN ('knight', 'bishop', 'rook', 'queen')", name="piece_known"),
        CheckConstraint("missed_game_id <> held_game_id", name="two_games"),
        Index("ix_game_seams_user_id", "user_id"),
    )

    id: Mapped[UUID] = uuidv7_pk()
    user_id: Mapped[UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    missed_game_id: Mapped[UUID]
    missed_ply: Mapped[int]
    held_game_id: Mapped[UUID]
    held_ply: Mapped[int]
    piece: Mapped[str]
    # The receipt lines (`focus.templates.receipt_text`) when the pair was found.
    missed_text: Mapped[str]
    held_text: Mapped[str]
    created_at: Mapped[datetime] = created_at()
