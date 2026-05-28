import unittest
from unittest.mock import MagicMock, patch, AsyncMock
import datetime
import discord
import asyncio

# Mock Red-specific components
class MockConfig:
    def __init__(self):
        self._data = {}
        self._defaults = {}

    def register_guild(self, **kwargs):
        self._defaults = kwargs

    def guild(self, guild):
        return MockConfigScope(self._data, guild.id)

    async def all_guilds(self):
        return self._data

class MockConfigScope:
    def __init__(self, data, guild_id):
        self.data = data
        self.guild_id = guild_id
        if guild_id not in self.data:
            self.data[guild_id] = {}

    def forums(self):
        return MockConfigContextManager(self.data[self.guild_id], "forums", {})
    
    async def all(self):
        return self.data[self.guild_id]

class MockConfigContextManager:
    def __init__(self, data, key, default):
        self.data = data
        self.key = key
        if key not in data:
            data[key] = default

    async def __aenter__(self):
        return self.data[self.key]

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        pass

# We need to import the cog after mocking some stuff if it was a real environment
# But here we just want to test the logic if possible.
# Since I can't easily run it with all red dependencies, I'll focus on the logic parts.

from forum_summary.forum_summary import ForumSummary

class TestForumSummary(unittest.IsolatedAsyncioTestCase):
    async def test_send_summary_active_old_thread(self):
        target = AsyncMock(spec=discord.TextChannel)
        forum = MagicMock(spec=discord.ForumChannel)
        forum.name = "My Forum"
        
        # An old thread created 10 days ago
        old_thread = MagicMock(spec=discord.Thread)
        old_thread.name = "Old Active Thread"
        old_thread.jump_url = "https://discord.com/threads/old"
        old_thread.created_at = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=10)
        old_thread.archive_timestamp = datetime.datetime.now(datetime.timezone.utc) # Recently active
        
        # Mock thread history for post count
        async def mock_history_2(*args, **kwargs):
            yield MagicMock()
            yield MagicMock()
            
        old_thread.history.side_effect = mock_history_2
        
        forum.threads = [old_thread]
        forum.archived_threads.side_effect = lambda **kwargs: AsyncMock() # Empty async iterator
        
        # Lookback window is 7 days
        last_run = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=7)
        
        await self.cog.send_summary(forum, target, last_run)
        
        target.send.assert_called_once()
        _, kwargs = target.send.call_args
        embed = kwargs.get("embed")
        self.assertIsNotNone(embed)
        # Check if the old thread is in Active Threads
        active_field = next((f for f in embed.fields if f.name == "Active Threads"), None)
        self.assertIsNotNone(active_field, "Active Threads field should be present")
        self.assertIn("Old Active Thread", active_field.value)
    def setUp(self):
        self.bot = MagicMock()
        # Mocking tasks.loop and Config.get_conf
        with patch('redbot.core.Config.get_conf') as mock_get_conf:
            mock_get_conf.return_value = MockConfig()
            with patch('discord.ext.tasks.loop', lambda **kwargs: lambda f: f):
                self.cog = ForumSummary(self.bot)

    async def test_add_summary(self):
        ctx = MagicMock()
        ctx.guild.id = 123
        forum = MagicMock(spec=discord.ForumChannel)
        forum.id = 456
        forum.mention = "#forum"
        channel = MagicMock(spec=discord.TextChannel)
        channel.id = 789
        channel.mention = "#announcement"
        
        # Mock time to 2023-01-01 12:00 UTC
        with patch('datetime.datetime') as mock_datetime:
            now = datetime.datetime(2023, 1, 1, 12, 0, tzinfo=datetime.timezone.utc)
            mock_datetime.now.return_value = now
            mock_datetime.fromtimestamp = datetime.datetime.fromtimestamp
            mock_datetime.timezone = datetime.timezone
            
            # Register daily at 09:00. 
            # 09:00 has already passed today, so last_run should be 2023-01-01 09:00
            await self.cog.add_summary(ctx, forum, channel, "daily", "09:00")
            
            guild_data = await self.cog.config.guild(ctx.guild).all()
            expected_last_run = datetime.datetime(2023, 1, 1, 9, 0, tzinfo=datetime.timezone.utc).timestamp()
            self.assertEqual(guild_data["forums"]["456"]["789"]["last_run"], expected_last_run)

            # Register daily at 15:00.
            # 15:00 has NOT yet passed today, so last_run should be 2022-12-31 15:00
            await self.cog.add_summary(ctx, forum, channel, "daily", "15:00")
            guild_data = await self.cog.config.guild(ctx.guild).all()
            expected_last_run = datetime.datetime(2022, 12, 31, 15, 0, tzinfo=datetime.timezone.utc).timestamp()
            self.assertEqual(guild_data["forums"]["456"]["789"]["last_run"], expected_last_run)
        
        ctx.send.assert_called()

    async def test_set_weekly_day(self):
        ctx = MagicMock()
        ctx.guild.id = 123
        
        await self.cog.set_weekly_day(ctx, "Friday")
        guild_data = await self.cog.config.guild(ctx.guild).all()
        self.assertEqual(guild_data["weekly_day"], 4)
        ctx.send.assert_called_with("Weekly summaries will now be posted on Friday.")

        await self.cog.set_weekly_day(ctx, "0") # Monday
        guild_data = await self.cog.config.guild(ctx.guild).all()
        self.assertEqual(guild_data["weekly_day"], 0)

    async def test_remove_summary(self):
        ctx = MagicMock()
        ctx.guild.id = 123
        forum = MagicMock(spec=discord.ForumChannel)
        forum.id = 456
        channel = MagicMock(spec=discord.TextChannel)
        channel.id = 789
        
        # Manually inject data
        async with self.cog.config.guild(ctx.guild).forums() as forums:
            forums["456"] = {"789": {"interval": 60, "last_run": 0}}
            
        await self.cog.remove_summary(ctx, forum, channel)
        
        guild_data = await self.cog.config.guild(ctx.guild).all()
        self.assertEqual(guild_data["forums"], {})
        ctx.send.assert_called_once()

    async def test_test_summary(self):
        ctx = MagicMock()
        ctx.guild.id = 123
        ctx.channel = MagicMock(spec=discord.TextChannel)
        forum = MagicMock(spec=discord.ForumChannel)
        forum.id = 456
        forum.mention = "#forum"
        forum.threads = []
        forum.archived_threads = MagicMock()
        
        # Async iterator mock helper
        async def mock_async_iterator(*args, **kwargs):
            if False: yield None
        forum.archived_threads.side_effect = mock_async_iterator

        # Manually inject data (daily, 09:00, UTC)
        async with self.cog.config.guild(ctx.guild).forums() as forums:
            forums["456"] = {"789": {"schedule": "daily", "time": "09:00", "last_run": 0}}
        await self.cog.config.guild(ctx.guild).timezone.set("UTC")
            
        # Mock time to 12:00 UTC
        with patch('datetime.datetime') as mock_datetime:
            # Mock now() to return 2023-01-01 12:00:00 UTC
            now = datetime.datetime(2023, 1, 1, 12, 0, tzinfo=datetime.timezone.utc)
            mock_datetime.now.return_value = now
            mock_datetime.fromtimestamp = datetime.datetime.fromtimestamp
            mock_datetime.timezone = datetime.timezone
            
            # If now is 12:00, next run is 2023-01-02 09:00
            # Lookback window (daily = 1 day) from next run starts at 2023-01-01 09:00
            expected_last_run_ts = int(datetime.datetime(2023, 1, 1, 9, 0, tzinfo=datetime.timezone.utc).timestamp())
            
            await self.cog.test_summary(ctx, forum)
            
            # Verify the start of the window in the message
            # The second send is the "No activity found..." one
            args, kwargs = ctx.send.call_args_list[-1]
            self.assertIn(f"since <t:{expected_last_run_ts}:f>", args[0])

        # Check last_run was NOT updated
        guild_data = await self.cog.config.guild(ctx.guild).all()
        self.assertEqual(guild_data["forums"]["456"]["789"]["last_run"], 0)

    async def test_test_summary_weekly(self):
        ctx = MagicMock()
        ctx.guild.id = 123
        ctx.channel = MagicMock(spec=discord.TextChannel)
        forum = MagicMock(spec=discord.ForumChannel)
        forum.id = 456
        forum.mention = "#forum"
        forum.threads = []
        forum.archived_threads = MagicMock()
        
        async def mock_async_iterator(*args, **kwargs):
            if False: yield None
        forum.archived_threads.side_effect = mock_async_iterator

        # Manually inject data (weekly, 12:00, UTC, Sunday=6)
        async with self.cog.config.guild(ctx.guild).forums() as forums:
            forums["456"] = {"789": {"schedule": "weekly", "time": "12:00", "last_run": 0}}
        await self.cog.config.guild(ctx.guild).timezone.set("UTC")
        await self.cog.config.guild(ctx.guild).weekly_day.set(6)
            
        # Mock time to 2023-01-04 (Wednesday) 12:00 UTC
        with patch('datetime.datetime') as mock_datetime:
            now = datetime.datetime(2023, 1, 4, 12, 0, tzinfo=datetime.timezone.utc)
            mock_datetime.now.return_value = now
            mock_datetime.fromtimestamp = datetime.datetime.fromtimestamp
            mock_datetime.timezone = datetime.timezone
            
            # If now is Wed 2023-01-04, next run is Sun 2023-01-08 12:00
            # Lookback window starts 7 days before next run: Sun 2023-01-01 12:00
            expected_last_run_ts = int(datetime.datetime(2023, 1, 1, 12, 0, tzinfo=datetime.timezone.utc).timestamp())
            
            await self.cog.test_summary(ctx, forum)
            
            args, _ = ctx.send.call_args_list[-1]
            self.assertIn(f"since <t:{expected_last_run_ts}:f>", args[0])

    async def test_summary_task_delayed(self):
        # Test that summary triggers even if the task loop is delayed past the exact minute
        forum = MagicMock(spec=discord.ForumChannel)
        forum.id = 456
        channel = MagicMock(spec=discord.TextChannel)
        channel.id = 789
        guild = MagicMock(spec=discord.Guild)
        guild.id = 123
        guild.get_channel.side_effect = lambda id: forum if id == 456 else channel if id == 789 else None
        self.bot.get_guild.return_value = guild

        # Register daily at 09:00.
        # Set last_run to 09:00 yesterday.
        async with self.cog.config.guild(guild).forums() as forums:
            forums["456"] = {
                "789": {
                    "schedule": "daily",
                    "time": "09:00",
                    "last_run": datetime.datetime(2023, 1, 1, 9, 0, tzinfo=datetime.timezone.utc).timestamp()
                }
            }
        await self.cog.config.guild(guild).timezone.set("UTC")

        # Mock time to 09:05 on the next day (2023-01-02)
        # The exact minute (09:00) was missed, but it should still trigger.
        with patch('datetime.datetime') as mock_datetime:
            now = datetime.datetime(2023, 1, 2, 9, 5, tzinfo=datetime.timezone.utc)
            mock_datetime.now.return_value = now
            mock_datetime.fromtimestamp = datetime.datetime.fromtimestamp
            mock_datetime.timezone = datetime.timezone
            
            # Mock send_summary to verify it's called
            self.cog.send_summary = AsyncMock()
            
            await self.cog.summary_task()
            
            self.cog.send_summary.assert_called_once()
            # Verify last_run was updated to the scheduled time (09:00), not now (09:05)
            guild_data = await self.cog.config.guild(guild).all()
            expected_last_run = datetime.datetime(2023, 1, 2, 9, 0, tzinfo=datetime.timezone.utc).timestamp()
            self.assertEqual(guild_data["forums"]["456"]["789"]["last_run"], expected_last_run)

    async def test_send_summary_long_field(self):
        # Test that send_summary handles long content that would exceed 1024 characters
        target = AsyncMock(spec=discord.TextChannel)
        forum = MagicMock(spec=discord.ForumChannel)
        forum.name = "Very Busy Forum"
        
        # Create many threads with long names
        new_threads = []
        for i in range(25): # More than 10 to test if it goes over
            t = MagicMock(spec=discord.Thread)
            t.name = "A very long thread name " + "X" * 50 + f" {i}"
            t.jump_url = f"https://discord.com/threads/{i}"
            t.created_at = datetime.datetime.now(datetime.timezone.utc)
            new_threads.append(t)
            
        forum.threads = new_threads
        forum.archived_threads.side_effect = lambda **kwargs: AsyncMock() # Empty async iterator
        
        last_run = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=1)
        
        # We want to see if it sends multiple fields or handles the length
        with patch.object(self.cog, '_get_post_count', side_effect=AsyncMock(return_value=1)):
            await self.cog.send_summary(forum, target, last_run)
            
        target.send.assert_called()
        _, kwargs = target.send.call_args
        embed = kwargs.get("embed")
        for field in embed.fields:
            self.assertLessEqual(len(field.value), 1024, f"Field {field.name} is too long: {len(field.value)}")

    async def test_send_summary_format(self):
        target = AsyncMock(spec=discord.TextChannel)
        forum = MagicMock(spec=discord.ForumChannel)
        forum.name = "My Forum"
        
        thread1 = MagicMock(spec=discord.Thread)
        thread1.name = "Thread 1"
        thread1.jump_url = "https://discord.com/threads/1"
        thread1.created_at = datetime.datetime.now(datetime.timezone.utc)
        thread1.archive_timestamp = None
        
        thread2 = MagicMock(spec=discord.Thread)
        thread2.name = "Thread 2"
        thread2.jump_url = "https://discord.com/threads/2"
        thread2.created_at = datetime.datetime.now(datetime.timezone.utc)
        thread2.archive_timestamp = None
        
        # Mock thread history for post count
        async def mock_history_3(*args, **kwargs):
            yield MagicMock()
            yield MagicMock()
            yield MagicMock()
            
        async def mock_history_1(*args, **kwargs):
            yield MagicMock()
            
        thread1.history.side_effect = mock_history_3
        thread2.history.side_effect = mock_history_1
        
        forum.threads = [thread1, thread2]
        forum.archived_threads.side_effect = lambda **kwargs: AsyncMock() # Empty async iterator
        
        last_run = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=1)
        
        await self.cog.send_summary(forum, target, last_run)
        
        target.send.assert_called_once()
        _, kwargs = target.send.call_args
        embed = kwargs.get("embed")
        self.assertIsNotNone(embed)
        self.assertEqual(embed.title, "Forum Summary: My Forum")
        field = embed.fields[0]
        self.assertEqual(field.name, "New Threads")
        self.assertIn("• Thread 1 ([Link](https://discord.com/threads/1)) - 3 posts", field.value)
        self.assertIn("• Thread 2 ([Link](https://discord.com/threads/2)) - 1 post", field.value)
        self.assertNotIn("1 posts", field.value)

    async def test_summary_task_dst_trigger(self):
        # Setup data
        forum_id = "456"
        channel_id = "789"
        guild_id = 123
        # daily, scheduled at 10:00 America/New_York
        # On 2023-01-01, America/New_York is EST (UTC-5). 10:00 EST is 15:00 UTC.
        # On 2023-07-01, America/New_York is EDT (UTC-4). 10:00 EDT is 14:00 UTC.
        async with self.cog.config.guild(MagicMock(id=guild_id)).forums() as forums:
            forums[forum_id] = {channel_id: {
                "schedule": "daily",
                "time": "10:00",
                "last_run": (datetime.datetime(2022, 12, 31, 15, 0, tzinfo=datetime.timezone.utc)).timestamp()
            }}
        await self.cog.config.guild(MagicMock(id=guild_id)).timezone.set("America/New_York")
        
        # Mock bot and guild
        guild = MagicMock()
        guild.id = guild_id
        self.bot.get_guild.return_value = guild
        forum_channel = MagicMock(spec=discord.ForumChannel)
        target_channel = MagicMock(spec=discord.TextChannel)
        guild.get_channel.side_effect = lambda id: forum_channel if str(id) == forum_id else target_channel
        
        # Mock send_summary
        self.cog.send_summary = AsyncMock()
        
        # Test 1: Winter (EST - UTC-5)
        # 10:00 EST is 15:00 UTC
        with patch('datetime.datetime') as mock_datetime:
            mock_datetime.now.return_value = datetime.datetime(2023, 1, 1, 15, 0, tzinfo=datetime.timezone.utc)
            mock_datetime.fromtimestamp = datetime.datetime.fromtimestamp
            mock_datetime.timezone = datetime.timezone
            await self.cog.summary_task()
            self.cog.send_summary.assert_called_once()
            self.cog.send_summary.reset_mock()
            
        # Update last_run for next test
        async with self.cog.config.guild(MagicMock(id=guild_id)).forums() as forums:
             forums[forum_id][channel_id]["last_run"] = (datetime.datetime(2023, 6, 30, 14, 0, tzinfo=datetime.timezone.utc)).timestamp()

        # Test 2: Summer (EDT - UTC-4)
        # 10:00 EDT is 14:00 UTC
        with patch('datetime.datetime') as mock_datetime:
            mock_datetime.now.return_value = datetime.datetime(2023, 7, 1, 14, 0, tzinfo=datetime.timezone.utc)
            mock_datetime.fromtimestamp = datetime.datetime.fromtimestamp
            mock_datetime.timezone = datetime.timezone
            await self.cog.summary_task()
            self.cog.send_summary.assert_called_once()
