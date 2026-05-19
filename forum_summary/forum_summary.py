import discord
from redbot.core import commands, Config
from discord.ext import tasks
import datetime
try:
    import zoneinfo
except ImportError:
    from backports import zoneinfo
from typing import Optional, List, Dict

class ForumSummary(commands.Cog):
    """Periodically summarizes active and new threads in forum channels."""

    def __init__(self, bot):
        self.bot = bot
        self.config = Config.get_conf(self, identifier=2738491024)
        default_guild = {
            "forums": {}, # forum_id: {announcement_channel_id: {interval: minutes, last_run: timestamp}}
        }
        self.config.register_guild(**default_guild)
        self.summary_task.start()

    def cog_unload(self):
        self.summary_task.cancel()

    @tasks.loop(minutes=1)
    async def summary_task(self):
        import re
        all_guilds = await self.config.all_guilds()
        now_utc = datetime.datetime.now(datetime.timezone.utc)
        
        for guild_id, settings in all_guilds.items():
            guild = self.bot.get_guild(guild_id)
            if not guild:
                continue
            
            forums_data = settings.get("forums", {})
            for forum_id_str, channels in forums_data.items():
                forum_id = int(forum_id_str)
                forum_channel = guild.get_channel(forum_id)
                if not isinstance(forum_channel, discord.ForumChannel):
                    continue
                
                for channel_id_str, config in channels.items():
                    interval = config.get("interval", 1440) # Default 1 day
                    last_run_ts = config.get("last_run", 0)
                    last_run_utc = datetime.datetime.fromtimestamp(last_run_ts, datetime.timezone.utc)
                    
                    time_str = config.get("time", "00:00UTC")
                    # Support HH:MM[Timezone] where Timezone can be something like America/New_York or UTC
                    match = re.match(r"^(\d{2}):(\d{2})(.+)$", time_str)
                    if not match:
                        continue
                    
                    target_hour = int(match.group(1))
                    target_minute = int(match.group(2))
                    tz_name = match.group(3)

                    try:
                        tz = zoneinfo.ZoneInfo(tz_name)
                    except Exception:
                        # Fallback to UTC if timezone is invalid or Z/UTC
                        tz = datetime.timezone.utc

                    # Get current time in target timezone
                    now_tz = now_utc.astimezone(tz)
                    
                    # Check if it's time to run based on interval
                    if (now_utc - last_run_utc).total_seconds() / 60 >= interval:
                        # Check if we are at the scheduled time of day in the target timezone
                        if now_tz.hour == target_hour and now_tz.minute == target_minute:
                            target_channel = guild.get_channel(int(channel_id_str))
                            if target_channel and isinstance(target_channel, discord.TextChannel):
                                await self.send_summary(forum_channel, target_channel, last_run_utc)
                            # Update last_run
                            async with self.config.guild(guild).forums() as forums:
                                forums[forum_id_str][channel_id_str]["last_run"] = now_utc.timestamp()

    async def _get_post_count(self, thread: discord.Thread, after: datetime.datetime) -> int:
        """Returns the number of messages in a thread after a certain time."""
        count = 0
        try:
            async for _ in thread.history(after=after, limit=None):
                count += 1
        except Exception:
            pass
        return count

    async def send_summary(self, forum: discord.ForumChannel, target_channel: discord.abc.Messageable, last_run: datetime.datetime):
        # Fetch active and new threads
        new_threads = []
        active_threads = []
        
        # Look through both archived and active threads
        # Note: forum.threads only gets active ones
        # We might need to check archived if they were created and archived within the period
        
        # Active threads
        for thread in forum.threads:
            if thread.created_at > last_run:
                new_threads.append(thread)
            elif thread.archive_timestamp and thread.archive_timestamp > last_run:
                active_threads.append(thread)
            # If it's active and wasn't archived, we check last message?
            # Discord API doesn't give us a super easy "last message timestamp" for all threads at once efficiently
            # but thread.archive_timestamp is updated on activity too for threads that are active.
            # Actually thread.last_message_id is available.
        
        # Archived threads
        try:
            async for thread in forum.archived_threads(before=None):
                if thread.archive_timestamp < last_run:
                    # If it was archived before last run, it's probably not "newly active"
                    # But it could have been created after last run and then archived.
                    if thread.created_at > last_run:
                        if thread not in new_threads:
                            new_threads.append(thread)
                    else:
                        break # Optimization: archived_threads is sorted by archive_timestamp descending
                
                if thread.created_at > last_run:
                    if thread not in new_threads:
                        new_threads.append(thread)
                elif thread.archive_timestamp > last_run:
                    if thread not in active_threads:
                        active_threads.append(thread)
        except Exception:
            # Might fail due to permissions or other issues
            pass

        if not new_threads and not active_threads:
            try:
                await target_channel.send(f"No activity found for {forum.mention} since <t:{int(last_run.timestamp())}:f>.")
            except discord.Forbidden:
                pass
            return

        embed = discord.Embed(
            title=f"Forum Summary: {forum.name}",
            description=f"Activity since <t:{int(last_run.timestamp())}:f>",
            color=discord.Color.blue(),
            timestamp=datetime.datetime.now(datetime.timezone.utc)
        )

        if new_threads:
            new_threads_formatted = []
            for t in new_threads[:10]:
                count = await self._get_post_count(t, last_run)
                new_threads_formatted.append(f"• {t.name} ([Link]({t.jump_url})) - {count} {'post' if count == 1 else 'posts'}")
            
            new_threads_text = "\n".join(new_threads_formatted)
            if len(new_threads) > 10:
                new_threads_text += f"\n*...and {len(new_threads) - 10} more*"
            embed.add_field(name="New Threads", value=new_threads_text, inline=False)

        if active_threads:
            # Avoid duplication (a new thread might also be active)
            unique_active = [t for t in active_threads if t not in new_threads]
            if unique_active:
                active_threads_formatted = []
                for t in unique_active[:10]:
                    count = await self._get_post_count(t, last_run)
                    active_threads_formatted.append(f"• {t.name} ([Link]({t.jump_url})) - {count} {'post' if count == 1 else 'posts'}")

                active_threads_text = "\n".join(active_threads_formatted)
                if len(unique_active) > 10:
                    active_threads_text += f"\n*...and {len(unique_active) - 10} more*"
                embed.add_field(name="Active Threads", value=active_threads_text, inline=False)

        try:
            await target_channel.send(embed=embed)
        except discord.Forbidden:
            pass

    @commands.group(name="forumsummary")
    @commands.guild_only()
    @commands.admin_or_permissions(manage_guild=True)
    async def forumsummary(self, ctx):
        """Settings for forum summary."""
        pass

    @forumsummary.command(name="add")
    async def add_summary(self, ctx, forum: discord.ForumChannel, channel: discord.TextChannel, time_str: str, interval_minutes: int = 1440):
        """
        Add a forum summary.
        
        `time_str` should be in HH:MMTimezone format (e.g. 09:00UTC or 13:30America/New_York).
        `interval_minutes` defaults to 1440 (24 hours).
        """
        if interval_minutes < 1:
            await ctx.send("Interval must be at least 1 minute.")
            return

        # Simple validation of time_str HH:MMTimezone
        import re
        match = re.match(r"^([01]\d|2[0-3]):([0-5]\d)(.+)$", time_str)
        if not match:
            await ctx.send("Invalid time format. Please use HH:MMTimezone (e.g., 09:00UTC or 09:00America/New_York).")
            return
        
        tz_name = match.group(3)
        try:
            zoneinfo.ZoneInfo(tz_name)
        except Exception:
            if tz_name.upper() not in ["Z", "UTC"]:
                await ctx.send(f"Invalid timezone: `{tz_name}`. Please use IANA timezone names (e.g., America/New_York).")
                return

        async with self.config.guild(ctx.guild).forums() as forums:
            f_id = str(forum.id)
            c_id = str(channel.id)
            if f_id not in forums:
                forums[f_id] = {}
            
            forums[f_id][c_id] = {
                "interval": interval_minutes,
                "time": time_str,
                "last_run": datetime.datetime.now(datetime.timezone.utc).timestamp()
            }
        
        await ctx.send(f"Summary set for {forum.mention} to {channel.mention} at {time_str} every {interval_minutes} minutes.")

    @forumsummary.command(name="remove")
    async def remove_summary(self, ctx, forum: discord.ForumChannel, channel: discord.TextChannel):
        """Remove a forum summary."""
        async with self.config.guild(ctx.guild).forums() as forums:
            f_id = str(forum.id)
            c_id = str(channel.id)
            if f_id in forums and c_id in forums[f_id]:
                del forums[f_id][c_id]
                if not forums[f_id]:
                    del forums[f_id]
                await ctx.send(f"Removed summary for {forum.mention} to {channel.mention}.")
            else:
                await ctx.send("No summary found for this pair.")

    @forumsummary.command(name="list")
    async def list_summaries(self, ctx):
        """List configured forum summaries."""
        forums_data = await self.config.guild(ctx.guild).forums()
        if not forums_data:
            await ctx.send("No summaries configured.")
            return
        
        text = "**Forum Summaries**\n"
        for f_id_str, channels in forums_data.items():
            forum = ctx.guild.get_channel(int(f_id_str))
            f_text = forum.mention if forum else f"ID: {f_id_str}"
            text += f"\n**Forum: {f_text}**\n"
            for c_id_str, config in channels.items():
                channel = ctx.guild.get_channel(int(c_id_str))
                c_text = channel.mention if channel else f"ID: {c_id_str}"
                interval = config.get("interval")
                time_str = config.get("time", "00:00UTC")
                last_run = config.get("last_run")
                text += f"→ {c_text} (Time: {time_str}, Every {interval}m, Last: <t:{int(last_run)}:R>)\n"
        
        await ctx.send(text)

    @forumsummary.command(name="test")
    async def test_summary(self, ctx, forum: discord.ForumChannel):
        """
        Test a forum summary.
        
        Outputs the activity summary for the given forum in the current channel.
        Uses the existing configuration parameters to determine the lookback window.
        """
        forums_data = await self.config.guild(ctx.guild).forums()
        f_id = str(forum.id)
        
        if f_id not in forums_data or not forums_data[f_id]:
            await ctx.send(f"No summary configured for {forum.mention}. Please add one first to set the interval.")
            return
            
        # Get the first configured interval for this forum
        # The requirements say "Uses the existing configuration parameters to determine the lookback window"
        # If there are multiple, we'll just pick the first one.
        first_channel_id = next(iter(forums_data[f_id]))
        config = forums_data[f_id][first_channel_id]
        interval = config.get("interval", 1440)
        time_str = config.get("time", "00:00UTC")
        
        import re
        match = re.match(r"^(\d{2}):(\d{2})(.+)$", time_str)
        
        now_utc = datetime.datetime.now(datetime.timezone.utc)
        next_run_utc = None
        
        if match:
            target_hour = int(match.group(1))
            target_minute = int(match.group(2))
            tz_name = match.group(3)

            try:
                tz = zoneinfo.ZoneInfo(tz_name)
            except Exception:
                tz = datetime.timezone.utc
            
            # Calculate the next scheduled summary time in the target timezone
            now_tz = now_utc.astimezone(tz)
            next_run_tz = now_tz.replace(hour=target_hour, minute=target_minute, second=0, microsecond=0)
            
            if next_run_tz <= now_tz:
                next_run_tz += datetime.timedelta(days=1)
            
            # Convert back to UTC for consistent internal handling
            next_run_utc = next_run_tz.astimezone(datetime.timezone.utc)
                
            # Count back from the next summary time
            last_run = next_run_utc - datetime.timedelta(minutes=interval)
        else:
            last_run = now_utc - datetime.timedelta(minutes=interval)
        
        if next_run_utc:
            await ctx.send(f"Generating test summary for {forum.mention} since <t:{int(last_run.timestamp())}:f> (based on next scheduled run at <t:{int(next_run_utc.timestamp())}:t>)...")
        else:
            await ctx.send(f"Generating test summary for {forum.mention} with a {interval} minute lookback window...")
        await self.send_summary(forum, ctx.channel, last_run)

    @summary_task.before_loop
    async def before_summary_task(self):
        await self.bot.wait_until_ready()
