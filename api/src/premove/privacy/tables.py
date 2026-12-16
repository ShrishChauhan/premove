"""Which tables hold a user's data, and how to find one user's rows in each.

Every table in `Base.metadata` is a user table or a shared table. `test_privacy` fails when a
new table is neither, so no table ships without a deletion rule. Reference:
`docs/reference/data-deletion.md`.
"""

from collections.abc import Callable
from typing import Any
from uuid import UUID

from sqlalchemy import Select, Table, select

from premove.db.models import (
    Attempt,
    AuthSession,
    AuthToken,
    CueReminder,
    Event,
    FocusOffer,
    Game,
    GameExport,
    GameSeam,
    GuestUpload,
    Item,
    LinkedAccount,
    MoveAnalysis,
    Plan,
    PushSubscription,
    ReminderChoice,
    RetestCard,
    SkillMastery,
    TrainingSession,
    TrainingSettings,
    User,
    UserConcept,
    UserFocus,
)

OwnerFilter = Callable[[UUID], Select[Any]]
"""Select every row of one table that belongs to the user id."""


def _table(model: type[Any]) -> Table:
    table: Table = model.__table__
    return table


def _by_user_id(model: type[Any]) -> OwnerFilter:
    """Owner filter for a table with a `user_id` column."""
    table = _table(model)
    return lambda user_id: select(table).where(table.c.user_id == user_id)


def _game_ids(user_id: UUID) -> Select[Any]:
    """Ids of the user's games, through their linked accounts."""
    accounts = select(LinkedAccount.id).where(LinkedAccount.user_id == user_id)
    return select(Game.id).where(Game.linked_account_id.in_(accounts))


def _games(user_id: UUID) -> Select[Any]:
    table = _table(Game)
    return select(table).where(table.c.id.in_(_game_ids(user_id)))


def _game_exports(user_id: UUID) -> Select[Any]:
    table = _table(GameExport)
    keys = select(Game.game_key).where(Game.id.in_(_game_ids(user_id)))
    return select(table).where(table.c.key.in_(keys))


def _move_analysis(user_id: UUID) -> Select[Any]:
    table = _table(MoveAnalysis)
    return select(table).where(table.c.game_id.in_(_game_ids(user_id)))


def _items(user_id: UUID) -> Select[Any]:
    # Puzzle items are shared. Only items made from the user's own games belong to the user.
    table = _table(Item)
    return select(table).where(
        table.c.source == "user_game", table.c.origin_game_id.in_(_game_ids(user_id))
    )


def _users(user_id: UUID) -> Select[Any]:
    table = _table(User)
    return select(table).where(table.c.id == user_id)


def _auth_tokens(user_id: UUID) -> Select[Any]:
    # Sign-in links have no user id. They match by email.
    table = _table(AuthToken)
    email = select(User.email).where(User.id == user_id).scalar_subquery()
    return select(table).where(table.c.email == email)


USER_TABLES: dict[str, OwnerFilter] = {
    "users": _users,
    "auth_tokens": _auth_tokens,
    "auth_sessions": _by_user_id(AuthSession),
    "guest_uploads": _by_user_id(GuestUpload),
    "linked_accounts": _by_user_id(LinkedAccount),
    "games": _games,
    "game_exports": _game_exports,
    "move_analysis": _move_analysis,
    "items": _items,
    "plans": _by_user_id(Plan),
    "training_settings": _by_user_id(TrainingSettings),
    "sessions": _by_user_id(TrainingSession),
    "attempts": _by_user_id(Attempt),
    "user_concepts": _by_user_id(UserConcept),
    "user_focus": _by_user_id(UserFocus),
    "retest_cards": _by_user_id(RetestCard),
    "focus_offers": _by_user_id(FocusOffer),
    "skill_mastery": _by_user_id(SkillMastery),
    "events": _by_user_id(Event),
    "push_subscriptions": _by_user_id(PushSubscription),
    "cue_reminders": _by_user_id(CueReminder),
    "reminder_choices": _by_user_id(ReminderChoice),
    "game_seams": _by_user_id(GameSeam),
}
"""Tables that hold a user's rows, each with its owner filter."""

SHARED_TABLES = frozenset({"eval_cache", "lichess_puzzles", "puzzle_keys", "concepts"})
"""Tables with no personal data: positions, puzzles, puzzle keys, cards. Deletion keeps them."""

EXPORT_LEAVES_OUT = frozenset({"move_analysis", "game_exports"})
"""Engine output and raw Lichess and Chess.com lines. The export keeps the game ids instead."""

SECRET_COLUMNS: dict[str, frozenset[str]] = {
    "auth_sessions": frozenset({"token_hash"}),
    "auth_tokens": frozenset({"token_hash"}),
    "push_subscriptions": frozenset({"p256dh", "auth"}),
}
"""Columns the export never holds: token hashes and browser push keys."""
