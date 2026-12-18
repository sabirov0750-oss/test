import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import admin


class MovieGenreValidationTests(unittest.IsolatedAsyncioTestCase):
    async def test_custom_genre_rejects_pipe_and_long_values(self):
        state = SimpleNamespace(
            get_data=AsyncMock(return_value={"awaiting_custom_genre": True}),
            update_data=AsyncMock(),
            set_state=AsyncMock(),
        )
        msg = SimpleNamespace(text="Drama|Comedy", answer=AsyncMock())
        await admin.add_genre(msg, state)
        state.update_data.assert_not_awaited()
        msg.answer.assert_awaited_once()

    async def test_unlisted_genre_text_is_not_saved(self):
        state = SimpleNamespace(
            get_data=AsyncMock(return_value={"awaiting_custom_genre": False}),
            update_data=AsyncMock(),
        )
        msg = SimpleNamespace(text="Not a genre", answer=AsyncMock())
        with patch.object(admin.db, "genres", new=AsyncMock(return_value=["Drama"])):
            await admin.add_genre(msg, state)
        state.update_data.assert_not_awaited()
        msg.answer.assert_awaited_once()

    async def test_valid_custom_genre_is_saved(self):
        state = SimpleNamespace(
            get_data=AsyncMock(return_value={"awaiting_custom_genre": True}),
            update_data=AsyncMock(),
            set_state=AsyncMock(),
        )
        msg = SimpleNamespace(text="Melodrama", answer=AsyncMock())
        with patch.object(admin.db, "genres", new=AsyncMock(return_value=["Drama"])), \
             patch.object(admin.db, "set_genres", new=AsyncMock()) as save_genres:
            await admin.add_genre(msg, state)
        save_genres.assert_awaited_once_with(["Drama", "Melodrama"])
        state.update_data.assert_awaited_once_with(genre="Melodrama", awaiting_custom_genre=False)


if __name__ == "__main__":
    unittest.main()
