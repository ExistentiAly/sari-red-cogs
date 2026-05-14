import unittest
from unittest.mock import MagicMock, AsyncMock, patch
import discord
import asyncio
import sys
import os

# Ensure the project root is in the path for imports
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from cogs.forum_announcer.forum_announcer import ForumAnnouncer

class AwaitableContextManager(MagicMock):
    def __init__(self, value, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.value = value
        self.__aenter__ = AsyncMock(return_value=self.value)
        self.__aexit__ = AsyncMock()
        
    def __await__(self):
        async def _internal():
            return self.value
        return _internal().__await__()

class MockConfig:
    def __init__(self, data):
        self._data = data

    def guild(self, guild):
        return self

    def guild_from_id(self, guild_id):
        return self

    async def all_guilds(self):
        return {1: self._data}

    async def all(self):
        return self._data

    def register_guild(self, **kwargs):
        pass

    def __getattr__(self, name):
        if name in ["forums", "channel_pairs", "announcement_message", "forum_channel", "announcement_channel"]:
            val_obj = MagicMock()
            def side_effect():
                return AwaitableContextManager(self._data.get(name))
            val_obj.side_effect = side_effect
            val_obj.clear = AsyncMock()
            val_obj.set = AsyncMock()
            return val_obj
        return MagicMock()

class TestForumAnnouncer(unittest.TestCase):
    def setUp(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        self.bot = MagicMock()
        self.bot.loop = self.loop

    def tearDown(self):
        self.loop.close()

    @patch('redbot.core.Config.get_conf')
    def test_migration_from_old_pairs(self, mock_get_conf):
        """Test migration from channel_pairs to the new forums structure."""
        initial_data = {
            "channel_pairs": {"100": 201},
            "announcement_message": "Global: {topic}",
            "forums": {},
            "forum_channel": None,
            "announcement_channel": None
        }
        
        mock_config = MockConfig(initial_data)
        mock_get_conf.return_value = mock_config
        
        # When ForumAnnouncer is initialized, it starts a migration task
        # We'll run it manually for the test
        cog = ForumAnnouncer(self.bot)
        self.loop.run_until_complete(cog._migrate_config())
        
        # Verify migration results
        self.assertIn("100", initial_data["forums"])
        self.assertEqual(initial_data["forums"]["100"]["201"], "Global: {topic}")
        # Verify old data was cleared (via mock side effect simulation would be better but here we just check data dict)
        # Note: in real code clear() is called on the config objects.

    @patch('redbot.core.Config.get_conf')
    def test_on_thread_create_multi_target(self, mock_get_conf):
        """Test that announcements are sent to multiple channels with correct formatting."""
        data = {
            "forums": {
                "100": {
                    "201": "Channel 1: {topic}",
                    "202": "Channel 2: {forum} - {topic}"
                }
            }
        }
        mock_config = MockConfig(data)
        mock_get_conf.return_value = mock_config
        
        cog = ForumAnnouncer(self.bot)
        
        # Mock Discord objects
        mock_guild = MagicMock(spec=discord.Guild)
        mock_guild.id = 1
        
        mock_chan1 = AsyncMock(spec=discord.TextChannel)
        mock_chan2 = AsyncMock(spec=discord.TextChannel)
        
        def get_channel(id):
            if id == 201: return mock_chan1
            if id == 202: return mock_chan2
            return None
        mock_guild.get_channel = get_channel
        
        mock_forum = MagicMock(spec=discord.ForumChannel)
        mock_forum.name = "General"
        
        mock_thread = MagicMock(spec=discord.Thread)
        mock_thread.guild = mock_guild
        mock_thread.parent_id = 100
        mock_thread.name = "New Feature"
        mock_thread.jump_url = "http://discord.com/link"
        mock_thread.parent = mock_forum
        
        # Run listener
        self.loop.run_until_complete(cog.on_thread_create(mock_thread))
        
        # Verify messages sent to both channels
        mock_chan1.send.assert_called_once_with("Channel 1: New Feature")
        mock_chan2.send.assert_called_once_with("Channel 2: General - New Feature")

    @patch('redbot.core.Config.get_conf')
    def test_formatting_fallback(self, mock_get_conf):
        """Test that invalid templates fallback to a default message instead of crashing."""
        data = {
            "forums": {
                "100": {
                    "201": "Invalid {placeholder}" # {placeholder} doesn't exist
                }
            }
        }
        mock_config = MockConfig(data)
        mock_get_conf.return_value = mock_config
        
        cog = ForumAnnouncer(self.bot)
        
        mock_guild = MagicMock(spec=discord.Guild)
        mock_chan1 = AsyncMock(spec=discord.TextChannel)
        mock_guild.get_channel.return_value = mock_chan1
        
        mock_thread = MagicMock(spec=discord.Thread)
        mock_thread.guild = mock_guild
        mock_thread.parent_id = 100
        mock_thread.name = "Broken Template"
        mock_thread.jump_url = "http://link"
        mock_thread.parent = None
        
        self.loop.run_until_complete(cog.on_thread_create(mock_thread))
        
        # Should send the fallback message
        args, kwargs = mock_chan1.send.call_args
        sent_msg = args[0]
        self.assertIn("Broken Template", sent_msg)
        self.assertIn("http://link", sent_msg)
        self.assertNotIn("{placeholder}", sent_msg)

    @patch('redbot.core.Config.get_conf')
    def test_line_breaks(self, mock_get_conf):
        """Test that \\n is correctly replaced with actual newlines."""
        data = {
            "forums": {
                "100": {
                    "201": "Line 1\\nLine 2\\n{topic}"
                }
            }
        }
        mock_config = MockConfig(data)
        mock_get_conf.return_value = mock_config
        
        cog = ForumAnnouncer(self.bot)
        
        mock_guild = MagicMock(spec=discord.Guild)
        mock_chan1 = AsyncMock(spec=discord.TextChannel)
        mock_guild.get_channel.return_value = mock_chan1
        
        mock_thread = MagicMock(spec=discord.Thread)
        mock_thread.guild = mock_guild
        mock_thread.parent_id = 100
        mock_thread.name = "My Topic"
        mock_thread.jump_url = "http://link"
        mock_thread.parent = None
        
        self.loop.run_until_complete(cog.on_thread_create(mock_thread))
        
        mock_chan1.send.assert_called_once_with("Line 1\nLine 2\nMy Topic")

if __name__ == "__main__":
    unittest.main()
